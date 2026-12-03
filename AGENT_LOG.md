# Agent log

How group G10 used an AI coding assistant, under our own direction (Assignment,
section 7). Each entry gives the member, the tool and model, the goal, the
context, what we asked, what we accepted and how we checked it, and what we
rejected.

**The requirements, the design and the test plan are ours**: the journeys, the
properties and their times, the state machines, the design decisions, the
scenarios and their expected logs. They are the contract, and the expected logs
are our oracle. **The implementation is delegated to the assistant**: the code
and the test code are generated from that contract, one task at a time, and
reviewed against SPEC.md and TEST.md before being accepted. Where the code and
the specification disagree, the specification decides.

---

## 2026-11-17: the specification and the skeleton

**Member:** Remonda. **Tool / model:** Claude Opus 5.5.

### What we decided first

- **Problem 10 maps onto the airlock almost one to one.** The interlocker
  becomes a zone coordinator, the doors become robots, and "two doors never both
  open" becomes "two robots never both in the zone".
- **Python 3.12**, over the airlock's Rust and Java, accepting that the GIL
  forces a wider timing tolerance in the tests.
- **Three decisions**, recorded as D10, D11, P5/T5 and the version 1 scope. The
  ids here are the current ones, after the renumbering of 22 Nov.
  1. The coordinator owns the curtain and drives the emergency stop, because it
     knows which robot holds the zone.
  2. A robot auto-leaves at `MAX_DWELL` (T5), which bounds P2 and P3.
  3. A lean version 1, with the movement-timeout fault (P6) deferred to week 3.
     *Superseded on 22 Nov:* the curtain is now handled whenever a robot holds
     the zone.

### What we asked, and what we accepted

- **Goal:** lay our requirements and design out in the airlock's structure, and
  get a first implementation from them.
- **Context:** the brief, the airlock repository, and the decisions above.
- **Asked:** put our journeys, properties, state machines and decisions into
  SPEC.md and TEST.md in the airlock's layout; write the agent context file from
  our conventions; implement the two decision functions, one per state machine,
  with the plumbing left as the test-first target.
- **Accepted:** the SPEC/TEST layout and the message table, the content in them
  being ours; `tracecheck/` copied verbatim (MIT, recorded as reuse); the two
  `on_input` functions, which we traced S1 through by hand against Figures 4
  (M1) and 5 (M2).

### Still to verify

- [x] **Expected logs** are ours, written from the specification and never from
      the program's output. That is section 7's independent oracle.
- [x] **`GRANT_LIMIT` = 11 s** was inherited from the airlock. Closed on 22 Nov.
- [ ] **Airlock assumptions that must not survive the port**: two doors, a
      passage sensor, door-specific timings. Checked so far, and to keep
      checking.

---

## 2026-11-22, early evening: splitting P2, and widening E1

**Member:** Remonda. **Tool / model:** Claude Opus 5.5.

### What I decided

- **P2 split in two.** P2 bounds `Request` to `Granted` at `GRANT_LIMIT` = 9 s.
  A new P3 bounds `Request` to `InZone` at `ZONE_LIMIT` = 11 s. Both are derived
  from our own times. The rest move up: emergency stop to P4, dwell to P5,
  movement timeout to P6.
- **E1 widened.** Version 1 covered the curtain only while a robot was in the
  zone, which leaves a robot part way in or out unprotected. It is now handled
  whenever a robot holds the zone: entering (T8), in it (T7), leaving (T9). The
  coordinator keeps the holder in `Emergency`, so a stopped robot is never asked
  to move again.
- **S7 and S8** cover the two new transitions. I wrote their expected logs from
  the state machines, and rewrote the bounds in the other expected logs by hand.

### What I asked, and what I accepted

- **Goal:** carry the renumbering and the new transitions through every
  artefact, and implement the coordinator's thread.
- **Context:** SPEC.md and TEST.md with the new properties, the two state
  machines, and CLAUDE.md.
- **Asked:** update the ids in SPEC.md, TEST.md, CLAUDE.md and the code tags;
  add T8 and T9 to M1; implement the coordinator's `run` loop from M2; add unit
  tests for both state machines.
