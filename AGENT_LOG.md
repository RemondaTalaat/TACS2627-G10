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

- [x] **P2 and P3 are never challenged.** The largest wait any scenario produces
      is 500 ms against a 9 s bound. Needs the worst-case scenario, a robot
      queued behind one that overruns `MAX_DWELL`, and a longer run in the test
      driver. Closed on 2 Dec: S10 queues B behind A's whole overrun, a wait of
      about 7.5 s.
- [x] **`SLACK` = `STOP_LIMIT` = 1000 ms**, so P4's bound accepts a stop twice
      as late as specified. Closed on 10 Dec: `SLACK` is 200 ms, sized from the
      worst lateness measured over the suite (28 ms), which leaves P4 checked
      at 1 200 ms instead of 2 000.
- [x] **P4 covers the curtain only while a robot holds the zone**, so its hazard
      is reachable while the zone is free: a person in the beam, an empty zone,
      then a dispatch. Either refine P4 and M2, or record it in section 2.4 as
      an exclusion with its hazard. Closed on 3 Dec: T18 latches `Emergency`
      when the zone is free, and S14 checks it.
- [x] **No scenario stops robot B**, so a coordinator that always sent `Stop(A)`
      would pass. Closed on 2 Dec: S11 stops B while A is queued.
- [x] **TEST.md does not describe the unit tests**, which hold 41 of the 48.
      Closed: section 3.1 now lists every unit-test file.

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

**Member:** Tiago Oliveira. **Tool / model:** Antigravity CLI (AGY).

- **Goal:** specify the week 3 movement-timeout fault (`P6`, `MOVE_TIMEOUT` = 2 s) and its end-to-end test scenarios (`S3`, `S9`) in `SPEC.md` and `TEST.md` before writing code.
- **Context:** `SPEC.md`, `TEST.md`, and `CLAUDE.md`.
- **Asked:** propose the specification and test plan changes for `P6` (unconfirmed `Move(In)` or `Move(Out)` within `MOVE_TIMEOUT`), including the new transitions in `M1` and `M2`, the `Alarm` message to latch `Emergency` in the coordinator, and the scenario definitions.
- **Accepted:** promoting `P6` to active requirements; adding `T15` (`Entering` timeout) and `T16` (`Leaving` timeout) to `M1` emitting `Stop` and `Alarm`; adding `Alarm` to Table 4 and `T17` to `M2` so the coordinator latches `Emergency` and keeps the holder; adding `StopTimer` to `T8` and `T9` so a broken curtain cancels any running move timer.

### What I rejected

- **Dropping `StopTimer` in transition `T4`** (recorded below).
- **Leaving `T16` (`Leaving` timeout) covered only by unit tests**, without an end-to-end scenario in `TEST.md` (recorded below).

---

## 2026-11-29, later: test-first implementation of P6 (`S3` and `S9`)

**Member:** Tiago Oliveira. **Tool / model:** Antigravity CLI (AGY).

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

## 2026-12-03: validating the tests against the requirements, and refining P4

**Member:** Remonda. **Tool / model:** Claude Opus 5.5 (repository attached, with
a second, code-blind session as the independent oracle).

### What we asked, and what we accepted

- **Goal:** check whether the tests verify the requirements rather than the code
  that happens to exist, fill the gaps, and close the P4 question left open in
  TEST_REVIEW.md, section 5.
- **Context:** SPEC.md and TEST.md, TEST_REVIEW.md, the assignment statement
  (sections 6 "Good enough when" and 7 "Independent oracles"), and the code.
