"""Unit tests for the fake robot hardware (SPEC.md, Table 5; TEST.md, section
3.2): the sensor events it reports, when it reports them, and the two ways a
pending event is cancelled (a ``Move(Out)`` gives up the job, a ``Stop`` halts
the drive). The fake is the foundation of every scenario's oracle -- an
expected log is only right if the hardware behaves exactly as TEST.md, section
3.2 says -- so its contract is checked directly and not only through the
scenarios.

Times are in cell ms with ``speed`` = 1, so they are real ms here; ``LATE``
is how late a thread may report an event (the same reason as ``SLACK``,
TEST.md, section 3.4). An event may never be reported *early*: a drive that
confirmed a move before its travel time would hide a P6 fault.

    # Verifies: D3 (the hardware is part of the system, behind the same queues),
    #           the fake environment of TEST.md, section 3.2
"""

from __future__ import annotations

import contextlib
import queue
import threading
from collections.abc import Iterator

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
    Reset,
    Robot,
    Stop,
)
from cell.robot_hardware import Config, RobotHardware
from cell.run_context import RunContext

A = Robot.A
FAKE_TRAVEL = 300  # ms for a move, in or out (not Table 7's TRAVEL: short, for a fast test)
FAKE_WORK = 600  # ms for the job in the zone; long enough to cancel it mid-way
LATE = 300  # how late an event may be reported


@contextlib.contextmanager
def _hardware(
    config: Config,
) -> Iterator[tuple[RunContext, queue.Queue[Message], queue.Queue[Message]]]:
    """One hardware thread, with its inbox (commands in) and the controller's
    inbox (sensor events out). Stopped and joined whatever the test does."""
    ctx = RunContext(speed=1)
    inbox, to_controller = ctx.new_inbox(), ctx.new_inbox()
    hardware = RobotHardware(ctx, A, config, inbox, to_controller)
    thread = threading.Thread(target=hardware.run, name="hardware-A-test")
    thread.start()
    try:
        yield ctx, inbox, to_controller
    finally:
        ctx.request_stop()
        thread.join(timeout=2)


def _collect(
    ctx: RunContext, out: queue.Queue[Message], until_ms: int
) -> list[tuple[int, Message]]:
    """Everything the hardware reports until the clock reaches ``until_ms``,
    each with the time it arrived."""
    got: list[tuple[int, Message]] = []
    while ctx.now_ms() < until_ms:
        try:
            msg = out.get(timeout=0.01)
        except queue.Empty:
            continue
        got.append((ctx.now_ms(), msg))
    return got


def _reported(got: list[tuple[int, Message]]) -> list[Message]:
    """The events reported, in order; their times are checked separately."""
    return [msg for _, msg in got]


def test_dispatch_is_passed_on_at_once_as_a_job() -> None:
    """A ``Dispatch`` from the operator reaches the controller as ``Job``, with
    no delay: the hardware is the field bus, it does not queue jobs (D3)."""
    with _hardware(Config(travel_ms=FAKE_TRAVEL, work_ms=FAKE_WORK)) as (ctx, inbox, out):
        ctx.send(inbox, Dispatch())
        got = _collect(ctx, out, 200)
    assert _reported(got) == [Job()]
    assert got[0][0] <= LATE


def test_move_in_reports_in_zone_after_travel_then_done_after_work() -> None:
    """``Move(In)`` takes ``travel`` ms and reports ``InZone``; entering starts
    the job, whose ``Done`` comes ``work`` ms later. Neither is early."""
    with _hardware(Config(travel_ms=FAKE_TRAVEL, work_ms=FAKE_WORK)) as (ctx, inbox, out):
        ctx.send(inbox, Move(Motion.IN))
        got = _collect(ctx, out, FAKE_TRAVEL + FAKE_WORK + 2 * LATE)
    assert _reported(got) == [InZone(), Done()]
    (in_zone_ms, _), (done_ms, _) = got
    assert FAKE_TRAVEL <= in_zone_ms <= FAKE_TRAVEL + LATE
    assert in_zone_ms + FAKE_WORK <= done_ms <= in_zone_ms + FAKE_WORK + LATE


def test_move_out_reports_clear_and_gives_up_the_pending_done() -> None:
    """``Move(Out)`` while the job is still running (the dwell-timer exit of S4
    and S10) cancels the ``Done`` that was due: only ``Clear`` follows,
    ``travel`` ms later. A ``Done`` reported after the robot left the zone
    would make an expected log that ends at ``Release`` wrong."""
    with _hardware(Config(travel_ms=FAKE_TRAVEL, work_ms=FAKE_WORK)) as (ctx, inbox, out):
        ctx.send(inbox, Move(Motion.IN))
        entering = _collect(ctx, out, FAKE_TRAVEL + LATE)
        assert _reported(entering) == [InZone()]  # the job is now running
        ctx.send(inbox, Move(Motion.OUT))
        got = _collect(ctx, out, FAKE_TRAVEL + FAKE_WORK + 3 * LATE)
    assert _reported(got) == [Clear()]