- **Accepted:** T8 and T9 in `on_input`, and `Emergency` keeping the holder,
  both traced by hand against Figures 4 and 5; the coordinator's `run` loop,
  which was the test-first target left from the setup session; the unit tests,
  including an exhaustive sneak-path check over M1, every state against every
  message a controller can receive, which automates part of criterion 3.

### What I rejected

Two at the requirements level, recorded in full in the per-member section: the
single P2 bound on an inherited 11 s, and a P1 check whose window opened at the
sensor instead of at the move command.

---

## 2026-11-22, later: reviewing the tests against the requirements

**Member:** Remonda. **Tool / model:** Claude Opus 5.5.

- **Goal:** find out whether the tests actually cover the requirements, before
  pushing anything, and fix what the review found.
- **Context:** the repository as it stood, and the brief.
- **Asked:** review the code against the requirements and report whether the
  tests cover what the requirements need; then fix the two findings I chose, and
  make `pytest`, `ruff` and `mypy` all pass.

### What I accepted, and how I checked it

- **The scenario collection.** `scenarios/*.txt` also matches the
  `*.expected.txt` logs, so 7 of the 14 cases parsed an expected log as a
  scenario and could never pass. Collection count before and after: 14 to 7.
- **The P1 oracle fix**, and a test of the oracle itself: seven traces written
  from the specification, not from any run. I checked it has teeth by running it
  against the old oracle, where the two post-emergency traces fail and the other
  five pass.
- **Writing the actual log before judging it**, so a P1 failure keeps its trace.
- **The toolchain.** `tracecheck/` excluded from ruff, and mypy given pytest's
  import roots with explicit package bases. I ran the three commands after:
  `pytest` 41 passed and 7 failed, those 7 being the test-first scenarios, with
  `ruff` and `mypy` clean.
- **`TEST_REVIEW.md`**, a coverage matrix over every journey, flow, property and
  transition. Kept out of the repository: it is my working review.

### What I rejected

- **Renaming `Timing.SPEC`** to a module-level constant to clear a `mypy` error.
  Table 5 names it as what the module exposes (D9), so the interface follows the
  specification, not the type checker. A `ClassVar` declaration keeps the name.
- **The `tracecheck/` reformat.** A `ruff format` pass had rewritten 48 lines of
  the teaching team's tool. Reverted, and the folder excluded from ruff instead.
  I had both versions run over the same logs first, to confirm the reformat was
  behaviour-preserving.
- **The P1 check treating an emergency stop as leaving the zone**, which is the
  other half of the window defect in the per-member section below.

### Still open

- [ ] **P2 and P3 are never challenged.** The largest wait any scenario produces
      is 500 ms against a 9 s bound. Needs the worst-case scenario, a robot
      queued behind one that overruns `MAX_DWELL`, and a longer run in the test
      driver.
- [ ] **`SLACK` = `STOP_LIMIT` = 1000 ms**, so P4's bound accepts a stop twice
      as late as specified.
- [ ] **P4 covers the curtain only while a robot holds the zone**, so its hazard
      is reachable while the zone is free: a person in the beam, an empty zone,
      then a dispatch. Either refine P4 and M2, or record it in section 2.4 as
      an exclusion with its hazard.
- [ ] **No scenario stops robot B**, so a coordinator that always sent `Stop(A)`
      would pass.
- [ ] **TEST.md does not describe the unit tests**, which hold 41 of the 48.

---

## 2026-11-24: splitting the work into branches for review

**Member:** Remonda. **Tool / model:** Claude Opus 5.5.

- **Goal:** get the uncommitted work onto GitHub as branches another member can
  review, one concern per branch.
- **Context:** the working tree and the commit history.
- **Asked:** classify the uncommitted changes, split them into branches that can
  be reviewed separately, and stage each one for me to commit.
- **Accepted:** a three-way split, being the specification refinement and the
  code it drove, the test harness and the toolchain, and the review document. I
  checked each staged diff, and that the branches together leave the working
  tree as it was. Also the generated `*.egg-info/` dropped from the index, and
  `.coverage` ignored.