- **Accepted, after review:**
  - **Three scenarios** and their expected logs, written from the state
    machines: **S12**, the only one that dispatches a job to a robot that is not
    `Idle` (D6: the job is logged, ignored and lost); **S13**, S3 mirrored for
    robot B, the only one that uses `stuck = b in`; **S14**, the curtain broken
    while the zone is free (below).
  - **Tests the suite did not have:** a file for the fake hardware, which had
    none although every expected log depends on its contract; an exhaustive
    sneak-path grid for M2 (every message against every reachable state), as M1
    already had, which is criterion 3's "events that should be ignored"; T10-T14
    and T17 mirrored with B as holder, so a hard-wired `Robot.A` would fail; two
    more cases for the P1 oracle, for a robot stopped by its own move timeout;
    and a check that the inboxes are bounded.
- **How we checked the new tests bite, rather than merely pass.** Five
  mutations, each reverted: a `Job` accepted in any state fails S12; a curtain
  break latching `Emergency` while free fails the old S14; an `Alarm` that hands
  the zone on fails S3 and S13 on P1; `stuck` mis-plumbed to robot A fails S13
  alone; a `Dispatch` that restarts the work timer fails S12 and the new
  hardware test.
- **The independent oracle (section 7).** The expected logs above were drafted
  by a session that had read the code, so a second session was given SPEC.md,
  TEST.md, the scenario files and `tracecheck`'s notation **and no source code**,
  and re-derived the three logs from scratch. Its logs match ours line for line
  and in the same order; it differed only in which optional time bounds to add,
  and we adopted those (P2, P3 and P5 bounds on S12, P2 on S13). It also raised
  the P4 gap below from the specification alone, independently of
  TEST_REVIEW.md.

### What I rejected or corrected

- **A test that locked in behaviour the specification arguably forbids.** The
  assistant's first S14 asserted that a curtain broken while the zone is free is
  ignored and the cell carries on working: faithful to M2's prose, but it is
  exactly the path to P4's own hazard, a robot driven in beside a person
  (TEST_REVIEW.md, section 5). We rejected the test, not the hazard: **P4 now
  holds whether or not a robot held the zone at the break**, M2 gained **T18**
  (`Free` + `CurtainBroken` -> `Emergency`, no holder and nothing to stop), and
  S14's expected log was rewritten from the new P4 **before** any code changed
  -- three tests red, then five lines in `coordinator.py`. S11 is unaffected:
  its break happens while B holds the zone (T14).
- **A wrong traceability label.** S13 was filed under P4 in its own header and
  in TEST.md, but P4 and `STOP_LIMIT` are about the curtain and S13 has none;
  what it challenges is P6, plus P2 for the robot left waiting. Relabelled
  (E1; P1, P2, P6), and its header no longer reads as if it adds T15 and T17,
  which S3 and S9 already take.
- **A review that stopped at our own documents.** The assistant validated
  against SPEC.md and TEST.md only, until asked for the statement itself.
  Checked since: problem 10's three starting properties are our P1, P2 and P4,
  and P3, P5 and P6 are the refinements the statement asks for, each with a
  named time.

### Specification completed (after the oracle's questions)

The code did not change for any of these; they write down what the tests
already assume, so a reader of the specification alone would build the same
thing.

- **SPEC.md, Table 5, and TEST.md, section 3.2:** entering the zone starts the
  job and schedules its single `Done`; a further `Dispatch` while that job runs
  is passed on as `Job` and neither starts nor restarts one. Previously
  undetermined, and the two readings differ in S12: the other one puts a second
  `In(A, Done)` after A is `Idle` again. Covered now by a hardware test.
- **SPEC.md, section 3.1:** a message is logged when it arrives or is sent,
  whatever the state machine does with it; one with no transition is logged as
  received with nothing after it. Two of S12's and S14's lines depend on this,
  and it was only implied by D6 and D8.
- **SPEC.md, section 2.2:** P2 and P3 hold only while the cell has not latched
  `Emergency`, for the request waiting at the time and for every later one. With
  T18 an emergency can precede a request (S14), so "unless an emergency comes
  first" needed to mean before the grant, not before the request.

### Still to verify

- [ ] **S3, S11 and S13 keep two events 500 ms apart in cell time**, which is
      the floor TEST.md, section 3.4, allows, and `SLACK` tolerates lateness,
      not a change of order. Ten repeats of each pass today; if one ever flakes,
      widen the gap rather than the slack.
