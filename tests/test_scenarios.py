"""One test runs every scenario file through the driver, checks P1 over the
whole log, and has tracecheck compare the actual log with the expected log
(TEST.md, section 3.1). Run with ``pytest``.

    # Verifies: J1-J4, A1, E1, E2, P1, P2, P3, P4, P5, P6, P7 (and the
    #           protocol, via the expected logs)
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

from cell.messages import Clear, Entry, Motion, Move, Robot
from cell.run_context import RunContext
from scenario_runner import SLACK_MS, SPEED, parse_scenario, run

ROOT = Path(__file__).resolve().parent.parent
SCENARIOS = ROOT / "scenarios"
ACTUALS = ROOT / "tests" / "actuals"
TRACECHECK = ROOT / "tracecheck" / "tracecheck.py"
RACE_RUNS = 10  # criterion 4: a scenario with alternatives runs at least this often
ALTERNATIVE = re.compile(r"\(alternative (\d+) of \d+\)")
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
    it breaks P1 and the second half of P4. The reset of E2 needs no exception
    here, and that is by design (D12): a reset does not declare the robot out,
    it tells the robot to leave, so the window closes on the same
    ``In(X, Clear)`` as every other exit (S17). An earlier draft of this oracle
    expected to need a reset event to clear a stopped robot; the design chosen
    for E2 made that unnecessary, which is a good sign for it.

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


def test_the_p1_oracle_matches_the_log_format() -> None:
    """``both_in_zone`` recognises the zone by two literal log lines. If the
    renderer of SPEC.md, Table 4, ever changed, the oracle would match nothing
    and still return False, so P1 would be checked by nothing at all and every
    scenario would keep passing. The two are tied together here: the literals
    come from the renderer, and the oracle must react to exactly them.

        # Verifies: the P1 oracle of criterion 2, against Table 4's rendering
    """
    ctx = RunContext(speed=1)
    ctx.out(Robot.A, Move(Motion.IN))  # a robot is told to enter: the window opens
    ctx.inp(Robot.A, Clear())  # its clear sensor reports: the window closes
    entered, left = (e.text for e in ctx.log())
    assert (entered, left) == ("Out(A, Move(In))", "In(A, Clear)")
    assert both_in_zone([Entry(0, entered), Entry(1, "Out(B, Move(In))")])
    assert not both_in_zone(
        [Entry(0, entered), Entry(1, left), Entry(2, "Out(B, Move(In))")]
    )


def write_actual(path: Path, log: list[Entry]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{e.text}  # {e.time_ms} ms\n" for e in log), encoding="utf-8")


def has_alternatives(expected: Path) -> bool:
    """True if the expected log offers alternatives (a line ``or``), so that
    concurrency decides which one a run matches (criterion 4)."""
    text = expected.read_text(encoding="utf-8")
    return any(line.split("#", 1)[0].strip() == "or" for line in text.splitlines())


def report_alternatives(stem: str, matched: list[int]) -> None:
    """Criterion 4 asks how often each outcome happened. Print the tally, which
    ``pytest -s`` shows, and write it next to the run's traces, which is where
    it can be read after an ordinary run."""
    tally = Counter(matched)
    text = f"{stem}: {len(matched)} runs\n" + "".join(
        f"  alternative {n}: {tally[n]} run(s)\n" for n in sorted(tally)
    )
    print("\n" + text, end="")
    (ACTUALS / f"{stem}.alternatives.txt").write_text(text, encoding="utf-8")


@pytest.mark.parametrize("scenario_file", SCENARIO_FILES, ids=lambda p: p.stem)
def test_every_scenario_file(scenario_file: Path) -> None:
    expected = scenario_file.with_suffix(".expected.txt")
    # Criterion 4: a scenario whose expected log has alternatives runs at least
    # RACE_RUNS times, whatever REPEAT says, so `REPEAT=1 pytest` cannot quietly
    # reduce the only concurrency test to a single run.
    repeat = int(os.environ.get("REPEAT", "1"))
    if has_alternatives(expected):
        repeat = max(repeat, RACE_RUNS)
    matched: list[int] = []
    for run_number in range(1, repeat + 1):
        scenario = parse_scenario(scenario_file.read_text(encoding="utf-8"))
        log = run(scenario, SPEED)
        # Write the trace before judging it: a P1 failure is the one that most
        # needs its log, so it must not be lost to the assertion below. When a
        # scenario is run more than once, each run also keeps its own copy, so a
        # flake on run 3 is still readable; `<name>.actual.txt` is the last run,
        # which is what `tracecheck --dir` compares by hand.
        actual = ACTUALS / f"{scenario_file.stem}.actual.txt"
        write_actual(actual, log)
        if repeat > 1:
            write_actual(ACTUALS / f"{scenario_file.stem}.run{run_number}.actual.txt", log)
        assert not both_in_zone(log), f"P1 violated: both robots in the zone, see {actual}"
        result = subprocess.run(
            [sys.executable, str(TRACECHECK), str(expected), str(actual), "--slack", str(SLACK_MS)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        found = ALTERNATIVE.search(result.stdout)
        matched.append(int(found.group(1)) if found else 1)
    if repeat > 1:
        report_alternatives(scenario_file.stem, matched)
