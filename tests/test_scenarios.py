"""One test runs every scenario file through the driver, checks P1 over the
whole log, and has tracecheck compare the actual log with the expected log
(TEST.md, section 3.1). Run with ``pytest``.

    # Verifies: P1, P2, P3, P4, P5 (and the protocol, via the expected logs)
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from cell.messages import Entry
from scenario_runner import parse_scenario, run

ROOT = Path(__file__).resolve().parent.parent
SCENARIOS = ROOT / "scenarios"
ACTUALS = ROOT / "tests" / "actuals"
TRACECHECK = ROOT / "tracecheck" / "tracecheck.py"
SPEED = 5
SLACK_MS = 1000

# The scenario files only: an expected log is named `*.expected.txt`, so a bare
# `*.txt` glob picks it up too, and parsing one as a scenario can only fail.
SCENARIO_FILES = sorted(p for p in SCENARIOS.glob("*.txt") if not p.name.endswith(".expected.txt"))


def both_in_zone(log: list[Entry]) -> bool:
    """P1 over the whole log, checked for *partial* presence too: a robot
    occupies the zone from the moment it is told to move in
    (``Out(X, Move(In))``) until its *clear* sensor confirms it has left
    (``In(X, Clear)``). True if the two robots ever overlap.

    An emergency stop is **not** an exit: the robot halts where it is, which may
    be in the zone (S2) or partway in or out (S7, S8). SPEC.md, section 2.4,
    counts partial presence as being in the zone, and the coordinator latches
    ``Emergency`` (D7) exactly because the zone stays occupied. So a stopped
    robot stays in the zone for the rest of the log, and anything entering after
    it breaks P1 and the second half of P4. Nothing may legitimately follow,
    since resetting the cell is out of scope (section 2.4); if a reset is ever
    modelled, its event is what clears a stopped robot.

        # Verifies: P1 (even partially), P4 (no robot enters after a stop)
    """
    inside: set[str] = set()
    for e in log:
        for who in ("A", "B"):
            if e.text == f"Out({who}, Move(In))":
                inside.add(who)
            elif e.text == f"In({who}, Clear)":
                inside.discard(who)
        if len(inside) > 1:
            return True
    return False


# --- the P1 oracle's own test ---------------------------------------------
# Hand-written traces, in the log format of SPEC.md, Table 4, never from the
# program's output. The oracle for the severest property has to be checked
# itself: otherwise a scenario can pass because the check is blind rather than
# because the run was safe.

_A_CYCLE = [  # A's whole journey, J1: enters, works, leaves (S1's first half)
    "In(A, Job)",
    "Out(A, Request)",
    "LockOut(Granted(A))",
    "Out(A, Move(In))",
    "In(A, InZone)",
    "Out(A, StartTimer(5000))",
    "In(A, Done)",
    "Out(A, StopTimer)",
    "Out(A, Move(Out))",
    "In(A, Clear)",
    "Out(A, Release)",
]
_A_STOPPED_IN_ZONE = [  # E1 in the zone: the curtain breaks while A works (S2)
    *_A_CYCLE[:6],
    "LockIn(CurtainBroken)",
    "LockOut(Stop(A))",
    "Out(A, Stop)",
    "Out(A, StopTimer)",
]
_A_STOPPED_ENTERING = [  # E1 while entering: A never reports InZone (S7)
    *_A_CYCLE[:4],
    "LockIn(CurtainBroken)",
    "LockOut(Stop(A))",
    "Out(A, Stop)",
]
_A_STOPPED_LEAVING = [  # E1 by move timeout: A halts part way out, never clear (S9)
    *_A_CYCLE[:9],
    "In(A, Timeout)",
    "Out(A, Stop)",
    "Out(A, Alarm)",
]
_B_ENTERS = ["LockOut(Granted(B))", "Out(B, Move(In))", "In(B, InZone)"]


def _trace(*texts: str) -> list[Entry]:
    """A log of hand-written lines; the times are irrelevant to P1."""
    return [Entry(100 * i, text) for i, text in enumerate(texts)]


@pytest.mark.parametrize(
    ("log", "violates"),
    [
        # one robot at a time, then the other: safe (S1, S5, S6)
        (_trace(*_A_CYCLE, *_B_ENTERS, "In(B, Clear)", "Out(B, Release)"), False),
        # B is told to move in while A is in the zone: the plain violation
        (_trace(*_A_CYCLE[:5], "Out(B, Move(In))"), True),
        # B is told to move in while A is only part way out (section 2.4)
        (_trace(*_A_CYCLE[:9], "Out(B, Move(In))"), True),
        # the emergency scenarios themselves are safe: nothing follows the stop
        (_trace(*_A_STOPPED_IN_ZONE), False),
        (_trace(*_A_STOPPED_ENTERING), False),
        # ... but a stopped robot has not left the zone, so an entry after it
        # breaks P1, whether it was stopped in the zone or part way in
        (_trace(*_A_STOPPED_IN_ZONE, *_B_ENTERS), True),
        (_trace(*_A_STOPPED_ENTERING, *_B_ENTERS), True),
        # a robot stopped by its own move timeout (S3, S9) halts part way in or
        # out, so it keeps the zone exactly as a curtain stop does: the alarm
        # is not an exit either, and the coordinator latches Emergency over it
        (_trace(*_A_STOPPED_LEAVING), False),
        (_trace(*_A_STOPPED_LEAVING, *_B_ENTERS), True),
    ],
    ids=[
        "A's cycle, then B's",
        "B enters while A is in the zone",
        "B enters while A is leaving",
        "A stopped in the zone, nothing after",
        "A stopped entering, nothing after",
        "B enters after A was stopped in the zone",
        "B enters after A was stopped entering",
        "A stopped leaving by its move timer, nothing after",
        "B enters after A was stopped leaving",
    ],
)
def test_both_in_zone(log: list[Entry], violates: bool) -> None:
    """The P1 check reports exactly the overlaps, and counts an
    emergency-stopped robot as still in the zone (SPEC.md, section 2.4, D7).

        # Verifies: the P1 oracle of criterion 2 (TEST.md, section 1)
    """
    assert both_in_zone(log) is violates


def write_actual(path: Path, log: list[Entry]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{e.text}  # {e.time_ms} ms\n" for e in log), encoding="utf-8")


@pytest.mark.parametrize("scenario_file", SCENARIO_FILES, ids=lambda p: p.stem)
def test_every_scenario_file(scenario_file: Path) -> None:
    repeat = int(os.environ.get("REPEAT", "10" if scenario_file.stem == "s5_race" else "1"))
    expected = scenario_file.with_suffix(".expected.txt")
    for _ in range(repeat):
        scenario = parse_scenario(scenario_file.read_text(encoding="utf-8"))
        log = run(scenario, SPEED)
        # Write the trace before judging it: a P1 failure is the one that most
        # needs its log, so it must not be lost to the assertion below.
        actual = ACTUALS / f"{scenario_file.stem}.actual.txt"
        write_actual(actual, log)
        assert not both_in_zone(log), f"P1 violated: both robots in the zone, see {actual}"
        result = subprocess.run(
            [sys.executable, str(TRACECHECK), str(expected), str(actual), "--slack", str(SLACK_MS)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