- [x] **TEST.md, section 3.2, times the end of a run from the last dispatch**,
      so a scenario whose only input is a curtain break has no defined length.
      The driver already handles it; the prose does not. Closed: the prose now
      counts from the start of the run when there is no dispatch.

---

## 2026-12-03: B-side P6 scenarios and the B `T17` unit case

**Member:** Leandro. **Tool / model:** OpenCode / DeepSeek V4.1 Flash Free.

*Recorded from `test/p6-b-side`, which was not merged: the scenarios it added
as S12 and S13 reached `main` under the names S13 and S15, from the 12-03
session above, with a `GRANT_LIMIT` bound the branch's logs did not have, and
its `Held(B, (A,))` + `Alarm(B)` unit case is already in
`tests/test_coordinator.py`. The branch is closed; the entry is kept for the
finding below, which `main` still carried until this branch corrected it.*

- **Goal:** close the gap that P6's move-timeout path was only exercised with
  robot A, and make the B-side coordinator claim testable rather than merely
  asserted.
- **Context:** SPEC.md (M1 T15/T16, M2 T17, P6, P1), TEST.md S3/S9, and the
  review note that no scenario exercised B's move-timeout alarm.
- **Asked:** add `stuck = b in` and `stuck = b out` scenarios with expected
  logs written from the specification, update TEST.md, and then review whether
  the new scenarios are redundant with the existing unit tests.
- **Accepted:** the two scenarios, and kept S3 and S9 as well. The unit tests
  check the decision functions, but only the scenarios exercise the threaded
  path and the event log end to end. I checked the expected logs against S3/S9,
  ran the full suite, and ran both ten times with `REPEAT=10`.
- **Corrected:** the first draft said the logs show the coordinator latching
  `Emergency` and keeping B. That is not observable: the queue looks the same
  whether or not `Emergency` is entered, so the scenarios alone would not catch
  a coordinator that ignored B's `Alarm`. I corrected TEST.md and the scenario
  comments, and added a B-side T17 unit case:
  `Held(B, (A,))` + `Alarm(B)` -> `Emergency(B, (A,))`.
- **Corrected:** the S13 description called it a "mirror of S9", but it also
  dispatches A and queues it; S9 does not. Reworded to "S9's exit failure for
  B, with A queued", so the scenario, its expected log and the test plan agree.

### What I rejected

- **Dropping S3/S9 as redundant.** The review raised whether the B-side
  scenarios made the A-side ones redundant with the unit tests. I kept all
  four: the unit tests cover `on_input`, while the scenarios cover the real
  threads, the hardware fake, the FIFO queue and the log.

---

## 2026-12-05: verification hardening (parser tests and the unit-test list)

**Member:** Leandro. **Tool / model:** OpenCode / DeepSeek V4.1 Flash Free.

- **Goal:** close the unit-test gaps the scenario suite cannot cover: direct
  tests of the fake hardware, an exhaustive sneak-path grid for M2, and tests
  for the scenario-file parser; then document the unit suite in TEST.md.
- **Context:** SPEC.md (Table 5, Figure 5, D6, D7), TEST.md sections 3.1-3.3,
  and the existing exhaustive M1 test, which M2 did not have.
- **Asked:** add `tests/test_robot_hardware.py`, an exhaustive M2 grid in
  `tests/test_coordinator.py`, and parser tests; test-only, with no change to
  `src/`, `scenarios/` or any expected log.
- **Accepted:** the parser tests and the TEST.md unit-test list. The hardware
  tests and the exhaustive M2 grid match SPEC.md, including T18 (a curtain
  break while the zone is free) and the guards of T10-T14 and T17, so the
  parser work added to them rather than duplicating them.
- **Checked:** the full suite, `ruff` and `mypy` pass.
- **No source code changed:** this task is test and documentation only.

