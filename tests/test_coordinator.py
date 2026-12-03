"""Unit tests for the coordinator (M2): the decision function including every
guard and the latched Emergency, and a threaded test of the run loop over the
FIFO hand-over, the emergency stop, and the move-timeout alarm (SPEC.md,
Figure 5; TEST.md criterion 3).

    # Verifies: M2 (T10-T14, T17), P6, the FIFO queue, D7 (latched), the logging rule
"""

from __future__ import annotations

import queue
import threading
import time

import pytest

from cell.coordinator import Coordinator, Kind, State, on_input
from cell.messages import (
    Alarm,
    CurtainBroken,
    Granted,
    Message,
    Release,
    Request,
    Robot,
    Stop,
)
from cell.run_context import RunContext

A, B = Robot.A, Robot.B
FREE = State(Kind.FREE)


# --- the decision function (pure) -----------------------------------------
@pytest.mark.parametrize(
    ("state", "msg", "expected"),
    [
        # T10: grant when free
        (FREE, Request(A), (State(Kind.HELD, A, ()), [Granted(A)])),
        # T11: a different robot is queued
        (State(Kind.HELD, A, ()), Request(B), (State(Kind.HELD, A, (B,)), [])),
        # T12: release with an empty queue frees the zone
        (State(Kind.HELD, A, ()), Release(A), (State(Kind.FREE), [])),
        # T13: release hands the zone to the first in the queue
        (State(Kind.HELD, A, (B,)), Release(A), (State(Kind.HELD, B, ()), [Granted(B)])),
        # T14: a curtain break while held stops the holder and latches
        (
            State(Kind.HELD, A, (B,)),
            CurtainBroken(),
            (State(Kind.EMERGENCY, A, (B,)), [Stop(robot=A)]),
        ),
        # T17: a move-timeout alarm from the holder latches Emergency with no stop
        (
            State(Kind.HELD, A, (B,)),
            Alarm(A),
            (State(Kind.EMERGENCY, A, (B,)), []),
        ),
    ],
)
def test_transitions(state: State, msg: Message, expected: tuple[State, list[Message]]) -> None:
    assert on_input(state, msg) == expected


@pytest.mark.parametrize(
    ("state", "msg"),
    [
        # a request from the holder, or from a robot already queued, is ignored
        (State(Kind.HELD, A, ()), Request(A)),
        (State(Kind.HELD, A, (B,)), Request(B)),
        # a release or alarm from a robot that is not the holder is ignored
        (State(Kind.HELD, A, ()), Release(B)),
        (State(Kind.HELD, A, ()), Alarm(B)),
        # a curtain break or alarm while free (no robot in the zone) is ignored
        (FREE, CurtainBroken()),
        (FREE, Release(A)),
        (FREE, Alarm(A)),
        # EMERGENCY is latched: nothing changes it (D7)
        (State(Kind.EMERGENCY, A, ()), Request(B)),
        (State(Kind.EMERGENCY, A, ()), Release(A)),
        (State(Kind.EMERGENCY, A, ()), Alarm(A)),
        (State(Kind.EMERGENCY, A, ()), CurtainBroken()),
    ],
)
def test_ignored(state: State, msg: Message) -> None:
    assert on_input(state, msg) == (state, [])


# States with both holders, an empty queue and one waiting robot, plus the
# latched emergency; the messages of SPEC.md, Table 4, that M2 receives.
HELD_A_EMPTY = State(Kind.HELD, A, ())
HELD_A_QUEUED = State(Kind.HELD, A, (B,))
HELD_B_EMPTY = State(Kind.HELD, B, ())
HELD_B_QUEUED = State(Kind.HELD, B, (A,))
EMERGENCY_EMPTY = State(Kind.EMERGENCY, A, ())
EMERGENCY_QUEUED = State(Kind.EMERGENCY, A, (B,))
STATES = [
    FREE,
    HELD_A_EMPTY,
    HELD_A_QUEUED,
    HELD_B_EMPTY,
    HELD_B_QUEUED,
    EMERGENCY_EMPTY,
    EMERGENCY_QUEUED,
]
INBOUND: list[Message] = [
    Request(A),
    Request(B),
    Release(A),
    Release(B),
    Alarm(A),
    Alarm(B),
    CurtainBroken(),
]