def test_stop_halts_the_drive_and_cancels_everything() -> None:
    """``Stop`` (the emergency of E1) halts the drive: the job's ``Done`` never
    comes, and the drive answers no further command -- which is why the
    expected logs of S2, S7, S8 and S11 end at the stop."""
    with _hardware(Config(travel_ms=FAKE_TRAVEL, work_ms=FAKE_WORK)) as (ctx, inbox, out):
        ctx.send(inbox, Move(Motion.IN))
        assert _reported(_collect(ctx, out, FAKE_TRAVEL + LATE)) == [InZone()]
        ctx.send(inbox, Stop())
        ctx.send(inbox, Move(Motion.OUT))  # a halted drive does not move again
        got = _collect(ctx, out, 2 * FAKE_TRAVEL + FAKE_WORK + 3 * LATE)
    assert _reported(got) == []


def test_a_dispatch_while_a_job_runs_is_passed_on_without_restarting_it() -> None:
    """A second `Dispatch` to a robot that is already working is passed on as
    `Job` (the busy controller ignores it, D6/S12) and does NOT restart the
    work timer: the job's single `Done` still falls `WORK_TIME` after the robot
    entered the zone (SPEC.md, Table 5; TEST.md, section 3.2). If it restarted,
    S12's `In(A, Done)` would slide past the end of its expected log."""
    with _hardware(Config(travel_ms=FAKE_TRAVEL, work_ms=FAKE_WORK)) as (ctx, inbox, out):
        ctx.send(inbox, Move(Motion.IN))
        entering = _collect(ctx, out, FAKE_TRAVEL + FAKE_WORK - 100)  # late in the job
        assert _reported(entering) == [InZone()]
        in_zone_ms = entering[0][0]
        ctx.send(inbox, Dispatch())
        got = _collect(ctx, out, 2 * (FAKE_TRAVEL + FAKE_WORK) + 2 * LATE)
    assert _reported(got) == [Job(), Done()]
    done_ms = got[1][0]
    assert in_zone_ms + FAKE_WORK <= done_ms <= in_zone_ms + FAKE_WORK + LATE


@pytest.mark.parametrize(
    ("stuck", "expected"),
    [
        (Motion.IN, []),  # S3, S13: the in-zone sensor never reports
        (Motion.OUT, [InZone(), Done()]),  # S9: the clear sensor never reports
    ],
    ids=["stuck_in", "stuck_out"],
)
def test_a_stuck_drive_withholds_only_its_own_confirmation(
    stuck: Motion, expected: list[Message]
) -> None:
    """``stuck`` withholds the confirmation of that direction only (P6): the
    other direction still reports, so S9 can reach its exit before failing."""
    config = Config(travel_ms=FAKE_TRAVEL, work_ms=FAKE_WORK, stuck=stuck)
    with _hardware(config) as (ctx, inbox, out):
        ctx.send(inbox, Move(Motion.IN))
        got = _collect(ctx, out, FAKE_TRAVEL + FAKE_WORK + 2 * LATE)
        assert _reported(got) == expected
        ctx.send(inbox, Move(Motion.OUT))
        after = _collect(ctx, out, 2 * FAKE_TRAVEL + FAKE_WORK + 4 * LATE)
    # 'out' is stuck in the second case; in the first the robot never entered,
    # so the exit move is still confirmed by the clear sensor.
    assert _reported(after) == ([Clear()] if stuck is Motion.IN else [])


def test_a_reset_releases_the_halt_and_the_drive_answers_again() -> None:
    """``Stop`` latches the drive and only ``Reset`` releases it (E2, D12).
    Without this the reset would deadlock: the coordinator's ``Resume`` would
    reach the controller, which would send ``Move(Out)``, which a latched drive
    would drop -- so no ``Clear`` would ever come and the zone would never be
    released.

        # Verifies: D12 (the drive latch and its release), E2
    """
    with _hardware(Config(travel_ms=FAKE_TRAVEL, work_ms=FAKE_WORK)) as (ctx, inbox, out):
        ctx.send(inbox, Move(Motion.IN))
        assert _reported(_collect(ctx, out, FAKE_TRAVEL + LATE)) == [InZone()]
        ctx.send(inbox, Stop())
        ctx.send(inbox, Move(Motion.OUT))  # dropped: the drive is latched
        assert _reported(_collect(ctx, out, 2 * FAKE_TRAVEL + LATE)) == []
        ctx.send(inbox, Reset())  # the operator releases the latch
        ctx.send(inbox, Move(Motion.OUT))  # and now it moves
        got = _collect(ctx, out, 4 * FAKE_TRAVEL + FAKE_WORK + 3 * LATE)
    assert _reported(got) == [Clear()]