---

## 2026-12-05, later: reviewing the parser work against TEST.md

**Member:** Leandro. **Tool / model:** OpenCode / DeepSeek V4.1 Flash Free.

- **Goal:** review the accepted parser work before opening a PR: check every
  assertion against TEST.md section 3.3, and check each file named in the new
  unit-test list against what it actually tests.
- **Context:** `tests/test_scenario_parser.py`, the new TEST.md subsection, and
  the parser in `tests/scenario_runner.py`; the rule that assertions come from
  the specification, not from the implementation.
- **Asked:** compare the parser tests and the unit-test list with TEST.md and
  the test files, and correct anything the specification does not support.
- **Corrected:** two mistakes, below; both fixed in the separate commit
  `correct parser test and unit-test doc claims`.
- **Checked:** `pytest` (99 passed), `ruff` and `mypy` after the corrections.
- **No source code changed:** this task is test and documentation only.

### What I rejected or corrected

1. **A parser test that pinned an ordering the specification does not
   require.** The agent asserted that `parse_scenario` returns dispatches
   sorted by time, but TEST.md section 3.3 gives the lines no order, and
   `run()` sorts the script again. Removing the parser's redundant `sort`
   would fail the test without changing any documented behaviour, so I changed
   it to check the parsed entries independently of line order.
2. **A unit-test list that claimed more than the tests check.** The TEST.md
   bullet said `test_infra.py` covers the `RunContext` clock/log/speed rules
   under D8. It does not test the clock's scaling, and the speed rule is D9;
   D8 is the log order. I rewrote the bullet to name exactly what the file
   verifies: rendering, log order (D8), the speed rule (D9) and the bounded
   inboxes (D1).

---

## 2026-12-08: the S15 scenario, and checking the docs against the code

**Member:** Leandro. **Tool / model:** OpenCode / DeepSeek V4.1 Flash Free.

- **Goal:** add the S15 B move-out timeout scenario, and have the assistant
  check the documents and test comments for inconsistencies with the code and
  the suite.
- **Context:** `src/cell/`, `tests/`, `scenarios/`, and the documents that
  describe them (`README.md`, `TEST.md`, `SPEC.md`, `AGENT_LOG.md`).
- **Asked:** run the new S15 scenario through the suite, keep the test counts
  and coverage prose in step with it, and report every stale claim: the README
  layout, TEST.md's unit-test list and run-end rule, SPEC.md's Table 5, the
  coordinator test docstring and S4's header.
- **Accepted:** S15 and the inconsistency report. The documentation and
  expected logs were corrected by hand, from that report; the assistant did not
  edit them.
- **Checked:** `pytest` (100 passed), `ruff check .` and `mypy src tests`.
- **No source code changed:** test and scenario files, and the documents, only.

---

## 2026-12-08: robot B's Alarm, and one command for every check

**Member:** Tiago Simões. **Tool / model:** Claude Opus 5.5.

- **Goal:** close two gaps raised in a review: the `Alarm` raised by robot B
  was never checked, and the README named no single command that runs every
  check.
- **Context:** `main` after PR #6 (99 tests passing), SPEC.md (M1, T15, T16,
  T17), TEST.md, CLAUDE.md, the CI workflow.
- **Asked:** add T15/T16 tests with robot B asserting `Alarm(B)`; add one
  command for every check, used by CI too.
- **Serves:** T15, T16, P6; Assignment, section 6 (one command).

### What I accepted, and how I checked it

- **The gap was real.** With the controller broken on purpose to always raise
  `Alarm(A)`, all 99 existing tests still passed: the log drops the robot
  inside `Alarm(...)`, and the coordinator ignores an `Alarm` from a robot that
  is not the holder, so S13 cannot see it.
- **T15/T16 for each robot** in `tests/test_robot_controller.py`: the decision
  function for A and B, and robot B's run loop, checking that the `Alarm`
  reaching the coordinator names B. Against the same broken controller, the 3
  B-side tests fail. The controller was then restored.
