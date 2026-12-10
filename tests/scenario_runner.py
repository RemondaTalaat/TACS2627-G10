"""The test driver: reads a scenario file, plays the operator on the test's
thread, and returns the log in the cell's time (TEST.md, section 3.1, 3.2).

The parser reads a scenario file; ``run`` plays it against a Cell.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from cell.cell import Cell
from cell.messages import Entry, Motion, Robot
from cell.robot_controller import Timing
from cell.robot_hardware import TRAVEL, WORK_TIME, Config
from cell.run_context import RunContext

END_MARGIN_MS = 2000  # the "+ 2 s" of TEST.md, section 3.2, after ZONE_LIMIT
SPEED = 5  # TEST.md, Table 7: how much faster than real time the scenarios run
SLACK_MS = 200  # TEST.md, Table 7: how late a bounded line may be beyond its bound

class RunFailed(RuntimeError):
    """The plumbing failed during a run: an inbox stayed full, or a component's
    thread did not stop. The scenario's own verdict would be meaningless, so the
    run is reported as failed rather than compared with an expected log."""


_ROBOTS = {"a": Robot.A, "b": Robot.B}
_MOTIONS = {"in": Motion.IN, "out": Motion.OUT}


@dataclass
class Scenario:
    travel_ms: int = TRAVEL
    work_ms: int = WORK_TIME
    dispatches: list[tuple[Robot, int]] = field(default_factory=list)
    curtain_ms: int | None = None
    reset_ms: int | None = None
    stuck: tuple[Robot, Motion] | None = None


def parse_scenario(text: str) -> Scenario:
    """Parse a scenario file (TEST.md, section 3.3). Lines:
    ``travel = N`` | ``work = N`` | ``dispatch a at N`` | ``curtain at N`` |
    ``reset at N`` | ``stuck = a in``; ``#`` starts a comment."""
    sc = Scenario()
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if m := re.fullmatch(r"travel\s*=\s*(\d+)", line):
            sc.travel_ms = int(m.group(1))
        elif m := re.fullmatch(r"work\s*=\s*(\d+)", line):
            sc.work_ms = int(m.group(1))
        elif m := re.fullmatch(r"dispatch\s+([ab])\s+at\s+(\d+)", line):
            sc.dispatches.append((_ROBOTS[m.group(1)], int(m.group(2))))
        elif m := re.fullmatch(r"curtain\s+at\s+(\d+)", line):
            sc.curtain_ms = int(m.group(1))
        elif m := re.fullmatch(r"reset\s+at\s+(\d+)", line):
            sc.reset_ms = int(m.group(1))
        elif m := re.fullmatch(r"stuck\s*=\s*([ab])\s+(in|out)", line):
            sc.stuck = (_ROBOTS[m.group(1)], _MOTIONS[m.group(2)])
        else:
            raise ValueError(f"scenario line {number}: cannot parse {line!r}")
    sc.dispatches.sort(key=lambda d: d[1])
    return sc


def _wait_until(ctx: RunContext, cell_ms: int, speed: int) -> None:
    """Block the test's own thread until the cell's clock reaches ``cell_ms``.
    The cell's clock runs ``speed`` times faster than real time (SPEC.md, D9),
    so a cell-time wait is that much shorter in real seconds."""
    while (left := cell_ms - ctx.now_ms()) > 0:
        time.sleep(left / (1000 * speed))


def run(scenario: Scenario, speed: int) -> list[Entry]:
    """Start the cell with a ``RunContext(speed)`` clock, play the operator's
    dispatches and curtain break at their times, wait for the run to end, stop
    the cell, and return the whole log (in the cell's time).

    The cell is given the required times of SPEC.md and the scenario's hardware
    times unchanged: it is the run context's clock that runs ``speed`` times
    faster, and it reports the cell's own time, so nothing inside the system
    knows about ``speed`` (SPEC.md, D9) and the log needs no conversion.

    The run ends when no operator action is still planned and ZONE_LIMIT + 2 s
    has passed since the last dispatch: long enough for that job to be served
    or for the robot to be stopped, and finite even when a robot never finishes
    (TEST.md, section 3.2).
    """
    ctx = RunContext(speed)
    timing = Timing.SPEC
    configs = {
        robot: Config(
            travel_ms=scenario.travel_ms,
            work_ms=scenario.work_ms,
            stuck=(
                scenario.stuck[1]
                if scenario.stuck is not None and scenario.stuck[0] == robot
                else None
            ),
        )
        for robot in Robot
    }
    cell = Cell(ctx, timing, configs)

    # The operator's whole script, in time order: ("dispatch", robot), or
    # ("curtain", None), or ("reset", None). A dispatch planned for the same
    # instant as the curtain or the reset goes first (the sort is stable).
    script: list[tuple[int, str, Robot | None]] = [
        (at, "dispatch", robot) for robot, at in scenario.dispatches
    ]
    if scenario.curtain_ms is not None:
        script.append((scenario.curtain_ms, "curtain", None))
    if scenario.reset_ms is not None:
        script.append((scenario.reset_ms, "reset", None))
    script.sort(key=lambda action: action[0])
    last_dispatch = max((at for _, at in scenario.dispatches), default=0)
    last_action = max((at for at, _, _ in script), default=0)
    # The margin applies to the last operator action too, not only the last
    # dispatch: an action timed at the end of the run would otherwise be played
    # and the threads stopped in the same instant, with no time to receive it.
    end_ms = max(
        last_dispatch + timing.zone_limit + END_MARGIN_MS, last_action + END_MARGIN_MS
    )

    cell.start()
    try:
        for at, what, robot in script:
            _wait_until(ctx, at, speed)
            if what == "curtain":
                cell.curtain_broken()
            elif what == "reset":
                cell.reset()
            else:
                assert robot is not None
                cell.dispatch(robot)
        _wait_until(ctx, end_ms, speed)
    finally:
        # Whatever happened, every thread is stopped and joined, so one
        # scenario never leaves threads running into the next (TEST.md, 3.3).
        cell.stop()
    if failures := ctx.failures():
        trace = "".join(f"\n  {e.text}  # {e.time_ms} ms" for e in ctx.log())
        raise RunFailed("\n  ".join(["the run failed:", *failures]) + "\nthe log:" + trace)
    return ctx.log()