### What I rejected

- **The assistant's commit message** for the test branch, which I rewrote.
- **Pushing `main` first**, advised so that the first pull request's diff would
  be clean. It would put an unreviewed commit on `main`, so the commit stays in
  the pull request, where another member sees it.
- **A wrong count.** 34 tests were reported as untracked, where re-running the
  collection file by file gives 21. An assistant's summary is not evidence.

---

## 2026-11-29: specifying P6 (move timeout) and S3 / S9

**Member:** Tiago. **Tool / model:** Antigravity CLI (AGY).

- **Goal:** specify the week 3 movement-timeout fault (`P6`, `MOVE_TIMEOUT` = 2 s) and its end-to-end test scenarios (`S3`, `S9`) in `SPEC.md` and `TEST.md` before writing code.
- **Context:** `SPEC.md`, `TEST.md`, and `CLAUDE.md`.
- **Asked:** propose the specification and test plan changes for `P6` (unconfirmed `Move(In)` or `Move(Out)` within `MOVE_TIMEOUT`), including the new transitions in `M1` and `M2`, the `Alarm` message to latch `Emergency` in the coordinator, and the scenario definitions.
- **Accepted:** promoting `P6` to active requirements; adding `T15` (`Entering` timeout) and `T16` (`Leaving` timeout) to `M1` emitting `Stop` and `Alarm`; adding `Alarm` to Table 4 and `T17` to `M2` so the coordinator latches `Emergency` and keeps the holder; adding `StopTimer` to `T8` and `T9` so a broken curtain cancels any running move timer.

### What I rejected

- **Dropping `StopTimer` in transition `T4`** (recorded below).
- **Leaving `T16` (`Leaving` timeout) covered only by unit tests**, without an end-to-end scenario in `TEST.md` (recorded below).

---

## 2026-11-29, later: test-first implementation of P6 (`S3` and `S9`)

**Member:** Tiago. **Tool / model:** Antigravity CLI (AGY).

- **Goal:** implement the movement-timeout fault (`P6`, `MOVE_TIMEOUT` = 2 s) across the system following the test-first workflow, and verify all 9 scenarios (`S1`–`S9`).
- **Context:** updated `SPEC.md` (M1 transitions `T1`–`T9`, `T15`, `T16`; M2 transitions `T10`–`T14`, `T17`; `Alarm` message) and `TEST.md` (`S3`, `S9`, `stuck = <robot> <in|out>`).
- **Asked:**
  1. First, extend `parse_scenario` in `tests/scenario_runner.py` for `stuck = <a|b> <in|out>`, write `scenarios/s3_move_timeout_in.{txt,expected.txt}` and `scenarios/s9_move_timeout_out.{txt,expected.txt}` from `SPEC.md`, update existing `*.expected.txt` logs with `StartTimer(2000)` / `StopTimer`, and confirm `pytest` fails before touching `src/`.
  2. Second, implement `Alarm` in `messages.py`, `T15`/`T16` and move timers in `robot_controller.py`, `T17` in `coordinator.py`, `stuck` simulation in `robot_hardware.py` and `cell.py`, and unit tests.
  3. Third, fix the `mypy` type error in `tests/test_coordinator.py:157` (`list[Message]` annotation on the test message sequence).
- **Accepted:**
  - Test-first check: `pytest` failed on all 8 move scenarios (42 passed, 8 failed) before implementation, confirming `tracecheck` caught the missing move timers.
  - Implementation diff reviewed transition-by-transition against `M1` and `M2`: `Alarm` is sender-logged (`Out(A, Alarm)`) without duplicate coordinator logging, `Coordinator` latches `Emergency` on `T17` keeping `holder` and `queue`, and `Cell` accepts per-robot `Config`.
  - Verification: all 59 tests pass (`pytest`), all 9 scenarios pass 10/10 runs under `REPEAT=10 pytest -k scenario`, and both `ruff check .` and `mypy src tests` report zero warnings.

