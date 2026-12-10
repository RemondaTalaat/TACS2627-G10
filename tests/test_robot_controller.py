"""Unit tests for the robot controller (M1): the decision function transition
by transition, an exhaustive sneak-path check (every other event ignored), and
threaded tests of the run loop over the normal, the dwell-timer, the
emergency, and the move-timeout paths (SPEC.md, Figure 4; TEST.md criterion 3).

    # Verifies: M1 (T1-T9, T15, T16, T23), P6, P7, D5, D6, D7 (one timer started,
    #            replaced and stopped; ignored events; the latch and its release)
"""

from __future__ import annotations

import queue
import threading
import time

import pytest

from cell.messages import (
    Alarm,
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
    Resume,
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
B = Robot.B

# every message a controller can receive from its hardware, the coordinator or
# its own timer (SPEC.md, Table 4).
INBOUND: list[Message] = [
    Job(),
    Granted(A),
    InZone(),
    Clear(),
    Done(),
    Timeout(),
    Stop(robot=A),
    Resume(A),
]

# (state, message type) pairs that M1 has a transition for (Figure 4).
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
    (State.ENTERING, Timeout),  # T15
    (State.LEAVING, Timeout),  # T16
    (State.STOPPED, Resume),  # T23
}


# --- the decision function, transition by transition (pure, no threads) ---
@pytest.mark.parametrize(
    ("state", "msg", "next_state", "actions"),
    [
        (State.IDLE, Job(), State.WAITING, [Request(A)]),  # T1
        (
            State.WAITING,
            Granted(A),
            State.ENTERING,
            [Move(Motion.IN), StartTimer(T.move_timeout)],
        ),  # T2
        (State.ENTERING, InZone(), State.IN_ZONE, [StartTimer(T.max_dwell)]),  # T3
        (
            State.IN_ZONE,
            Done(),
            State.LEAVING,
            [StopTimer(), Move(Motion.OUT), StartTimer(T.move_timeout)],
        ),  # T4
        (
            State.IN_ZONE,
            Timeout(),
            State.LEAVING,
            [Move(Motion.OUT), StartTimer(T.move_timeout)],
        ),  # T5
        (State.LEAVING, Clear(), State.IDLE, [StopTimer(), Release(A)]),  # T6
        (State.IN_ZONE, Stop(robot=A), State.STOPPED, [Stop(), StopTimer()]),  # T7
        (State.ENTERING, Stop(robot=A), State.STOPPED, [Stop(), StopTimer()]),  # T8
        (State.LEAVING, Stop(robot=A), State.STOPPED, [Stop(), StopTimer()]),  # T9
        (State.ENTERING, Timeout(), State.STOPPED, [Stop(), Alarm(A)]),  # T15
        (State.LEAVING, Timeout(), State.STOPPED, [Stop(), Alarm(A)]),  # T16
        (
            State.STOPPED,
            Resume(A),
            State.LEAVING,
            [Move(Motion.OUT), StartTimer(T.move_timeout)],
        ),  # T23
    ],
)
def test_transitions(state: State, msg: Message, next_state: State, actions: list[Message]) -> None:
    assert on_input(state, msg, A, T) == (next_state, actions)


