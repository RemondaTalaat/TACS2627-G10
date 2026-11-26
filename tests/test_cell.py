"""Tests for the Cell assembler (SPEC.md, section 3.4, Table 5): it starts the
five components' threads, routes the operator's and the environment's inputs to
the right inbox, and stops every thread without hanging.

    # Verifies: D1 (one thread and inbox per component), D3 (the operator talks
    # only to the robot's hardware), D11 (the curtain goes to the coordinator)
"""

from __future__ import annotations

import threading
import time

import pytest

from cell.cell import Cell
from cell.messages import Robot
from cell.robot_controller import Timing
from cell.robot_hardware import Config
from cell.run_context import RunContext

SPEED = 5


def _cell() -> tuple[Cell, RunContext]:
    ctx = RunContext(SPEED)
    return Cell(ctx, Timing.SPEC, Config()), ctx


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
    before = threading.active_count()
    cell, _ = _cell()
    cell.start()
    try:
        assert len(cell.threads) == 5
    finally:
        cell.stop()
    assert all(not t.is_alive() for t in cell.threads)
    assert threading.active_count() == before


def test_curtain_goes_to_the_coordinator() -> None:
    # Verifies: D11
    cell, ctx = _cell()
    cell.start()
    try:
        cell.curtain_broken()
        assert _wait_for(ctx, "LockIn(CurtainBroken)")
    finally:
        cell.stop()


@pytest.mark.xfail(reason="needs RobotHardware.run (fake hardware)", strict=True)
@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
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
