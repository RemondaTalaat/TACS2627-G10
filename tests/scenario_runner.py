"""The test driver: reads a scenario file, plays the operator on the test's
thread, and returns the log in the cell's time (TEST.md, section 3.1, 3.2).

The scenario parser below is complete; ``run`` is the test-first target.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from cell.messages import Entry, Robot

_ROBOTS = {"a": Robot.A, "b": Robot.B}


@dataclass
class Scenario:
    travel_ms: int = 1000
    work_ms: int = 500
    dispatches: list[tuple[Robot, int]] = field(default_factory=list)
    curtain_ms: int | None = None


def parse_scenario(text: str) -> Scenario:
    """Parse a scenario file (TEST.md, section 3.3). Lines:
    ``travel = N`` | ``work = N`` | ``dispatch a at N`` | ``curtain at N``;
    ``#`` starts a comment."""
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
        else:
            raise ValueError(f"scenario line {number}: cannot parse {line!r}")
    sc.dispatches.sort(key=lambda d: d[1])
    return sc


def run(scenario: Scenario, speed: int) -> list[Entry]:
    """Start the cell with its times divided by ``speed``, play the operator's
    dispatches and curtain break at their times, wait for the run to end, stop
    the cell, and return the whole log (in the cell's time).

    TODO (test-first, S1): build the RunContext(speed), Timing.SPEC, Config from
    the scenario; start a Cell; sleep-and-act through the dispatches and the
    curtain in real time (scenario time / speed); end the run GRANT_LIMIT + 2 s
    (cell time) after the last dispatch; stop and return ctx.log()."""
    raise NotImplementedError("S1 generate step: implement the test driver")
