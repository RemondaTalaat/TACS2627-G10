# Two robots sharing a work zone

TACS 2026/27, Assignment II, problem 10, group G10. A controller for two
robots that share one work zone, built as concurrent active objects and checked
by timed scenario tests, following the teaching team's airlock worked example.

- **[SPEC.md](SPEC.md)**: requirements and design (context, journeys,
  properties, state machines, design decisions).
- **[TEST.md](TEST.md)**: the test plan, covering the criteria, the scenarios
  S1 to S6, and how the tests are built.
- **[CLAUDE.md](CLAUDE.md)**: the agent context file (architecture, rules,
  forbidden constructs).
- **[AGENT_LOG.md](AGENT_LOG.md)**, **[RETROSPECTIVE.md](RETROSPECTIVE.md)**:
  the process record.

## Layout

```
src/cell/        the controller and fake hardware (one file per component)
tests/           the test driver and the one test that runs every scenario
scenarios/       scenario files (*.txt) and expected logs (*.expected.txt)
tracecheck/      the provided log checker (Python stdlib only)
```

## Status

Version 1 (lean): P1 to P4, the broken-curtain fault (E1/P3), and the FIFO zone
protocol. The movement-timeout fault (P5) and its scenario S3 are a planned
refinement (week 3).

| Done | In progress (test-first, next) |
|---|---|
| SPEC.md, TEST.md, CLAUDE.md | the component threads (`run`) |
| the two decision functions (`on_input`), complete and reviewable | the fake hardware timing |
| `messages.py`, `run_context.py` | the `Cell` wiring and the test driver `run` |
| scenarios S1, S2, S4, S5, S6 with expected logs | making S1 pass, then S2/S4/S5/S6 |

The decision functions in `robot_controller.py` and `coordinator.py` are the
heart of the controller and map one-to-one to the state machines in SPEC.md,
section 3.3; review them against Figures 5 and 6 first. The thread loops, the
fake hardware, the `Cell` assembler and the test driver `run` are marked
`NotImplementedError` with a `TODO (test-first, S1)` note: they are the minimum
test infrastructure to complete so that S1 fails first, then passes.

## Run

```
pip install -e ".[dev]"      # or: uv sync
pytest                       # runs every scenario through tracecheck; checks P1
ruff check .                 # lint, no warnings
mypy                         # types, no warnings
REPEAT=10 pytest             # run each scenario 10 times (S5 and flaky timing)
```

Check a scenario's log by hand:

```
python tracecheck/tracecheck.py scenarios/s1_main.expected.txt tests/actuals/s1_main.actual.txt --slack 1000
```