- **`scripts/check.py`**, the one command: runs `pytest`, `ruff check .` and
  `mypy src tests`, each even when another fails, and exits non-zero if any
  failed. Checked both ways: everything passing, and a failing check in the
  middle (the next one still ran, exit 1). CI now runs the same command;
  README.md and TEST.md name it.
- **The checks.** `python scripts/check.py`: 104 passed, `ruff` and `mypy`
  clean.

---

## 2026-12-10: closing the review's open findings, and S16

**Member:** Remonda. **Tool / model:** Claude Opus 5.5 (repository attached).

- **Goal:** Merge the three remaining branches and address the outstanding findings in `TEST_REVIEW.md`, ensuring consistency between the code, documentation and assignment requirements.
- **Context:** The repository, SPEC.md, TEST.md, CLAUDE.md, TEST_REVIEW.md and the assignment statement.
- **Asked:** I guided the AI through a comprehensive project review and the implementation of the necessary corrections. My focus was on understanding the proposed solutions, identifying potential gaps, questioning assumptions and ensuring that changes were technically justified. All decisions and changes required my review before integration.

### What I decided

- **The order of the work.** Review and merge the outstanding branches first, then address code and documentation findings, and finally the retrospective.
- **`SLACK` = 200 ms.** I questioned the proposed timing tolerance and requested empirical evidence. The maximum observed deviation was 28 ms, with curtain stops within 2 ms of the break. Based on these results, I selected 200 ms, strengthening P4 verification from 2,000 ms to 1,200 ms.
- **Thread-death reporting.** I discussed three alternatives with the AI and selected explicit failure reporting and run termination, understanding the implications of extending `RunContext` with `fail` and `failures`.
- **P4 assumptions.** I approved clarifying SPEC.md 2.4 to distinguish architectural assumptions and timing requirements from guarantees enforced by the implementation.
- **Introducing S16.** I recognised the need for an additional scenario and required an independent, code-blind derivation of its expected log.
- **Version control.** I required changes to remain staged until reviewed and decided to preserve merged branches for assessment traceability.
- **The CI trade-off.** I selected the single-command approach after reviewing its compliance with the assignment and understanding the loss of individual check visibility.

### What I required as evidence before accepting

- **The slack fix.** I asked the AI to demonstrate whether the previous tolerance could conceal timing violations. Delaying the emergency stop by 1,900 cell ms allowed S2 and S11 to pass incorrectly. With `SLACK = 200 ms`, both correctly failed.
- **Test completeness.** I questioned whether any system behaviour remained untested. The coverage analysis reported 99% statement coverage and 98% branch coverage, with four uncovered paths identified as unreachable by design.
- **S16's effectiveness.** I required evidence that S16 addressed a genuine testing gap. Removing `T17` from `on_input` caused S16 to fail while S3, S9, S13 and S15 continued to pass.
- **P2 and P3 limitations.** I questioned how closely the scenarios could approach their timing bounds. With AI-assisted analysis, I understood why 7,500 ms is the maximum achievable wait against a `GRANT_LIMIT` of 9,000 ms, making S10 optimal under the existing testing constraints.

### What I accepted, and how I checked it

- **Full inbox and hung-thread reporting.** I guided the AI towards explicit reporting of `queue.Full` exceptions and threads surviving `Cell.stop()`. I reviewed the reasoning behind the implementation and ensured that recording failures separately from the message log respected D8.
- **Documentation consistency.** I reviewed the inconsistencies identified with AI assistance, including the `SLACK` justification, missing `T18`, inaccurate scenario descriptions, unsupported claims in CLAUDE.md and timing requirements in SPEC.md. I checked the proposed corrections against the corresponding project files.

The AI carried out the implementation, while my role was to understand the changes, assess their relevance and implications, and identify any remaining gaps before accepting them.

### What I rejected or corrected