# (state, message) pairs that M2 has a transition for (SPEC.md, Figure 5).
HANDLED = {
    (FREE, Request(A)),  # T10
    (FREE, Request(B)),  # T10
    (HELD_A_EMPTY, Request(B)),  # T11
    (HELD_B_EMPTY, Request(A)),  # T11
    (HELD_A_EMPTY, Release(A)),  # T12
    (HELD_B_EMPTY, Release(B)),  # T12
    (HELD_A_QUEUED, Release(A)),  # T13
    (HELD_B_QUEUED, Release(B)),  # T13
    (HELD_A_EMPTY, CurtainBroken()),  # T14
    (HELD_A_QUEUED, CurtainBroken()),  # T14
    (HELD_B_EMPTY, CurtainBroken()),  # T14
    (HELD_B_QUEUED, CurtainBroken()),  # T14
    (HELD_A_EMPTY, Alarm(A)),  # T17
    (HELD_A_QUEUED, Alarm(A)),  # T17
    (HELD_B_EMPTY, Alarm(B)),  # T17
    (HELD_B_QUEUED, Alarm(B)),  # T17
}


def test_sneak_paths() -> None:
    """Every (state, message) pair with no transition is ignored (D6), and
    EMERGENCY is latched (D7). Exhaustive over the representative states and
    the coordinator's inbound messages, so a stray transition would be caught."""
    for state in STATES:
        for msg in INBOUND:
            if (state, msg) in HANDLED:
                continue
            assert on_input(state, msg) == (state, []), (state, msg)


def test_fifo_order() -> None:
    """Two robots queue behind the holder; they are granted in arrival order."""
    s = FREE
    s, _ = on_input(s, Request(A))  # A holds
    s, _ = on_input(s, Request(B))  # B queued
    s, _ = on_input(s, Request(A))  # A re-requests: ignored (already holder)
    assert s == State(Kind.HELD, A, (B,))
    s, acts = on_input(s, Release(A))  # -> B
    assert s == State(Kind.HELD, B, ()) and acts == [Granted(B)]


# --- the run loop, threaded ------------------------------------------------
def _drain(q: queue.Queue[Message]) -> list[Message]:
    out: list[Message] = []
    try:
        while True:
            out.append(q.get_nowait())
    except queue.Empty:
        pass
    return out


def test_run_loop_fifo_and_emergency() -> None:
    ctx = RunContext(speed=1)
    inbox = ctx.new_inbox()
    to_a, to_b = ctx.new_inbox(), ctx.new_inbox()
    co = Coordinator(ctx, inbox, {A: to_a, B: to_b})
    thread = threading.Thread(target=co.run)
    thread.start()
    try:
        hand_over: list[Message] = [Request(A), Request(B), Release(A), Release(B)]
        for message in hand_over:
            ctx.send(inbox, message)
            time.sleep(0.05)
        # second round: A holds again, then the curtain breaks
        emergency: list[Message] = [Request(A), CurtainBroken()]
        for message in emergency:
            ctx.send(inbox, message)
            time.sleep(0.05)
    finally:
        ctx.request_stop()
        thread.join(timeout=2)

    # the coordinator logs only what it sends (LockOut) and the curtain it
    # receives (LockIn); the Request/Release are logged by the controllers.
    assert [e.text for e in ctx.log()] == [
        "LockOut(Granted(A))",
        "LockOut(Granted(B))",
        "LockOut(Granted(A))",
        "LockIn(CurtainBroken)",
        "LockOut(Stop(A))",
    ]
    # A was granted twice and then stopped; B was granted once.
    assert _drain(to_a) == [Granted(A), Granted(A), Stop(robot=A)]
    assert _drain(to_b) == [Granted(B)]
    assert co.state.kind is Kind.EMERGENCY


def test_run_loop_alarm_latches_emergency_without_logging() -> None:
    """P6/T17: Alarm from the holder latches Emergency, sends no outputs, and
    is not double-logged by the coordinator (the controller logs Out(..., Alarm))."""
    ctx = RunContext(speed=1)
    inbox = ctx.new_inbox()
    to_a, to_b = ctx.new_inbox(), ctx.new_inbox()
    co = Coordinator(ctx, inbox, {A: to_a, B: to_b})
    thread = threading.Thread(target=co.run)
    thread.start()
    try:
        messages: list[Message] = [Request(A), Request(B), Alarm(A), CurtainBroken()]
        for message in messages:
            ctx.send(inbox, message)
            time.sleep(0.05)
    finally:
        ctx.request_stop()
        thread.join(timeout=2)

    assert [e.text for e in ctx.log()] == ["LockOut(Granted(A))", "LockIn(CurtainBroken)"]
    assert _drain(to_a) == [Granted(A)]
    assert _drain(to_b) == []
    assert co.state == State(Kind.EMERGENCY, A, (B,))