### What I rejected

- **Skipping static type verification when `mypy` was missing from the agent's subshell `PATH`:** the agent fell back to a manual 100-character line check and reported the task finished; running `mypy src tests` in the project's `.venv` caught an untyped list literal (`list[object]` instead of `list[Message]`) at `tests/test_coordinator.py:157`, which I required fixing before committing.

---

## 2026-11-26: the `Cell` assembler

**Member:** Tiago Simões. **Tool / model:** Claude Opus 5.5.

- **Goal:** implement `Cell` (SPEC.md, Table 5), one of the three missing
  pieces, with the fake hardware and the test driver, before S1 can run.
- **Context:** SPEC.md, TEST.md, CLAUDE.md, and the existing `RobotController`,
  `Coordinator`, `RobotHardware` and `RunContext`.
- **Asked:** first, explain the project and its status; then implement `Cell`
  so that it works, test first.
- **Serves:** D1, D3, D9, D11.

### What I accepted, and how I checked it

- **Test first.** `tests/test_cell.py` was written before the code and failed
  (2 failed, `NotImplementedError`). It checks that five threads start and all
  end on `stop`, and that the curtain reaches the coordinator
  (`LockIn(CurtainBroken)`).
- **The wiring.** One bounded inbox per component, created in `Cell` and never
  passed between components. `dispatch` goes to the robot's hardware inbox, not
  its controller's (D3). `curtain_broken` goes to the coordinator (D11).
- **`stop` never hangs.** Every `join` has a timeout, so no thread can hang the
  run.
- **The checks.** Before: 41 passed, 7 failed (the scenarios). After: 43
  passed, 1 xfailed, 7 failed (the scenarios still needed the hardware and the
  test driver). `ruff` and `mypy src tests` were clean.

### Found along the way

- **The README's install command does not work.** `pip install -e ".[dev]"`
  needs `extras`, but `pyproject.toml` declares a `dependency-groups` table (CI
  uses `pip install --group dev`). To fix in the README.
- **`Cell.start` differs from Table 5.** The table says
  `start(timing, hardware config, context)`, but the code takes them in the
  constructor, with `start()` taking nothing. Either the table or the code
  should change.

### Corrections (2026-12-02)

- **Parallel work on the same piece.** `Cell` and the test driver were also
  written on other branches at the same time, and those versions reached
  `main` first (PR #4 and the P6 commit). The versions on `main` are kept,
  since they also carry the P6 `stuck` fault, and mine, on `feat/cell-wiring`,
  are not merged.
- **A slip in the agent's test driver:** it left a half-written placeholder
  block in `run` (a list built with a `Cell` that did not yet exist). The
  editor's diagnostics ("`Cell` is not defined") caught it, and it was removed
  before the tests ran.
- **What is kept:** the tests, which `main` did not have, adapted to `main`'s
  `Cell` and driver (see the next entry).
- **`Cell.start` and Table 5, resolved.** The specification was changed to
  match the code, since `main`'s `Cell`, the test driver and every test already
  build the cell that way: SPEC.md, Table 5, now gives
  `Cell(context, timing, hardware config)` and `start()`; the test
  architecture diagram in TEST.md, section 3.1, and CLAUDE.md's architecture
  rule say the same. No code changed.

---

## 2026-12-02: the missing tests (S10, S11, `Cell` and driver tests)

**Member:** Tiago Simões. **Tool / model:** Claude Opus 5.5.

- **Goal:** close two gaps recorded in the 22 Nov review: P2 and P3 were never
  challenged, and no scenario stopped robot B. Also bring the `Cell` and
  test-driver tests from `feat/cell-wiring` to `main`.
- **Context:** `main` after PR #4 and the P6 commit (59 tests passing), SPEC.md
  (M1 with the P6 move timers, M2), TEST.md, CLAUDE.md.
- **Asked:** review `main` and list what is left; then port my agent-log entry
  and write the missing tests.
- **Serves:** P1, P2, P3, P4, P5, D1, D3, D11.

### What I accepted, and how I checked it

- **S10, the longest wait (P2, P3, P5).** A's job runs past `MAX_DWELL` and its
  moves are slow (`travel = 1500`, still 500 ms inside `MOVE_TIMEOUT`), so B,
  dispatched at 0.5 s, waits for A's whole entry, stay and exit: granted after
  about 7.5 s of the 9 s allowed. Before, the longest wait in any scenario was
  about 0.5 s. The expected log was worked out from M1 and M2 before the first
  run, with the cell times in its header comment.
- **S11, the curtain stops B (P4).** The mirror of S2. To check that it has
  teeth, the coordinator was broken on purpose to always send `Stop(A)`: S2
  still passed and S11 failed. The coordinator was then restored.
- **`tests/test_cell.py` and `tests/test_scenario_runner.py`**, from
  `feat/cell-wiring`, rewritten for `main`'s `Cell` (per-robot configs, private
  threads) and driver (no `end_ms` helper; the run length is measured
  instead). The hardware-path test no longer needs `xfail`.
