"""Unit tests for the robot controller (M1): the decision function transition
by transition, an exhaustive sneak-path check (every other event ignored), and
threaded tests of the run loop over the normal, the dwell-timer and the
emergency paths (SPEC.md, Figure 5; TEST.md criterion 3).

    # Verifies: M1 (T1-T7), D6 (ignored messages), D7 (latched), the logging rule
"""

from __future__ import annotations

import queue
import threading
import time

import pytest

from cell.messages import (
    Clear,
    Done,
    Granted,
    InZone,
    Job,
    Message,
    Motion,
    Move,
    Release,
    Request,
    Robot,
    StartTimer,
    Stop,
    StopTimer,
    Timeout,
)
from cell.robot_controller import RobotController, State, Timing, on_input
from cell.run_context import RunContext

T = Timing.SPEC
A = Robot.A

# every message a controller can receive from its hardware, the coordinator or
# its own timer (SPEC.md, Table 4).
INBOUND: list[Message] = [Job(), Granted(A), InZone(), Clear(), Done(), Timeout(), Stop(robot=A)]

# (state, message type) pairs that M1 has a transition for (Figure 5).
HANDLED = {
    (State.IDLE, Job),  # T1
    (State.WAITING, Granted),  # T2
    (State.ENTERING, InZone),  # T3
    (State.IN_ZONE, Done),  # T4
    (State.IN_ZONE, Timeout),  # T5
    (State.LEAVING, Clear),  # T6
    (State.IN_ZONE, Stop),  # T7
    (State.ENTERING, Stop),  # T8
    (State.LEAVING, Stop),  # T9
}


# --- the decision function, transition by transition (pure, no threads) ---
@pytest.mark.parametrize(
    ("state", "msg", "next_state", "actions"),
    [
        (State.IDLE, Job(), State.WAITING, [Request(A)]),  # T1
        (State.WAITING, Granted(A), State.ENTERING, [Move(Motion.IN)]),  # T2
        (State.ENTERING, InZone(), State.IN_ZONE, [StartTimer(T.max_dwell)]),  # T3
        (State.IN_ZONE, Done(), State.LEAVING, [StopTimer(), Move(Motion.OUT)]),  # T4
        (State.IN_ZONE, Timeout(), State.LEAVING, [Move(Motion.OUT)]),  # T5
        (State.LEAVING, Clear(), State.IDLE, [Release(A)]),  # T6
        (State.IN_ZONE, Stop(robot=A), State.STOPPED, [Stop(), StopTimer()]),  # T7
        (State.ENTERING, Stop(robot=A), State.STOPPED, [Stop()]),  # T8
        (State.LEAVING, Stop(robot=A), State.STOPPED, [Stop()]),  # T9
    ],
)
def test_transitions(state: State, msg: Message, next_state: State, actions: list[Message]) -> None:
    assert on_input(state, msg, A, T) == (next_state, actions)


def test_sneak_paths() -> None:
    """Every (state, message) pair with no transition is ignored (D6), and
    STOPPED is latched (D7). Exhaustive over the inbound messages and all
    states, so a stray transition added by mistake would be caught."""
    for state in State:
        for msg in INBOUND:
            if (state, type(msg)) in HANDLED:
                continue
            assert on_input(state, msg, A, T) == (state, []), (state, msg)


# --- the run loop, threaded ------------------------------------------------
def _drive(
    controller: RobotController,
    inbox: queue.Queue[Message],
    messages: list[Message],
    settle: float,
) -> None:
    thread = threading.Thread(target=controller.run)
    thread.start()
    try:
        for message in messages:
            controller.ctx.send(inbox, message)
            time.sleep(0.05)
        time.sleep(settle)  # let any pending timer fire
    finally:
        controller.ctx.request_stop()
        thread.join(timeout=2)


def test_run_loop_normal_path() -> None:
    """J1 through the run loop: Granted is not logged here (the coordinator logs
    it); the dwell timer is cancelled by Done (T4)."""
    ctx = RunContext(speed=1)
    inbox, to_hw, to_co = ctx.new_inbox(), ctx.new_inbox(), ctx.new_inbox()
    c = RobotController(ctx, A, T, inbox, to_hw, to_co)
    _drive(c, inbox, [Job(), Granted(A), InZone(), Done(), Clear()], settle=0.1)
    assert c.state is State.IDLE
    assert [e.text for e in ctx.log()] == [
        "In(A, Job)",
        "Out(A, Request)",
        "Out(A, Move(In))",
        "In(A, InZone)",
        "Out(A, StartTimer(5000))",
        "In(A, Done)",
        "Out(A, StopTimer)",
        "Out(A, Move(Out))",
        "In(A, Clear)",
        "Out(A, Release)",
    ]


def test_run_loop_dwell_timeout() -> None:
    """A1/P4/T5: with no Done, the dwell timer fires and the robot auto-leaves.
    A short MAX_DWELL keeps the test fast; note no StopTimer (the timer fired)."""
    fast = Timing(
        max_dwell=200, stop_limit=1000, grant_limit=9000, zone_limit=11000, move_timeout=2000
    )
    ctx = RunContext(speed=1)
    inbox, to_hw, to_co = ctx.new_inbox(), ctx.new_inbox(), ctx.new_inbox()
    c = RobotController(ctx, A, fast, inbox, to_hw, to_co)
    _drive(c, inbox, [Job(), Granted(A), InZone()], settle=0.5)
    assert c.state is State.LEAVING
    assert [e.text for e in ctx.log()] == [
        "In(A, Job)",
        "Out(A, Request)",
        "Out(A, Move(In))",
        "In(A, InZone)",
        "Out(A, StartTimer(200))",
        "In(A, Timeout)",
        "Out(A, Move(Out))",
    ]


def test_run_loop_emergency_stop() -> None:
    """E1/P3/T7: a Stop from the coordinator stops the robot and latches. The
    received Stop is not logged (the coordinator logs it, Table 4); a later Job
    is still logged as received (D8) but produces nothing, since STOPPED is
    latched (D6/D7)."""
    ctx = RunContext(speed=1)
    inbox, to_hw, to_co = ctx.new_inbox(), ctx.new_inbox(), ctx.new_inbox()
    c = RobotController(ctx, A, T, inbox, to_hw, to_co)
    _drive(c, inbox, [Job(), Granted(A), InZone(), Stop(robot=A), Job()], settle=0.1)
    assert c.state is State.STOPPED
    assert [e.text for e in ctx.log()] == [
        "In(A, Job)",
        "Out(A, Request)",
        "Out(A, Move(In))",
        "In(A, InZone)",
        "Out(A, StartTimer(5000))",
        "Out(A, Stop)",
        "Out(A, StopTimer)",
        "In(A, Job)",  # received after STOPPED, logged (D8) but ignored (D7): no Out follows
    ]
