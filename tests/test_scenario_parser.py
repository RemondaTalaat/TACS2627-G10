"""Unit tests for the scenario-file parser: the format of TEST.md, section 3.3,
its defaults, comments and blank lines, every item, and malformed lines.

    # Verifies: TEST.md, section 3.3 (scenario file format)
"""

from __future__ import annotations

import pytest

from cell.messages import Motion, Robot
from scenario_runner import Scenario, parse_scenario

A, B = Robot.A, Robot.B


def test_defaults() -> None:
    sc = parse_scenario("")
    assert sc == Scenario()
    assert sc.travel_ms == 1000
    assert sc.work_ms == 500
    assert sc.dispatches == []
    assert sc.curtain_ms is None
    assert sc.stuck is None


def test_comments_and_blank_lines_are_ignored() -> None:
    text = """
# a full-line comment

travel = 250    # an inline comment
work = 750
"""
    assert parse_scenario(text) == Scenario(travel_ms=250, work_ms=750)


def test_travel_and_work_are_parsed() -> None:
    sc = parse_scenario("travel = 1500\nwork = 250\n")
    assert sc.travel_ms == 1500
    assert sc.work_ms == 250


def test_dispatches_are_parsed_regardless_of_line_order() -> None:
    # TEST.md, section 3.3, gives the dispatch lines no order, and run() sorts
    # the script it builds from them, so the parser's own ordering is not part
    # of the contract. Assert the entries, not the order.
    sc = parse_scenario("dispatch b at 2000\ndispatch a at 0\n")
    assert set(sc.dispatches) == {(A, 0), (B, 2000)}


def test_curtain_is_parsed() -> None:
    assert parse_scenario("curtain at 1500\n").curtain_ms == 1500


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("stuck = a in", (A, Motion.IN)),
        ("stuck = a out", (A, Motion.OUT)),
        ("stuck = b in", (B, Motion.IN)),
        ("stuck = b out", (B, Motion.OUT)),
    ],
)
def test_stuck_is_parsed(line: str, expected: tuple[Robot, Motion]) -> None:
    assert parse_scenario(line).stuck == expected


@pytest.mark.parametrize(
    ("text", "line_number", "bad_text"),
    [
        ("curtain = soon\n", 1, "curtain = soon"),
        ("# a comment\n\ntravel = soon\n", 3, "travel = soon"),
        ("dispatch c at later\n", 1, "dispatch c at later"),
    ],
)
def test_malformed_line_names_its_line_and_text(
    text: str, line_number: int, bad_text: str
) -> None:
    with pytest.raises(ValueError) as caught:
        parse_scenario(text)
    message = str(caught.value)
    assert str(line_number) in message
    assert bad_text in message