- **TEST.md:** S10 and S11 added to the scenario table, and why they add no
  transition.
- **The checks.** `pytest`: 66 passed. S10 and S11 passed 10 runs each
  (`REPEAT=10`). `ruff check .` and `mypy src tests` are clean.

### What I rejected or corrected

- **A gap between the fake hardware's specification and its code**, found
  while reviewing the expected log of S10 against SPEC.md. The expected log
  assumes A's pending `Done` never arrives once A leaves on its dwell timer.
  The code cancels it on `Move(Out)`, but TEST.md, section 3.2, and SPEC.md,
  Table 5, only say `Stop` cancels it. S4 relies on the same thing. The
  specification was completed; the expected logs did not change.

### Corrections (2026-12-02, later)

- **The specification completed**, as above: SPEC.md, Table 5 (`RobotHardware`),
  and TEST.md, section 3.2, now say that `Move(Out)` gives up the job and
  cancels a pending `Done`. No code or expected log changed; `pytest` still
  passes.

---

## 2026-12-03: B-side P6 scenarios (S12, S13) and the B T17 unit case

**Member:** Leandro. **Tool / model:** OpenCode / DeepSeek V4.1 Flash Free.

- **Goal:** close the gap that P6's move-timeout path was only exercised with
  robot A, and make the B-side coordinator claim testable rather than merely
  asserted.
- **Context:** SPEC.md (M1 T15/T16, M2 T17, P6, P1), TEST.md S3/S9, and the
  review note that no scenario exercised B's move-timeout alarm.
- **Asked:** add `stuck = b in` and `stuck = b out` scenarios with expected
  logs written from the specification, update TEST.md, and then review whether
  the new scenarios are redundant with the existing unit tests.
- **Accepted:** S12 and S13, and kept S3 and S9 as well. The unit tests check
  the decision functions, but only the scenarios exercise the threaded path and
  the event log end to end. I checked the expected logs against S3/S9, ran the
  full suite (`69 passed`), and ran S12/S13 ten times each with `REPEAT=10`.
- **Corrected:** The first draft said the S12/S13 logs show the coordinator
  latching `Emergency` and keeping B. That is not observable: the queue looks
  the same whether or not `Emergency` is entered, so the scenarios alone would
  not catch a coordinator that ignored B's `Alarm`. I corrected TEST.md and the
  scenario comments, and added a B-side T17 unit case:
  `Held(B, (A,))` + `Alarm(B)` -> `Emergency(B, (A,))`.
- **Corrected:** The S13 description called it a "mirror of S9," but S13 also
  dispatches A and queues it; S9 does not. I corrected the wording to "S9's exit
  failure for B, with A queued," so the scenario, its expected log and the test
  plan agree.
- **No source code changed:** the controller and coordinator already handled B
  correctly; this task was test and documentation only.

### What I rejected

- **Dropping S3/S9 as redundant.** The review raised whether S12/S13 made the
  A-side scenarios redundant with the unit tests. I kept all four: the unit
  tests cover `on_input`, while S3/S9/S12/S13 cover the real threads, the
  hardware fake, the FIFO queue and the log.

