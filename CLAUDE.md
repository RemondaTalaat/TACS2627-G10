# Project rules for AI agents

The agent context file for this project (TACS 2026/27, assignment II, problem
10, group G10): a two-robot work-zone controller in Python 3.12. This is the one
place the rules live. `AGENTS.md` and `.github/copilot-instructions.md` point
here rather than repeating them, so Claude Code, OpenCode, Antigravity, Cursor
and GitHub Copilot are all given this file and there is no second copy to
drift.

Read [SPEC.md](SPEC.md) first, then [TEST.md](TEST.md). They are the reference:
**if the code and the specification disagree, stop and say so, and do not change
a property or an expected log to make a test pass.**

## Architecture

- One component per active object (two `RobotController`s, one `Coordinator`):
  a decision function `on_input(state, message) -> (new_state, actions)` that
  **only decides** (no I/O, no threads, no clock), and a thread (`run`) that
  does what was decided.
- `Cell` builds the whole system, the fake hardware included: its constructor
  is given the robots' times (D9) and the hardware settings, and creates the
  components and their inbox queues; `Cell.start` starts their threads.
  Components get their queues there, never from each other. It knows nothing
  of the scenario.
- `RunContext(speed)` advances the cell's clock `speed` times faster than real
  time (`now_ms` reports cell time and queue waits convert back to real
  seconds), so the controller and hardware work entirely in cell time without
  knowing `speed`. The test driver passes `Timing.SPEC` and the scenario's
  hardware times unchanged, paces operator actions against `now_ms`, and returns
  the log already in cell time with no conversion.
- The environment is the operator (who dispatches jobs) and the person who may
  break the curtain, both played by the tests. The operator talks only to the
  robots' hardware (D3); the curtain is tripped into the coordinator (D11). The
  hardware is a fake driver, one thread per robot, inside the system.
- Only the inbox queues and the run context (the clock, the event log and the
  stop flag) are shared; SPEC.md, section 3.4, says how each is protected. Every
  message is logged, in the format of the expected logs (SPEC.md, Table 4).
- `scenarios/`: scenario files and expected logs (`*.expected.txt`). One test
  runs every file there; to add a scenario, add its file, and its expected log
  if its outcome is known.
- The expected logs are written by the students (the oracles). Propose changes,
  but do not edit them unless asked.

## Conventions

- One small task at a time. Run the one command, `python scripts/check.py`
  (`pytest`, `ruff check .` and `mypy src tests scripts`), before reporting a
  task finished, and report any failure as it is.
- Every timing value is a named constant that matches SPEC.md (required times:
  `MAX_DWELL`, `STOP_LIMIT`, `GRANT_LIMIT`, `ZONE_LIMIT`, `MOVE_TIMEOUT`,
  `RESET_LIMIT`) or TEST.md (test and hardware values: `TRAVEL`, `WORK_TIME`,
  `speed`, `SLACK`).
- Test first: each task starts from a scenario that fails (its file and expected
  log, written from the specification). Implement just enough for it to pass,
  then refactor with every scenario passing. Never edit an expected log to make
  a test pass.
- Every failure found by a test becomes a regression test.
- A time bound in an expected log (`after 5000 of t1`, `within 11000 of t1`) is
  a required time of SPEC.md, named in a comment (`# P5: MAX_DWELL`).
- An expected log is written from the specification (S1's sequence diagram in
  SPEC.md, or the scenario's description in TEST.md), never from the program's
  output. If a test shows they differ, stop and say so.
- Tests on threads keep wide margins: no scenario may depend on the order of two
  events less than half a second apart (in the cell's time); where events happen
  together, the expected log lists every order allowed.
- Traceability: every item in SPEC.md and TEST.md has an id (J journeys, A/E
  flows, P properties, T transitions, D decisions, S scenarios). Code that
  provides one carries `# Implements: P1`; a test that checks one carries
  `# Verifies: P1`. Say which ids each change serves.

## Forbidden

- shared mutable state between components other than the clock, the log and the
  stop flag (send a message instead)
- unbounded queues: always `queue.Queue(maxsize=RunContext.QUEUE)`, never a bare
  `queue.Queue()`
- `time.sleep`, `time.monotonic` or any clock read inside a decision function;
  a decision function takes no time and starts no thread
- `async` / `asyncio` or any form of green/virtual thread: use real
  `threading.Thread`, one per component, with a bounded blocking queue read via
  `get(timeout=...)`
- a bare `except:` or a broad `except Exception:` that swallows errors; catch
  the specific exception (`queue.Empty`, `queue.Full`)
- any library beyond the Python standard library and the dev tools (`pytest`,
  `ruff`, `mypy`), without the teachers' approval
- blocking on a queue or a thread `join()` without a timeout, so no thread can
  hang the run

## Running

```
python scripts/check.py        # the one command: pytest, ruff and mypy, each run even if another fails
```

Each check on its own, when that is what you want:

```
pytest                         # runs every scenario through tracecheck; checks P1
ruff check .                   # style and lint, no warnings
mypy src tests scripts         # types, no warnings
REPEAT=10 pytest -k scenario   # run each scenario 10 times (for S5 and flaky timing)
```
