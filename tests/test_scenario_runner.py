from __future__ import annotations

import time

from cell.robot_controller import Timing
from scenario_runner import END_MARGIN_MS, Scenario, run

SPEED = 5
ZONE_LIMIT = Timing.SPEC.zone_limit  # P3


def _timed_run(scenario: Scenario) -> tuple[list[str], dict[str, int], float]:
    """Run a scenario; return its log lines, their times, and how long the run
    took, converted to cell ms."""
    start = time.monotonic()
    log = run(scenario, SPEED)
    took = (time.monotonic() - start) * 1000 * SPEED
    return [e.text for e in log], {e.text: e.time_ms for e in log}, took


def test_curtain_is_played_at_its_time_and_the_run_lasts_zone_limit_plus_margin() -> None:
    # No dispatch: the run counts from the start, so it ends at
    # ZONE_LIMIT + END_MARGIN_MS. The coordinator logs the curtain.
    texts, times, took = _timed_run(Scenario(curtain_ms=1000))
    assert texts == ["LockIn(CurtainBroken)"]
    assert 1000 <= times["LockIn(CurtainBroken)"] <= 1000 + 500  # never early
    assert took >= ZONE_LIMIT + END_MARGIN_MS


def test_run_never_ends_before_the_curtain() -> None:
    texts, times, _ = _timed_run(Scenario(curtain_ms=16000))
    assert texts == ["LockIn(CurtainBroken)"]
    assert times["LockIn(CurtainBroken)"] >= 16000