---

## Rejected or corrected, per member

Section 7 asks each of us for at least two, in our own words.

- **Remonda:**
  1. **One bound doing two jobs, on a time we had not derived.** A single P2 of
     `GRANT_LIMIT` = 11 s, taken from the airlock, covered `Request` all the way
     to being in the zone, so a late grant and a slow drive broke the same
     property. Now P2 at 9 s for `Request` to `Granted`, and P3 at 11 s for
     `Request` to `InZone`, both derived from our own times.
  2. **A P1 check whose window was wrong at both ends.** `both_in_zone` opened
     the window at `In(X, InZone)`, the sensor, and closed it at `Out(X, Stop)`.
     But P1 forbids both robots in the zone even partially, and a stopped robot
     halts where it is (section 2.4, D7). So the check missed two robots driving
     in at once, and missed a robot entering after a stop, which is what the
     second half of P4 forbids. The window now runs from `Out(X, Move(In))` to
     `In(X, Clear)`, that bound is written into P1 itself, and the oracle has a
     test of its own.

- **Tiago:**
  1. **Dropping `StopTimer` in transition `T4` (`SPEC.md`).** While updating `M1` for `P6`, the agent proposed removing the explicit `StopTimer` action from `T4` (`Done / Move(Out), StartTimer(MOVE_TIMEOUT)`), arguing `D5` already replaces any running timer. I rejected this because keeping `StopTimer` explicit matches `T7` and makes the cancellation of the dwell timer directly observable in the event log for `tracecheck`.
  2. **Leaving `T16` (`Leaving` timeout) without an end-to-end scenario (`TEST.md`).** The agent initially proposed covering `T16` (drive fails to confirm `Move(Out)`) only via unit tests, restricting the scenario table to `S3` (`Entering` timeout). I corrected this to add scenario `S9` (`stuck = a out`), ensuring 100% end-to-end transition coverage (`T1`–`T17`) across threaded runs as required by `TEST.md` Criterion 1.

- **Tiago Simões:**
  1. **An expected log that depended on behavior which the specification didn't mention.** Checking the agent's expected log for S10 against SPEC.md, it is seen that it depends on the assumption that A's pending `Done` will never come after A moves out due to its dwell time. But while the fake hardware cancels the `Done` when `Move(Out)` is called, TEST.md 3.2 and SPEC.md Table 5 mention only that `Stop` cancels it. This is true for S4 as well. A hardware constructed based on the specification alone would produce `In(A, Done)` in its log after A is released and fail the scenarios, so the specification is complete, the expected logs haven't been modified.

  2. **A contradiction between SPEC.md Table 5 and the code about the starting of `Cell`.** The table, prepared in collaboration with the agent, states `start(timing, hardware config, context)`, while the code accepts timing and hardware config in the constructor and `start()` doesn't take any parameters. It came to light during my implementation of `Cell` and I have fixed the table according to the code, as every test constructs the cell in the same way anyway. Same is mentioned by TEST.md test architecture diagram and CLAUDE.md architecture rule,and I corrected them too.

- **Leandro:**
  1. **An overstated coordinator rationale in the B-side P6 scenarios.** The agent's draft claimed the S12/S13 logs showed the coordinator latching `Emergency` and keeping B as holder. The log cannot show that: with or without `Emergency`, A remains queued and no `Granted(A)` follows, so the scenarios would not catch a coordinator that ignored B's `Alarm`. I corrected TEST.md and the scenario comments and required a B-side T17 unit case, so the coordinator's latch and holder behaviour are actually checked.
  2. **S13 described as a pure mirror of S9.** S13 also dispatches A and queues it, while S9 does not, so the "mirror of S9" wording was wrong. I corrected it to "S9's exit failure for B, with A queued," which is what the scenario and the expected log test.
  3. **Rejected dropping S3/S9 as redundant.** The unit tests do not replace the end-to-end scenarios: S3/S9/S12/S13 exercise the real threads, the fake hardware, the FIFO queue and the whole log. I kept all four.