@pytest.mark.parametrize("robot", list(Robot), ids=str)
@pytest.mark.parametrize("state", [State.ENTERING, State.LEAVING], ids=["T15", "T16"])
def test_move_timeout_alarm_names_its_own_robot(state: State, robot: Robot) -> None:
    """T15/T16 for each robot: the Alarm carries the robot that timed out. The
    log drops the robot inside Alarm(...), and the coordinator ignores an Alarm
    from a robot that is not the holder (T17), so a controller that always sent
    Alarm(A) would pass every scenario; only this check catches it.

        # Verifies: T15, T16, P6 (for robot B as well as A)
    """
    assert on_input(state, Timeout(), robot, T) == (State.STOPPED, [Stop(), Alarm(robot)])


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
    it); the dwell timer is cancelled by Done (T4) and move timers by InZone/Clear."""
    ctx = RunContext(speed=1)
    inbox, to_hw, to_co = ctx.new_inbox(), ctx.new_inbox(), ctx.new_inbox()
    c = RobotController(ctx, A, T, inbox, to_hw, to_co)
    _drive(c, inbox, [Job(), Granted(A), InZone(), Done(), Clear()], settle=0.1)
    assert c.state is State.IDLE
    assert [e.text for e in ctx.log()] == [
        "In(A, Job)",
        "Out(A, Request)",
        "Out(A, Move(In))",
        "Out(A, StartTimer(2000))",
        "In(A, InZone)",
        "Out(A, StartTimer(5000))",
        "In(A, Done)",
        "Out(A, StopTimer)",
        "Out(A, Move(Out))",
        "Out(A, StartTimer(2000))",
        "In(A, Clear)",
        "Out(A, StopTimer)",
        "Out(A, Release)",
    ]


def test_run_loop_dwell_timeout() -> None:
    """A1/P5/T5: with no Done, the dwell timer fires and the robot auto-leaves.
    A short MAX_DWELL keeps the test fast; note no StopTimer (the timer fired)."""
    fast = Timing(
        max_dwell=200, stop_limit=1000, grant_limit=9000, zone_limit=11000, move_timeout=2000,
        reset_limit=2000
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
        "Out(A, StartTimer(2000))",
        "In(A, InZone)",
        "Out(A, StartTimer(200))",
        "In(A, Timeout)",
        "Out(A, Move(Out))",
        "Out(A, StartTimer(2000))",
    ]


def test_run_loop_emergency_stop() -> None:
    """E1/P4/T7: a Stop from the coordinator stops the robot and latches. The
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
        "Out(A, StartTimer(2000))",
        "In(A, InZone)",
        "Out(A, StartTimer(5000))",
        "Out(A, Stop)",
        "Out(A, StopTimer)",
        "In(A, Job)",  # received after STOPPED, logged (D8) but ignored (D7): no Out follows
    ]


@pytest.mark.parametrize(
    ("messages", "expected_log"),
    [
        (
            [Job(), Granted(A)],
            [
                "In(A, Job)",
                "Out(A, Request)",
                "Out(A, Move(In))",
                "Out(A, StartTimer(200))",
                "In(A, Timeout)",
                "Out(A, Stop)",
                "Out(A, Alarm)",
            ],
        ),
        (
            [Job(), Granted(A), InZone(), Done()],
            [
                "In(A, Job)",
                "Out(A, Request)",
                "Out(A, Move(In))",
                "Out(A, StartTimer(200))",
                "In(A, InZone)",
                "Out(A, StartTimer(5000))",
                "In(A, Done)",
                "Out(A, StopTimer)",
                "Out(A, Move(Out))",
                "Out(A, StartTimer(200))",
                "In(A, Timeout)",
                "Out(A, Stop)",
                "Out(A, Alarm)",
            ],
        ),
    ],
    ids=["T15_entering_timeout", "T16_leaving_timeout"],
)
def test_run_loop_move_timeout(messages: list[Message], expected_log: list[str]) -> None:
    """P6/T15/T16: an unconfirmed Move(In) or Move(Out) fires Timeout after
    MOVE_TIMEOUT, stops the drive, raises Alarm to the coordinator, and latches
    STOPPED."""
    fast = Timing(
        max_dwell=5000, stop_limit=1000, grant_limit=9000, zone_limit=11000, move_timeout=200,
        reset_limit=2000
    )
    ctx = RunContext(speed=1)
    inbox, to_hw, to_co = ctx.new_inbox(), ctx.new_inbox(), ctx.new_inbox()
    c = RobotController(ctx, A, fast, inbox, to_hw, to_co)
    _drive(c, inbox, messages, settle=0.4)
    assert c.state is State.STOPPED
    assert [e.text for e in ctx.log()] == expected_log
    co_msgs: list[Message] = []
    while not to_co.empty():
        co_msgs.append(to_co.get_nowait())
    assert co_msgs == [Request(A), Alarm(A)]


def test_run_loop_move_timeout_robot_b() -> None:
    """P6/T15 through robot B's run loop: the Alarm that reaches the coordinator
    names B, the robot that timed out, not A.

        # Verifies: T15, P6 (robot B)
    """
    fast = Timing(
        max_dwell=5000, stop_limit=1000, grant_limit=9000, zone_limit=11000, move_timeout=200,
        reset_limit=2000
    )
    ctx = RunContext(speed=1)
    inbox, to_hw, to_co = ctx.new_inbox(), ctx.new_inbox(), ctx.new_inbox()
    c = RobotController(ctx, B, fast, inbox, to_hw, to_co)
    _drive(c, inbox, [Job(), Granted(B)], settle=0.4)
    assert c.state is State.STOPPED
    assert [e.text for e in ctx.log()][-2:] == ["Out(B, Stop)", "Out(B, Alarm)"]
    co_msgs: list[Message] = []
    while not to_co.empty():
        co_msgs.append(to_co.get_nowait())
    assert co_msgs == [Request(B), Alarm(B)]
