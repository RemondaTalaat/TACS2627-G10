"""Unit tests for the coordinator (M2): the decision function including every
guard and the latched Emergency, and a threaded test of the run loop over the
FIFO hand-over, the emergency stop, and the move-timeout alarm (SPEC.md,
Figure 5; TEST.md criterion 3).

    # Verifies: M2 (T10-T14, T17-T22), P6, P7, D2, D7, D10, D12, the logging rule
    #            (D2 the token and its FIFO queue; D10 the stop goes to the holder,
    #            whichever robot that is)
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
    Reset,
    Resume,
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
        # The same transitions with the roles swapped: the coordinator decides
        # by who holds the token, never by which robot it is (D10). Without
        # these, a hard-wired Robot.A would pass every case above.
        (FREE, Request(B), (State(Kind.HELD, B, ()), [Granted(B)])),  # T10
        (State(Kind.HELD, B, ()), Request(A), (State(Kind.HELD, B, (A,)), [])),  # T11
        (State(Kind.HELD, B, ()), Release(B), (State(Kind.FREE), [])),  # T12
        (State(Kind.HELD, B, (A,)), Release(B), (State(Kind.HELD, A, ()), [Granted(A)])),  # T13
        (
            State(Kind.HELD, B, (A,)),
            CurtainBroken(),
            (State(Kind.EMERGENCY, B, (A,)), [Stop(robot=B)]),
        ),  # T14
        (
            State(Kind.HELD, B, (A,)),
            Alarm(B),
            (State(Kind.EMERGENCY, B, (A,)), []),
        ),  # T17
        # T18: a curtain break with the zone free latches Emergency with no
        # holder and nothing to stop, so the next Request is never granted
        # (P4's second half holds whether or not a robot held the zone)
        (FREE, CurtainBroken(), (State(Kind.EMERGENCY), [])),  # T18
        # T19: a reset with a holder keeps the token and tells it to leave. The
        # queue is kept, so the robot waiting is served by T13 once A is clear:
        # the token is never freed with a robot still in the zone (E2, D12, P1).
        (
            State(Kind.EMERGENCY, A, (B,)),
            Reset(),
            (State(Kind.HELD, A, (B,)), [Resume(A)]),
        ),  # T19
        (
            State(Kind.EMERGENCY, B, (A,)),
            Reset(),
            (State(Kind.HELD, B, (A,)), [Resume(B)]),
        ),  # T19, the other way round
        # T20: no holder and nobody waiting, so the zone is simply free again
        (State(Kind.EMERGENCY), Reset(), (State.FREE, [])),  # T20
        # T21: no holder but a robot waiting, so the zone goes straight to it
        (
            State(Kind.EMERGENCY, None, (A,)),
            Reset(),
            (State(Kind.HELD, A, ()), [Granted(A)]),
        ),  # T21
        (
            State(Kind.EMERGENCY, None, (B,)),
            Reset(),
            (State(Kind.HELD, B, ()), [Granted(B)]),
        ),  # T21
        # T22: a request made while the cell is blocked is queued, not lost,
        # so the robot that made it does not wait in WAITING for ever (E2)
        (State(Kind.EMERGENCY), Request(A), (State(Kind.EMERGENCY, None, (A,)), [])),  # T22
        (
            State(Kind.EMERGENCY, A, ()),
            Request(B),
            (State(Kind.EMERGENCY, A, (B,)), []),
        ),  # T22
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
        # a release or alarm while free is ignored: no robot is holding or
        # moving, so neither can legitimately arrive (a curtain break while
        # free is *not* ignored any more: T18, below)
        (FREE, Release(A)),
        (FREE, Alarm(A)),
        # in EMERGENCY everything but a Request (T22) and a Reset (T19-T21)
        # is ignored: the zone stays blocked until the operator resets it (D7)
        (State(Kind.EMERGENCY, A, ()), Release(A)),
        (State(Kind.EMERGENCY, A, ()), Alarm(A)),
        (State(Kind.EMERGENCY, A, ()), CurtainBroken()),
        (State(Kind.EMERGENCY, A, (B,)), Request(B)),  # already queued
        (State(Kind.EMERGENCY, A, ()), Request(A)),  # the holder itself
        # and a Reset outside EMERGENCY has no transition at all
        (FREE, Reset()),
        (State(Kind.HELD, A, ()), Reset()),
        (State(Kind.HELD, A, (B,)), Reset()),
    ],
)
def test_ignored(state: State, msg: Message) -> None:
    assert on_input(state, msg) == (state, [])


# --- the sneak paths, exhaustively (criterion 3) ---------------------------
# Every message the coordinator can receive (SPEC.md, Table 4), from either
# robot, against every state M2 can be in. The parametrized cases above are
# examples; this is the complete grid, so a transition added by mistake -- a
# guard dropped, or Emergency no longer latched -- is caught wherever it is.
INBOUND: list[Message] = [
    Request(A),
    Request(B),
    Release(A),
    Release(B),
    Alarm(A),
    Alarm(B),
    CurtainBroken(),
    Reset(),
]

STATES = [
    FREE,
    State(Kind.HELD, A, ()),
    State(Kind.HELD, A, (B,)),
    State(Kind.HELD, B, ()),
    State(Kind.HELD, B, (A,)),
    State(Kind.EMERGENCY, A, ()),
    State(Kind.EMERGENCY, A, (B,)),
    State(Kind.EMERGENCY, B, (A,)),
    State(Kind.EMERGENCY),  # latched by T18: no holder, nothing to stop
    State(Kind.EMERGENCY, None, (A,)),  # T18 then T22: no holder, A waiting
    State(Kind.EMERGENCY, None, (B,)),
]


def _figure5_has_a_transition(state: State, msg: Message) -> bool:
    """True for exactly the (state, message) pairs M2 draws a transition for,
    guards included. Written from Figure 5 (SPEC.md, section 3.3), not from
    ``on_input``, so that the two can disagree."""
    match state.kind, msg:
        case Kind.FREE, Request():  # T10
            return True
        case Kind.HELD, Request(d):  # T11
            return d != state.holder and d not in state.queue
        case Kind.HELD, Release(d):  # T12 / T13
            return d == state.holder
        case Kind.HELD, CurtainBroken():  # T14
            return True
        case Kind.FREE, CurtainBroken():  # T18
            return True
        case Kind.HELD, Alarm(d):  # T17
            return d == state.holder
        case Kind.EMERGENCY, Reset():  # T19 / T20 / T21
            return True
        case Kind.EMERGENCY, Request(d):  # T22
            return d != state.holder and d not in state.queue
        case _:
            return False


def test_sneak_paths() -> None:
    """Every (state, message) pair with no transition in Figure 5 is ignored:
    the state does not change and nothing is sent (D6, D7)."""
    for state in STATES:
        for msg in INBOUND:
            if _figure5_has_a_transition(state, msg):
                continue
            assert on_input(state, msg) == (state, []), (state, msg)


def test_every_drawn_transition_is_implemented() -> None:
    """The other half of criterion 3: every pair Figure 5 *does* draw must
    change the state or send something, so a transition cannot be silently
    missing from ``on_input``."""
    for state in STATES:
        for msg in INBOUND:
            if not _figure5_has_a_transition(state, msg):
                continue
            next_state, actions = on_input(state, msg)
            assert (next_state, actions) != (state, []), (state, msg)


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