- **Insufficiently justified solutions.** I challenged recommendations that lacked supporting evidence and requested further analysis or experiments before accepting them.
- **Unbalanced attribution of contributions.** I corrected the initial agent log to distinguish between AI-assisted implementation and my contribution through technical guidance, understanding, decision-making and validation.
- **Unauthorised commits.** When the AI committed changes prematurely, I requested that they be returned to the staging area for review before integration.

### Still open

- [x] **`RETROSPECTIVE.md`:** Complete the role-rotation table and three individual reflections. These remain the team's responsibility. Closed on 10 Dec: the rotation table and all four personal reflections are in.

- [x] **S16's expected log:** I requested a separate code-blind validation session. Both expected logs matched line for line, supporting the independence of the oracle, although the process cannot conclusively prove that no implementation knowledge influenced the result.
- [x] **P4's wording when the holder is already `Stopped`:** The independent review revealed an ambiguity between P4 and M2. Closed on 10 Dec: P4 now states that a holder already in `Stopped` is not commanded again, because its drive was halted when it was stopped, citing D7 and S16.
- [x] **Move-timeout oracles:** The review exposed a timing-verification gap in `tracecheck`. Adding `within 2000 of t1` to `Out(A, Stop)` in five expected logs was proposed to strengthen P6 verification. Closed on 10 Dec: the bound is on the `Stop` and the `Alarm` of all five (S3, S9, S13, S15, S16).
- [x] **P2 and P3 limitations:** The analysis established why S10 achieves the maximum possible wait under the current scenario construction rules. The residual risk of accepting an implementation approximately 1.4 seconds slower than specified is documented in TEST.md, Section 1.

---
## 2026-12-10, later: the reset (E2), and the last review findings

**Member:** Remonda. **Tool / model:** Claude Opus 5.5 (repository attached).

- **Goal:** close the findings still open above, then add what I judged was
  actually missing: a reset after an emergency.
- **Context:** SPEC.md, TEST.md, CLAUDE.md and those open items.
- **Asked:** the documentation drift and the wording findings first, then
  specify and build the reset. The assistant proposed and wrote; I decided.

### What I decided

- **To add the reset at all.** An emergency ending the run for good was the
  biggest gap left, and section 2.4 excluded it rather than answering it.
- **That it drives the stopped robot out**, not merely clears the two latches.
  Of the three ways offered, clearing the latches would have left P1 resting on
  the operator having emptied the zone by hand; keeping the token with the
  holder until its own `Clear` releases it (T19, T23, then T6 and T12 or T13)
  makes P1 hold by construction, and needed no change to the P1 oracle.
- **That a `Request` during an emergency is queued, not lost** (T22): a lost
  `Job` leaves a robot `Idle`, a lost `Request` leaves it `Waiting` for ever.
  That decision is what turned up T21, the reset with nobody to clear but
  somebody waiting.
- **P7, `RESET_LIMIT` = 2 s**, derived from the holder's exit, rather than a
  flow with no bound; and **P4 reworded** for a holder already `Stopped`, which
  the code-blind session had questioned.

### What I checked

- Test first: the scenarios and their expected logs before any code, failing on
  the missing lines and not on something else.
- Three mutations, each reverted. T19 handing the zone on without clearing the
  holder fails S17 **on P1**, which is the reset's whole safety claim; T22
  removed fails S18; a drive that keeps its latch fails S17 on a `Timeout`
  where `Clear` belongs.
- `tracecheck` ignores the gap between two adjacent lines, so I had
  `Out(X, Stop)` and `Out(X, Alarm)` bounded in S3, S9, S13, S15 and S16: a
  stop logged 1 s late now fails all five, and passed before.
- 128 tests, `ruff` and `mypy` clean, every reachable branch exercised.

### Still open

