from __future__ import annotations

import threading
import time

from cell.cell import JOIN_SECONDS, Cell
from cell.messages import Robot
from cell.robot_controller import Timing
from cell.robot_hardware import Config
from cell.run_context import RunContext
from scenario_runner import SPEED

NAMES = {"coordinator", "controller-A", "controller-B", "hardware-A", "hardware-B"}


def _cell() -> tuple[Cell, RunContext]:
    ctx = RunContext(SPEED)
    return Cell(ctx, Timing.SPEC, Config()), ctx


def _running() -> set[str]:
    return {t.name for t in threading.enumerate() if t.name in NAMES}


def _wait_for(ctx: RunContext, text: str, cell_ms: int = 2000) -> bool:
    """Wait (in real time) until ``text`` appears in the log, at most
    ``cell_ms`` of cell time."""
    deadline = time.monotonic() + cell_ms / (1000 * SPEED)
    while time.monotonic() < deadline:
        if any(e.text == text for e in ctx.log()):
            return True
        time.sleep(0.01)
    return False


def test_start_runs_five_threads_and_stop_ends_them() -> None:
    # Verifies: D1
    cell, _ = _cell()
    cell.start()
    try:
        assert _running() == NAMES
    finally:
        cell.stop()
    assert _running() == set()


def test_curtain_goes_to_the_coordinator() -> None:
    # Verifies: D11
    cell, ctx = _cell()
    cell.start()
    try:
        cell.curtain_broken()
        assert _wait_for(ctx, "LockIn(CurtainBroken)")
    finally:
        cell.stop()


def test_dispatch_reaches_the_controller_through_the_hardware() -> None:
    # Verifies: D3 (Dispatch -> hardware -> Job to the controller)
    cell, ctx = _cell()
    cell.start()
    try:
        cell.dispatch(Robot.B)
        assert _wait_for(ctx, "In(B, Job)")
        assert _wait_for(ctx, "Out(B, Request)")
        assert _wait_for(ctx, "LockOut(Granted(B))")
    finally:
        cell.stop()


def test_stop_records_a_thread_that_does_not_end() -> None:
    """A join that times out returns exactly as a clean one does, so a component
    that hung would otherwise leave no trace and the run would look normal.
    A thread that ignores the stop flag stands in for one (its own list is
    reached directly: there is no way to make a real component hang on demand).

        # Verifies: Cell.stop reports a thread that outlives its join
    """
    cell, ctx = _cell()
    cell.start()
    stubborn = threading.Thread(target=lambda: time.sleep(JOIN_SECONDS + 1), name="stubborn")
    stubborn.start()
    cell._threads.append(stubborn)  # noqa: SLF001 - no other way to stage a hung component
    try:
        cell.stop()
    finally:
        stubborn.join(timeout=JOIN_SECONDS + 2)
    assert ctx.failures() and "stubborn did not stop" in ctx.failures()[0]
    assert _running() == set()  # every real component still ended


def test_a_clean_run_records_no_failure() -> None:
    # Verifies: the normal path leaves failures() empty, so the check above has meaning
    cell, ctx = _cell()
    cell.start()
    cell.dispatch(Robot.A)
    assert _wait_for(ctx, "In(A, Job)")
    cell.stop()
    assert ctx.failures() == []


def test_reset_reaches_the_coordinator_and_releases_the_drives() -> None:
    """E2/D12: one operator action, delivered to the coordinator (which logs it
    and decides what follows) and to each drive (which releases its latch). The
    whole path is exercised: A is stopped in the zone by the curtain, and after
    the reset it leaves and releases the zone.

        # Verifies: D12, E2 (the reset path end to end, through Cell)
    """
    cell, ctx = _cell()
    cell.start()
    try:
        cell.dispatch(Robot.A)
        assert _wait_for(ctx, "In(A, InZone)", 4000)
        cell.curtain_broken()
        assert _wait_for(ctx, "Out(A, Stop)")
        cell.reset()
        assert _wait_for(ctx, "LockIn(Reset)")
        assert _wait_for(ctx, "LockOut(Resume(A))")
        # the drive answered the Move(Out), so the zone is released again
        assert _wait_for(ctx, "Out(A, Release)", 4000)
    finally:
        cell.stop()
    assert ctx.failures() == []
