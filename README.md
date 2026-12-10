# Two robots sharing a work zone

TACS 2026/27, Assignment II, problem 10, group G10. A controller for two
robots that share one work zone, built as concurrent active objects and checked
by timed scenario tests, following the teaching team's airlock worked example.

- **[SPEC.md](SPEC.md)**: requirements and design (context, journeys J1–J4,
  flows A1, E1 and E2, temporal properties P1–P7, the state machines M1 and M2,
  the message table, and the design decisions D1–D12).
- **[TEST.md](TEST.md)**: the test plan: the adequacy criteria, the scenarios
  S1 to S19 with their inputs and expected logs, and how the tests are built.
- **[CLAUDE.md](CLAUDE.md)**: the agent context file (architecture, conventions,
  forbidden constructs).
- **[AGENT_LOG.md](AGENT_LOG.md)**, **[RETROSPECTIVE.md](RETROSPECTIVE.md)**:
  the process record.

## Layout

```
src/cell/        the controller and fake hardware (one file per component)
tests/           the unit tests, the test driver, and the one test that runs every scenario
scenarios/       scenario files (*.txt) and expected logs (*.expected.txt)
scripts/         check.py, the one command that runs every check
tracecheck/      the provided log checker (Python stdlib only)
.github/         the CI workflow, which runs that one command on every push and pull request
AGENTS.md        points agents at CLAUDE.md, as .github/copilot-instructions.md does
```

## Status

Complete for version 1: the five active objects (two robot controllers, the
coordinator and the two fake hardware threads), the FIFO zone protocol, both
modelled faults — the broken light curtain (E1, P4) and a drive that fails to
confirm a move (E1, P6) — and the reset that brings the cell back into service
afterwards (E2, P7). 128 tests pass, `ruff` and `mypy` report no warnings.

- **Requirements:** P1 (never both robots in the zone) is checked over every
  scenario's whole log, and P2 to P6 are checked from the log with their time
  bounds; S10 brings P2 and P3 close to their limits, and `SLACK` is kept at
  200 ms so that P4's 1 s bound is tested rather than swallowed by tolerance.
- **Coverage:** the 19 scenarios take every transition of both state machines
  (T1–T23) and reach every state, as TEST.md, section 2, sets out; the decision
  functions are reviewed against Figures 4 (M1) and 5 (M2) of SPEC.md,
  section 3.3, including the messages that must be ignored.
- **Reset:** an emergency no longer ends the run. On reset the coordinator
  commands the robot that holds the zone out of it, and the zone becomes
  available again only once that robot's *clear* sensor confirms it has left
  (E2, D12) — which is what keeps P1 true across a reset rather than assuming
  it. A request made while the cell was blocked is queued and served then.
- **Out of scope** (SPEC.md, section 2.4): restoring the curtain's beam, and
  any interlock that would check it before a reset, and faults other than the
  two above.

`robot_controller.py` and `coordinator.py` are the heart of the controller:
each is a decision function, `on_input`, that maps one to one onto its state
machine, with the thread loop beside it. Read those two first.

## Run

`python scripts/check.py` is the one command that runs every check: `pytest`
(the unit tests, and every scenario in `scenarios/` through `tracecheck`),
`ruff check .` and `mypy src tests scripts`. It runs all three even when one
fails, and
exits non-zero if any did. CI runs the same command. Only the dev tools need
installing; `pytest` finds `src/` and `tests/` through the `pythonpath` set in
`pyproject.toml`, so the package itself is not installed.

```
pip install --group dev      # pip 25.1+, or: uv sync  (dev is a dependency group, not an extra)
python scripts/check.py      # every check: pytest, ruff, mypy
```

Each check can also be run on its own:

```
pytest                       # runs every scenario through tracecheck; checks P1
ruff check .                 # lint, no warnings
mypy src tests scripts       # types, no warnings
REPEAT=10 pytest -k scenario # run each scenario 10 times (S5's race, and flaky timing)
```

The scenarios run on real threads with `RunContext` advancing cell time five
times faster than real time (while converting queue waits to real seconds), so
logs and expected logs are already in the cell's own time without conversion
(TEST.md, section 3.4). Each run writes its log to
`tests/actuals/<name>.actual.txt`; to check one by hand:

```
python tracecheck/tracecheck.py scenarios/s1_main.expected.txt tests/actuals/s1_main.actual.txt --slack 1000
```
