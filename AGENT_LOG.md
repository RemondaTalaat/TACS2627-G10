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

## 2026-11-26: the `Cell` assembler

**Member:** Tiago Simões. **Tool / model:** Claude Opus 5.5.

- **Goal:** implement `Cell` (SPEC.md, Table 5), one of the three missing
  pieces, with the fake hardware and the test driver, before S1 can run. The
  fake hardware is being done by another member.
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
  passed between components. `dispatch` puts a `Job` in the robot's hardware
  inbox, not its controller's (D3). `curtain_broken` goes to the coordinator
  (D11).
- **`stop` never hangs.** Every `join` has a timeout (`JOIN_TIMEOUT_S` = 2 s
  real time), and a thread still alive after it raises an error instead of
  being ignored.
- **A test for the hardware path, marked `xfail(strict=True)`.** Dispatch to
  `Job`, `Request` and `Granted` needs `RobotHardware.run`. With `strict`, the
  test reports as soon as the hardware works, and the marker must then be
  removed.
- **The checks.** Before: 41 passed, 7 failed (the scenarios). After: 43
  passed, 1 xfailed, 7 failed (the scenarios still need the hardware and the
  test driver). `ruff` and `mypy src tests` are clean. Four warnings remain, from
  the hardware threads raising `NotImplementedError`.

### Found along the way

- **The README's install command does not work.** `pip install -e ".[dev]"`
  needs `extras`, but `pyproject.toml` declares a `dependency-groups` table. To
  fix in the README.
- **`Cell.start` differs from Table 5.** The table says
  `start(timing, hardware config, context)`, but the skeleton, kept here, takes
  them in the constructor, with `start()` taking nothing. Either the table or the
  code should change.

### What I rejected or corrected

- [ ] *(to fill in after review)*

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

- **Tiago Simões:**
  1. *(to fill in)*
  2. *(to fill in)*
