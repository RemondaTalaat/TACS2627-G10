"""One test runs every scenario file through the driver, checks P1 over the
whole log, and has tracecheck compare the actual log with the expected log
(TEST.md, section 3.1). Run with ``pytest``.

    # Verifies: P1, P2, P3, P4 (and the protocol, via the expected logs)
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


def both_in_zone(log: list[Entry]) -> bool:
    """P1 over the whole log: true if the two robots are ever in the zone at
    once. A robot is in the zone from ``In(X, InZone)`` until ``In(X, Clear)``
    or ``Out(X, Stop)``.

        # Verifies: P1
    """
    inside: set[str] = set()
    for e in log:
        for who in ("A", "B"):
            if e.text == f"In({who}, InZone)":
                inside.add(who)
            elif e.text in (f"In({who}, Clear)", f"Out({who}, Stop)"):
                inside.discard(who)
        if len(inside) > 1:
            return True
    return False


def write_actual(path: Path, log: list[Entry]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(f"{e.text}  # {e.time_ms} ms\n" for e in log), encoding="utf-8"
    )


@pytest.mark.parametrize(
    "scenario_file", sorted(SCENARIOS.glob("*.txt")), ids=lambda p: p.stem
)
def test_every_scenario_file(scenario_file: Path) -> None:
    repeat = int(os.environ.get("REPEAT", "10" if scenario_file.stem == "s5_race" else "1"))
    expected = scenario_file.with_suffix(".expected.txt")
    for _ in range(repeat):
        scenario = parse_scenario(scenario_file.read_text(encoding="utf-8"))
        log = run(scenario, SPEED)
        assert not both_in_zone(log), "P1 violated: both robots in the zone"
        actual = ACTUALS / f"{scenario_file.stem}.actual.txt"
        write_actual(actual, log)
        result = subprocess.run(
            [sys.executable, str(TRACECHECK), str(expected), str(actual), "--slack", str(SLACK_MS)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
