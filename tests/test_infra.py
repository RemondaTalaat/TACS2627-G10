"""Unit tests for the shared infrastructure: the log-line rendering in
messages.py (every message type, and the category guards), and the RunContext
clock/log/speed rules.

    # Verifies: Table 4 rendering, D8 (log in order), the speed rule
"""

from __future__ import annotations

import pytest

from cell.messages import (
    Alarm,
    Clear,
    CurtainBroken,
    Done,
    Granted,
    InZone,
    Job,
    Motion,
    Move,
    Release,
    Request,
    Robot,
    StartTimer,
    Stop,
    StopTimer,
    Timeout,
    core,
    lock_core,
)
from cell.run_context import QUEUE, RunContext

A = Robot.A


def test_core_renders_every_controller_message() -> None:
    assert core(Job()) == "Job"
    assert core(InZone()) == "InZone"
    assert core(Clear()) == "Clear"
    assert core(Done()) == "Done"
    assert core(Move(Motion.IN)) == "Move(In)"
    assert core(Move(Motion.OUT)) == "Move(Out)"
    assert core(Stop()) == "Stop"  # robot is dropped: it is the entry's first field
    assert core(Request(A)) == "Request"
    assert core(Release(A)) == "Release"
    assert core(Alarm(A)) == "Alarm"
    assert core(StartTimer(5000)) == "StartTimer(5000)"
    assert core(StopTimer()) == "StopTimer"
    assert core(Timeout()) == "Timeout"


def test_core_rejects_a_coordinator_message() -> None:
    # Granted / CurtainBroken belong to LockOut/LockIn, not to a controller entry.
    with pytest.raises(ValueError, match="controller-logged"):
        core(Granted(A))
    with pytest.raises(ValueError, match="controller-logged"):
        core(CurtainBroken())


def test_lock_core_renders_every_coordinator_message() -> None:
    assert lock_core(Granted(A)) == "Granted(A)"
    assert lock_core(Stop(robot=A)) == "Stop(A)"
    assert lock_core(CurtainBroken()) == "CurtainBroken"


def test_lock_core_rejects_a_controller_message() -> None:
    with pytest.raises(ValueError, match="coordinator-logged"):
        lock_core(Job())
    with pytest.raises(ValueError, match="coordinator-logged"):
        lock_core(Alarm(A))
    # a Stop with no robot is the controller->hardware stop, not a coordinator one
    with pytest.raises(ValueError, match="coordinator-logged"):
        lock_core(Stop())


def test_speed_must_divide_1000() -> None:
    RunContext(speed=5)  # ok: 1000 % 5 == 0
    with pytest.raises(ValueError, match="divide 1000"):
        RunContext(speed=3)


def test_log_is_in_order_and_formatted() -> None:
    ctx = RunContext(speed=1)
    ctx.inp(A, Job())
    ctx.out(A, Request(A))
    ctx.lock_out(Granted(A))
    ctx.lock_in(CurtainBroken())
    assert [e.text for e in ctx.log()] == [
        "In(A, Job)",
        "Out(A, Request)",
        "LockOut(Granted(A))",
        "LockIn(CurtainBroken)",
    ]
    # times are non-decreasing (read under the lock, in order), D8
    times = [e.time_ms for e in ctx.log()]
    assert times == sorted(times)


def test_every_inbox_is_bounded() -> None:
    """Every inbox is bounded and blocking (SPEC.md, section 3.4; D1): an
    unbounded queue would let a component that cannot keep up pile messages up
    instead of making the back pressure visible."""
    ctx = RunContext(speed=1)
    assert QUEUE > 0
    assert ctx.new_inbox().maxsize == QUEUE