- [x] **S17 to S19's expected logs** have had the code-blind re-derivation,
      as S16's did. S17's matches ours line for line, and that session, given
      only the specification, reached the same answer to the question the whole
      reset turns on -- that the other robot may be granted the zone only after
      `In(A, Clear)` -- citing E2, M2's shape, section 3.3 and P1. S18 and S19
      match too, bar a label: ours anchors P2 on `In(A, Job)` and theirs on
      `Out(A, Request)`, which is how S10 already does it. It raised two things
      for us to decide: whether `RESET_LIMIT` should budget for the message
      hops, as none of our derived bounds does, and that Table 5 does not say
      whether a reset forgets the job a `Stop` interrupted (the code does).
- [x] **`RETROSPECTIVE.md`**: the rotation table and three of the reflections.
      Closed on 10 Dec: both are in.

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

- **Tiago Oliveira:**
  1. **Dropping `StopTimer` in transition `T4` (`SPEC.md`).** While updating `M1` for `P6`, the agent proposed removing the explicit `StopTimer` action from `T4` (`Done / Move(Out), StartTimer(MOVE_TIMEOUT)`), arguing `D5` already replaces any running timer. I rejected this because keeping `StopTimer` explicit matches `T7` and makes the cancellation of the dwell timer directly observable in the event log for `tracecheck`.
  2. **Leaving `T16` (`Leaving` timeout) without an end-to-end scenario (`TEST.md`).** The agent initially proposed covering `T16` (drive fails to confirm `Move(Out)`) only via unit tests, restricting the scenario table to `S3` (`Entering` timeout). I corrected this to add scenario `S9` (`stuck = a out`), ensuring 100% end-to-end transition coverage (`T1`–`T17`) across threaded runs as required by `TEST.md` Criterion 1.

- **Tiago Simões:**
  1. **An expected log that depended on behavior which the specification didn't mention.** Checking the agent's expected log for S10 against SPEC.md, it is seen that it depends on the assumption that A's pending `Done` will never come after A moves out due to its dwell time. But while the fake hardware cancels the `Done` when `Move(Out)` is called, TEST.md 3.2 and SPEC.md Table 5 mention only that `Stop` cancels it. This is true for S4 as well. A hardware constructed based on the specification alone would produce `In(A, Done)` in its log after A is released and fail the scenarios, so the specification is complete, the expected logs haven't been modified.

  2. **A contradiction between SPEC.md Table 5 and the code about the starting of `Cell`.** The table, prepared in collaboration with the agent, states `start(timing, hardware config, context)`, while the code accepts timing and hardware config in the constructor and `start()` doesn't take any parameters. It came to light during my implementation of `Cell` and I have fixed the table according to the code, as every test constructs the cell in the same way anyway. Same is mentioned by TEST.md test architecture diagram and CLAUDE.md architecture rule,and I corrected them too.

- **Leandro:**
  1. **A parser test that pinned an unspecified ordering.** The agent asserted
     that `parse_scenario` sorts dispatches by time, but TEST.md section 3.3
     gives the dispatch lines no order, and `run()` sorts the script again.
     The assertion would fail if the redundant `sort` were removed although no
     documented behaviour changed, so I changed it to check the parsed entries
     independently of line order.
  2. **A unit-test list that overstated what the tests check.** The TEST.md
     bullet said `test_infra.py` covers the `RunContext` clock/log/speed rules
     under D8. It does not test the clock's scaling, and the speed rule is D9;
     D8 is the log order. I rewrote the bullet to name exactly what the file
     verifies: rendering, log order (D8), the speed rule (D9) and the bounded
     inboxes (D1).
  3. **An overstated coordinator rationale in the B-side P6 scenarios.** The
     agent's draft claimed their logs showed the coordinator latching
     `Emergency` and keeping B as holder. The log cannot show that: with or
     without `Emergency`, A stays queued and no `Granted(A)` follows, so the
     scenarios would not catch a coordinator that ignored B's `Alarm`. I
     corrected TEST.md and the scenario comments and required a B-side `T17`
     unit case, so the coordinator's latch and holder behaviour are actually
     checked.
