"""Unit tests for the fake robot hardware (D3): ``Dispatch`` passed on as
``Job``, the travel and work delays, ``Move(Out)`` cancelling a pending
``Done``, ``Stop`` halting the drive, and the stuck configurations (SPEC.md,
section 3.4/Table 5; TEST.md, section 3.2).

    # Verifies: D3, S3/S9 stuck drives (P6)
"""

from __future__ import annotations

import queue
import threading
from collections.abc import Iterator
from contextlib import contextmanager

import pytest

from cell.messages import (
    Clear,
    Dispatch,
    Done,
    InZone,
    Job,
    Message,
    Motion,
    Move,
    Robot,
    Stop,
)
from cell.robot_hardware import Config, RobotHardware
from cell.run_context import RunContext

SPEED = 5
TRAVEL_MS = 100
WORK_MS = 100
GET_TIMEOUT = 1.0
SILENCE_TIMEOUT = 0.3

A = Robot.A


@contextmanager
def _running(
    config: Config, robot: Robot = A
) -> Iterator[tuple[RunContext, queue.Queue[Message], queue.Queue[Message]]]:
    ctx = RunContext(speed=SPEED)
    inbox = ctx.new_inbox()
    to_controller = ctx.new_inbox()
    hardware = RobotHardware(ctx, robot, config, inbox, to_controller)
    thread = threading.Thread(target=hardware.run)
    thread.start()
    try:
        yield ctx, inbox, to_controller
    finally:
        ctx.request_stop()
        thread.join(timeout=2)


def _next(q: queue.Queue[Message]) -> Message:
    return q.get(timeout=GET_TIMEOUT)


def _assert_silent(q: queue.Queue[Message], timeout: float = SILENCE_TIMEOUT) -> None:
    with pytest.raises(queue.Empty):
        q.get(timeout=timeout)


def test_dispatch_is_passed_on_as_job() -> None:
    with _running(Config(travel_ms=TRAVEL_MS, work_ms=WORK_MS)) as (ctx, inbox, to_controller):
        ctx.send(inbox, Dispatch())
        assert _next(to_controller) == Job()
        _assert_silent(to_controller)


def test_move_in_reports_inzone_after_travel_then_done_after_work() -> None:
    with _running(Config(travel_ms=TRAVEL_MS, work_ms=WORK_MS)) as (ctx, inbox, to_controller):
        start = ctx.now_ms()
        ctx.send(inbox, Move(Motion.IN))
        assert _next(to_controller) == InZone()
        assert ctx.now_ms() - start >= TRAVEL_MS
        assert _next(to_controller) == Done()
        assert ctx.now_ms() - start >= TRAVEL_MS + WORK_MS
        _assert_silent(to_controller)


def test_move_out_reports_clear_after_travel_and_cancels_pending_done() -> None:
    config = Config(travel_ms=TRAVEL_MS, work_ms=1000)
    with _running(config) as (ctx, inbox, to_controller):
        ctx.send(inbox, Move(Motion.IN))
        assert _next(to_controller) == InZone()
        start = ctx.now_ms()
        ctx.send(inbox, Move(Motion.OUT))
        assert _next(to_controller) == Clear()
        assert ctx.now_ms() - start >= TRAVEL_MS
        # The job's Done was due well inside this wait; Move(Out) cancelled it.
        _assert_silent(to_controller, timeout=0.5)


def test_stop_cancels_a_pending_move() -> None:
    config = Config(travel_ms=500, work_ms=WORK_MS)
    with _running(config) as (ctx, inbox, to_controller):
        ctx.send(inbox, Move(Motion.IN))
        ctx.send(inbox, Stop())
        _assert_silent(to_controller)


def test_stop_cancels_a_pending_done_and_reports_nothing_more() -> None:
    config = Config(travel_ms=TRAVEL_MS, work_ms=2000)
    with _running(config) as (ctx, inbox, to_controller):
        ctx.send(inbox, Move(Motion.IN))
        assert _next(to_controller) == InZone()
        ctx.send(inbox, Stop())
        _assert_silent(to_controller, timeout=0.5)


def test_stuck_in_withholds_inzone() -> None:
    config = Config(travel_ms=TRAVEL_MS, work_ms=WORK_MS, stuck=Motion.IN)
    with _running(config) as (ctx, inbox, to_controller):
        ctx.send(inbox, Move(Motion.IN))
        _assert_silent(to_controller)


def test_stuck_out_withholds_clear() -> None:
    config = Config(travel_ms=TRAVEL_MS, work_ms=2000, stuck=Motion.OUT)
    with _running(config) as (ctx, inbox, to_controller):
        ctx.send(inbox, Move(Motion.IN))
        assert _next(to_controller) == InZone()
        ctx.send(inbox, Move(Motion.OUT))
        _assert_silent(to_controller)
