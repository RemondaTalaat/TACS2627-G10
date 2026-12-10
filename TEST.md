# Two-robot work-zone controller: test plan

How the specification in [SPEC.md](SPEC.md) is verified: what is tested, and
when it is enough (sections 1 and 2, independent of the language), and how the
tests are built, in Python (section 3). Ids (J1, A1, E1, P1, D1, T1, S1, …)
refer to SPEC.md and to the scenarios below. Each test is a scenario, run on
the real threads: a text file saying what the operator does and what goes
wrong, and an expected log, the messages the system must log, written from the
specification.


## 1. Criteria

The tests are adequate when:

1. **Coverage.** The scenarios exercise every journey (J1 to J4), the
   alternative and exception flows (A1, E1, E2), and every state-machine
   transition (T1 to T9, T15, T16, T23 of the robot, T10 to T14, T17 to T22 of
   the coordinator), as section 2 shows.
2. **Requirements verification.** Every property (P1 to P7) is challenged by at
   least one scenario. The actual logs match the expected logs, timing bounds
   included, and the expected logs are written from the specification, never
   from the program's output: when they differ, the specification decides
   whether the code or the specification is wrong. P1 is also checked over each
   whole log, since a gap (`...`) in an expected log may hide a violation.
3. **Design conformance.** The decision functions (`on_input`) are reviewed
   against their state machines (SPEC.md, section 3.3): every transition, with
   its guard, outputs and next state; nothing more; and every other event
   ignored (the sneak paths). The expected logs also check the protocol between
   the components. The review is repeated after every change to a state machine
   or its code.
4. **Concurrency.** S5 runs 10 times, to exercise competing requests: every run
   must match one of the outcomes allowed, and the test reports how many runs
   matched each. An expected log with alternatives always runs at least ten
   times, whatever `REPEAT` is set to, so the one concurrency test cannot be
   reduced to a single run by accident.

**Limitations.** Passing these tests is evidence that the tested scenarios are
right, not proof for every interleaving of the threads. Only the broken curtain
and a drive that fails to confirm a move (in or out) are simulated as faults;
lost or duplicated messages and other sensor faults are not simulated. A
message out of protocol in a part of the log that an expected log skips (`...`)
may go unseen, unless it also breaks P1. And one transition is taken by a
scenario without being observable in its log: after a move-timeout `Alarm` the
robot is `Stopped` and never releases the zone, so a coordinator that ignored
the `Alarm` -- that had no `T17` at all -- would produce exactly the log S3, S9,
S13 and S15 expect (checked by deleting `T17`: all four still pass). **S16** is the scenario
that makes it observable, by breaking the curtain *after* the alarm: latched in
`Emergency` the coordinator logs the break and sends nothing, where one still
`Held` would answer it with `LockOut(Stop(A))`. Checked the same way -- with
`T17` deleted, S16 is the one scenario that fails, on exactly that extra line.
`T17` is also checked for either robot as holder by the unit tests
(`tests/test_coordinator.py`).

**P2 and P3 are challenged, but their bounds are not reachable here.** The
widest wait any scenario in this format can produce is the holder's entry plus
`MAX_DWELL` plus its exit, less however long after the holder's grant the other
robot requests -- and two of those three are capped by this plan's own rules
(section 3.4): a travel time has to stay at least 500 ms inside `MOVE_TIMEOUT`,
or a spurious `T15` alarm becomes possible and the scenario fails for the wrong
reason, and the second dispatch has to stay 500 ms clear of the first robot's
grant, or which of them the coordinator sees first is no longer certain. That
puts the ceiling at 2 x 1500 + 5000 - 500 = 7 500 ms against `GRANT_LIMIT`'s
9 000, and 9 000 ms against `ZONE_LIMIT`'s 11 000, which is exactly what S10
does. So S10 is not just the closest scenario we wrote; it is the closest this
format allows, at 83 % and 82 % of the two bounds. Reaching the bounds
themselves would take a drive that confirms a move within a few tens of
milliseconds of `MOVE_TIMEOUT` -- a test that deliberately races a timer, and so
is flaky by design -- which is why we do not write one. A controller slower than
the specification by up to about 1.4 s would therefore still pass; that is the
residual risk, and it is bounded and known rather than unexamined.


## 2. Test scenarios

Each scenario has a scenario file and an expected log in `scenarios/`, in the
format of section 3.3; times are as on a real cell. Only S1 has a sequence
diagram (SPEC.md, section 3.2); the others are described here in enough detail
to write their expected logs. Each name gives the journeys and flows it runs,
then the properties it challenges.

| # | Scenario | What happens | Inputs | Expected log | New transitions |
|---|---|---|---|---|---|
| S1 | Main scenario (J1, J4; P1, P2, P3) | Robot A does a job; robot B is dispatched while A is still in the zone, so B's request is queued and granted once A has left. | A at 0, B at 2000; travel 1 s, work 0.5 s | all of it, as in the sequence diagram of SPEC.md, section 3.2 | T1–T4, T6, T10–T13 |
| S2 | Curtain broken while A is in the zone (E1; P1, P4) | A enters the zone; while it is working, the light curtain is broken. The coordinator stops A within `STOP_LIMIT` and latches `Emergency`; robot B, queued, is never granted the zone. | A at 0, B at 0.5 s; work 5 s; curtain at 1.5 s | all of it: A in the zone, B queued, curtain broken, A stopped; nothing after | T7, T14 |
| S3 | A drive fails to confirm `Move(In)` (E1; P1, P6) | A is granted the zone and starts moving in, but its *in zone* sensor never reports. On `MOVE_TIMEOUT`, A's controller stops the drive, raises `Alarm` to the coordinator, and latches `Stopped`; the coordinator latches `Emergency` and keeps A as holder, so B (dispatched after A) is never granted the zone. | A at 0, B at 0.5 s; `stuck = a in` | all of it: A moving in, `StartTimer(2000)`, B queued, `Timeout` after and within `MOVE_TIMEOUT`, `Stop`, `Alarm`; nothing after | T15, T17 |
| S4 | Work runs past `MAX_DWELL` (A1; P5) | A's job takes longer than `MAX_DWELL`, so A leaves on its dwell timer before the work is done, with no emergency; the job is left unfinished. | A at 0; work 7 s | the end: A in the zone, its dwell timer fires `MAX_DWELL` later, and a normal leave | T5 |
| S5 | Two robots dispatched at once (J1, J2, J4; P1, P2, P3) | A and B are dispatched at the same instant, so their requests race to the coordinator. One wins, does its job and releases; then the other. If A wins: A's cycle, then B's. If B wins, the mirror image. | A at 0, B at 0; travel 1 s, work 0.5 s; run 10 times | one of two alternatives, mirror images; how often each happened is reported | none |
| S6 | A robot does two jobs in a row (J3; P2, P3) | A is dispatched, does its job and returns to `Idle`; then it is dispatched again and takes the zone a second time. B is never used. | A at 0, A at 4 s; travel 1 s, work 0.5 s | all of it: two cycles of A, each from `Job` to `Release` | none |
| S7 | Curtain broken while A is entering (E1; P4) | A is granted the zone and starts moving in; the curtain is broken mid-entry, before the *in zone* sensor. The coordinator stops A within `STOP_LIMIT`; A never reaches the zone. | A at 0; travel 1 s; curtain at 0.5 s | all of it: A moving in, curtain broken, A stopped (and timer cancelled); nothing after | T8, T14 |
| S8 | Curtain broken while A is leaving (E1; P4) | A does its job and starts moving out; the curtain is broken mid-exit, before the *clear* sensor. The coordinator stops A within `STOP_LIMIT`. | A at 0; travel 1 s, work 0.5 s; curtain at 2 s | all of it: A moving out, curtain broken, A stopped (and timer cancelled); nothing after | T9, T14 |
| S9 | A drive fails to confirm `Move(Out)` (E1; P1, P6) | A enters and finishes its job, then starts moving out, but its *clear* sensor never reports. On `MOVE_TIMEOUT`, A's controller stops the drive, raises `Alarm` to the coordinator, and latches `Stopped`; the coordinator latches `Emergency` and keeps A as holder. | A at 0; travel 1 s, work 0.5 s; `stuck = a out` | all of it: A's `Done`, `StopTimer`, `Move(Out)`, `StartTimer(2000)`, `Timeout` after and within `MOVE_TIMEOUT`, `Stop`, `Alarm`; nothing after | T16, T17 |
| S10 | The longest wait (J4, A1; P2, P3, P5) | A takes the zone and its job runs past `MAX_DWELL`, with slow moves, so A uses its whole entry, stay and exit. B, dispatched just after A is granted, waits for all of it, and must still be granted within `GRANT_LIMIT` and be in the zone within `ZONE_LIMIT`: a wait of about 7.5 s of the 9 s allowed. | A at 0, B at 0.5 s; travel 1.5 s, work 7 s | all of it, up to B in the zone: A's dwell timer, B granted within `GRANT_LIMIT` and in the zone within `ZONE_LIMIT` of its `Request` | none |
| S11 | The curtain stops robot B (E1; P1, P4) | The mirror image of S2: B takes the zone, A is queued, and the curtain is broken while B works. The coordinator must stop B, the holder, not A; A is never granted the zone. | B at 0, A at 0.5 s; work 5 s; curtain at 1.5 s | all of it: B in the zone, A queued, curtain broken, B stopped within `STOP_LIMIT`; nothing after | none |
| S12 | A job dispatched while the robot is busy (J1; D6) | Robot A is dispatched a second job while it is still working in the zone. The second `Job` has no transition, so it is logged and ignored; A finishes its first job and the second is lost, never served. | A at 0, A at 2.5 s; travel 1 s, work 3 s | all of it: A's cycle with a second `In(A, Job)` inside it and no `Out(A, Request)` after it; nothing after A's `Release` | none |
| S13 | A drive fails to confirm `Move(In)`, for robot B (E1; P1, P2, P6) | The mirror image of S3: B is granted the zone and its *in zone* sensor never reports, with A queued behind it. B's controller stops the drive and raises `Alarm`; the coordinator latches `Emergency` and keeps B as holder, so A is never granted the zone. | B at 0, A at 0.5 s; `stuck = b in` | all of it: B moving in, A queued, `Timeout` after and within `MOVE_TIMEOUT`, `Stop`, `Alarm`; nothing after | none |
| S14 | The curtain is broken while the zone is free (E1; P1, P4) | The curtain is broken when no robot holds the zone, so there is nobody to stop; the beam is broken all the same, so the coordinator latches `Emergency` (T18). Robot A, dispatched 1.5 s later, requests the zone and is never granted it: nobody is driven in beside the person who broke the beam. | curtain at 0.5 s, A at 2 s; travel 1 s, work 0.5 s | all of it: the break logged with no stop, then A's `Job` and `Request`; nothing after | T18 |
| S15 | A drive fails to confirm `Move(Out)`, for robot B (E1; P1, P2, P6) | B enters and finishes its job, then starts moving out, but its *clear* sensor never reports, with A queued behind it. On `MOVE_TIMEOUT`, B's controller stops the drive, raises `Alarm` to the coordinator, and latches `Stopped`; the coordinator latches `Emergency` and keeps B as holder, so A is never granted the zone. S9's exit failure for robot B, with A queued. | B at 0, A at 0.5 s; travel 1 s, work 0.5 s; `stuck = b out` | all of it: B's `Done`, `StopTimer`, `Move(Out)`, `StartTimer(2000)`, `Timeout` after and within `MOVE_TIMEOUT`, `Stop`, `Alarm`; A never granted; nothing after | none |
| S16 | The curtain is broken after a move-timeout alarm (E1; P1, P4, P6; D7) | A's *in zone* sensor never reports, so its controller stops the drive and raises `Alarm`, and the coordinator latches `Emergency` keeping A as holder. The curtain is then broken 1 s later: latched in `Emergency` the coordinator ignores it, so the break is logged and nothing follows. This is what makes the coordinator's side of the move-timeout fault observable, which S3, S9, S13 and S15 cannot do (section 1). P4 still holds: A's drive was commanded to stop a second before the beam broke, and M2 keeps the holder in `Emergency` so a stopped robot is never asked to move again. | A at 0; `stuck = a in`; curtain at 3 s | all of it: A moving in, `Timeout` after and within `MOVE_TIMEOUT`, `Stop`, `Alarm`, then `LockIn(CurtainBroken)` with no `LockOut(Stop(A))`; nothing after | none (it checks T17, and `CurtainBroken` ignored in `Emergency`) |
| S17 | The cell is reset after a curtain stop, with a robot queued (E2; P1, P4, P7) | S2 carried on past the stop: A is stopped in the zone with B queued behind it, and the operator resets the cell at 3 s. The coordinator leaves `Emergency` keeping A as holder and tells it to leave (T19); A drives out (T23) and only its own `Clear` releases the zone (T6), so B is granted it at that moment and not before (T13). B then does its job, so the cell is back in service. | A at 0, B at 0.5 s; work 3 s; curtain at 1.5 s; reset at 3 s | all of it: A stopped in the zone, then the reset, `LockOut(Resume(A))`, A's exit, and `LockOut(Granted(B))` only after `In(A, Clear)` and within `RESET_LIMIT` of the reset; then B's whole cycle | T19, T23 |
| S18 | A request made while the cell is blocked is served after the reset (E2; P1, P7) | The curtain breaks with the zone free, so `Emergency` is latched with no holder (T18). A is dispatched 1.5 s later and requests the zone: the coordinator queues that request instead of ignoring it (T22), which is what keeps A from waiting in `Waiting` for ever. On reset there is nobody to clear, so the zone goes straight to the robot that was waiting (T21), within `RESET_LIMIT`. | curtain at 0.5 s, A at 2 s, reset at 4 s | all of it: the break with no stop, A's `Request` answered by nothing, then the reset and `LockOut(Granted(A))` within `RESET_LIMIT`; then A's whole cycle | T21, T22 |
| S19 | The cell is reset with nothing to clear and nobody waiting (E2; P1, P2, P7) | The simplest of the three reset paths (T20): the curtain breaks while the zone is free, and the reset finds no holder and an empty queue, so the token is simply free again and nothing is sent. No single line can show that, so the scenario proves it by dispatching A afterwards and showing an ordinary complete cycle -- which before the reset would have been queued and never granted, as S14 shows. | curtain at 0.5 s, reset at 2 s, A at 3.5 s | all of it: the break, the reset answered by nothing, then A's whole cycle with its `GRANT_LIMIT` and `ZONE_LIMIT` bounds | T20 |

To test more, add a scenario file and its expected log: one test runs every
file in the folder.

Each transition has an id in SPEC.md, section 3.3: T1 to T9, T15, T16 and T23
for the robot, T10 to T14 and T17 to T22 for the coordinator. The last column gives
the transitions each scenario adds to those before it: together, S1, S2, S3,
S4, S7, S8, S9, S14, S17, S18 and S19 take all of the transitions (T1–T23), and
every state is reached (`Stopped` and `Emergency` by S2, S3, S7, S8, S9 and
S14, and left again by S17, S18 and S19). S5 and S6 add no
transition; they add journeys and concurrency. S10 and S11 add no transition
either; they challenge properties the others leave slack: S10 brings P2 and P3
close to their bounds (in the other scenarios a request waits at most about
0.5 s), and S11 checks that the stop goes to the robot that holds the zone,
since in every other fault scenario that robot is A. S12 to S16 add no
transition either, and challenge what the others leave untested: S12 is the
only scenario that dispatches a job to a robot that is not `Idle`, so it is
the only one that checks the version 1 simplification that such a job is
ignored and lost (D6); S13 mirrors S3 for robot B, as S11 mirrors S2, so a
move-in timeout fault is not only ever seen on A, and it is the only scenario
that uses `stuck = b in`; S14 breaks the curtain while the token is free,
the one case where P4's second half has to hold with no robot to stop, which is
the only scenario that takes T18; and S15 repeats S9's exit failure for robot
B, with A queued, so B's move-out timeout and its alarm are exercised end to
end. And none of those four move-timeout scenarios can *check* the
coordinator's side of the fault -- they take `T17` without being able to show
it (section 1, Limitations) -- so S16 breaks the curtain after the alarm, where
the latch does become visible: the break is logged and no stop answers it. S16
is also the only scenario in which the coordinator receives a message while
already in `Emergency` and stays there. S17 to S19 add the reset (E2) and the
five transitions it needs: S17 takes T19 and T23, the path that matters most,
since it is the one where a robot is stopped *inside* the zone and the reset
must get it out before anyone else may enter -- its log pins that down by
requiring `LockOut(Granted(B))` to come after `In(A, Clear)`; S18 takes T22 and
T21, the request queued while the cell was blocked and then served; and S19
takes T20, the reset with nothing to clear, which sends nothing at all, so what
its log shows is that the cell is in service again afterwards -- a dispatch
granted at once -- where before the reset the same dispatch would have been
queued and never granted (S14). It does not distinguish T20 from T21, whose
log would read the same; with an empty queue the two do the same thing. The coverage
is designed, not measured: each expected log names the messages of the
transitions its scenario adds, so a scenario that missed one would fail.


## 3. Test implementation

### 3.1 Test architecture

The tests drive the system from outside, as the operator would, and judge it
only by its log. One test runs every scenario file through the test driver,
checks P1 over the log, and has the provided tool,
[`tracecheck`](tracecheck/README.md), compare it with the expected log.

```mermaid
sequenceDiagram
    participant T as test_scenarios
    participant F as scenarios/
    participant R as ScenarioRunner
    participant C as Cell
    participant X as RunContext
    participant K as tracecheck
    loop each scenario file
        T->>F: read s1_main.txt, s1_main.expected.txt
        T->>R: run(scenario, speed)
        R->>C: Cell(context, timing, hardware config), start()
        loop the operator, on the test's thread
            R->>C: Dispatch to a robot's hardware; CurtainBroken to the coordinator
            C->>X: log every message, with its time
        end
        R->>C: stop()
        X-->>R: the log
        R-->>T: the log
        Note over T: check P1 over the whole log<br/>write the actual log to tests/actuals/
        T->>K: expected log, actual log
        K-->>T: ok, or where they differ
    end
```

| Part | Where | Responsibility |
|---|---|---|
| The scenarios | `scenarios/` | a scenario file and an expected log for each scenario (section 3.3) |
| The test | `tests/test_scenarios.py`: `test_every_scenario_file` | runs every scenario file through the test driver; checks P1 over the whole log (`both_in_zone`), since an expected log with gaps cannot; writes the actual log to `tests/actuals/`, and runs `tracecheck` on it. A scenario whose expected log has alternatives runs ten times or more, each run keeping its own trace (`<name>.run<n>.actual.txt`), and the tally of which alternative each matched is printed (visible with `pytest -s`) and written to `tests/actuals/<name>.alternatives.txt`. The same file also tests the P1 oracle itself, on hand-written traces and against Table 4's rendering |
| The test driver | `tests/scenario_runner.py` | reads a scenario file into a `Scenario` (dispatches, curtain, times); `run(scenario, speed)` creates a `RunContext(speed)` whose clock runs `speed` times faster than real time, starts the cell with `Timing.SPEC` and the scenario's hardware times unchanged, plays the operator on the calling thread, stops the cell, and returns the log (already in the cell's time). A run whose plumbing failed -- an inbox that stayed full, or a thread that did not stop -- raises `RunFailed` with the failures and the log, instead of handing a meaningless log to the checker |
| The checker | `tracecheck/tracecheck.py` | compares an actual log with its expected log, in order and within the time bounds, and says where they differ (Python 3.8+, standard library only) |
| Run every check | `scripts/check.py` | the one command, also run by CI: `pytest` (every unit test and scenario), `ruff check .` and `mypy src tests scripts`, each run even when another fails; exits non-zero if any failed |

The system is in `src/cell/`; the test and the test driver in `tests/`. They
use the system only through `Cell.start`, `stop` and the messages; the system
never uses them (SPEC.md, section 3.4). The checker can also be run by hand:
`python tracecheck/tracecheck.py --dir scenarios tests/actuals`.

#### Unit tests

Unit tests complement the scenarios:

- `tests/test_robot_controller.py`: M1, transition by transition and exhaustive sneak paths; the normal, dwell, stop and move-timeout run loops. T15 and T16 are also checked for robot B, since the log drops the robot inside `Alarm(...)` and the coordinator ignores an `Alarm` from a non-holder: no scenario would catch a controller that always raised `Alarm(A)`.
- `tests/test_coordinator.py`: M2, transitions and guards with exhaustive sneak paths; the FIFO hand-over and emergency latch.
- `tests/test_robot_hardware.py`: the fake hardware (D3): `Dispatch` passed on as `Job`, travel/work sensor events, `Move(Out)` cancelling `Done`, `Stop`, stuck drives, and that only a `Reset` releases the drive latch a `Stop` set (D12) -- without which the reset of E2 would deadlock, the `Move(Out)` being dropped and no `Clear` ever coming.
- `tests/test_cell.py`: the assembler (D1, D3, D11): the five threads start and end on `stop`, the curtain reaches the coordinator, and a dispatch reaches the controller through the robot's hardware; and `stop()` records a thread that outlives its join, while a clean run records no failure at all, so that check has meaning.
- `tests/test_scenario_parser.py`: the scenario-file format of section 3.3, including defaults, and the parser's error on a malformed line.
- `tests/test_cell.py` also covers the reset end to end through `Cell` (E2, D12): A stopped in the zone by the curtain, then reset, `Resume`, and the zone released again.
- `tests/test_scenario_runner.py`: the run length of section 3.2: a scenario whose only input is a curtain break still runs for `ZONE_LIMIT` + 2 s from the start, and never ends before the curtain.
- `tests/test_infra.py`: log rendering (Table 4), the log's time order (D8), the speed rule (D9), the bounded inboxes (D1), and the failure reporting that goes with them: an inbox that stays full is recorded and stops the run rather than ending a component's thread, and `fail` records what went wrong with its time, beside the log and not in it.

### 3.2 The fake environment

The test driver plays the operator, on the test's thread. It dispatches jobs to
the robots' hardware (`Dispatch`), which passes each on to its controller as
`Job`, and it breaks the curtain by sending `CurtainBroken` to the coordinator
(SPEC.md, D11). The robots' hardware is a fake that is part of the system
(SPEC.md, D3): on `Move(In)`/`Move(Out)` it takes `TRAVEL` and then reports
`InZone`/`Clear`; after entering, it runs the job for `WORK_TIME` and reports
`Done`, once per entry (a further `Dispatch` while that job runs is passed on as
`Job`, which a busy controller ignores, and does not restart the work timer, so
no second `Done` follows it, S12); on `Move(Out)` it gives up the job, so a `Done` still pending is never
reported (a robot that leaves on its dwell timer, S4 and S10, never reports
`Done` after it); on `Stop` it halts and cancels any pending `Done`; unless the scenario
makes a drive stuck on entry or exit (`stuck = a in` for S3, `stuck = a out`
for S9).

It also presses the reset (`Reset`, E2), which goes to the coordinator and to
both drives (SPEC.md, D12). The drives are sent it first, and that order is the
reason the reset cannot deadlock: the coordinator answers a reset by sending
`Resume` to the holder, whose controller answers with `Move(Out)`, so the
earliest that move can reach a drive's inbox is two hops later -- the latch is
always already released when it arrives, by FIFO alone and with no timing
assumption. A reset is not checked against the curtain's beam, which is not
modelled (SPEC.md, section 2.4): the operator is trusted to have cleared the
cell before pressing it.

A run ends when no operator action is still planned and `ZONE_LIMIT` + 2 s has
passed since the last dispatch, or since the start of the run when there is no
dispatch (a scenario whose only input is a curtain break, S14), and never less
than 2 s after the last operator action, so an action late in a run is still
played, received and logged before the threads stop: long enough for
that job to be served or for the robot to be stopped, and always finite, even
when a robot never finishes (S2, S4). The test driver then stops every thread
and returns the whole log.

**Limitation: a dispatched job while the robot is busy is lost.** A `Job` with
no transition is ignored (SPEC.md, D6), so S6 dispatches A's second job only
after the first has finished and A is `Idle` again.

### 3.3 Scenario files and expected logs

A scenario file (`scenarios/<name>.txt`) has one item per line; text after `#`
is a comment. The parameters hold for the whole run, wherever they are written.

```text
travel = 1000              # a robot takes 1000 ms to move in or out (default TRAVEL, 1000)
work = 500                 # a job in the zone takes 500 ms (default WORK_TIME, 500)
dispatch a at 0            # robot A is dispatched a job at 0 ms
dispatch b at 2000         # robot B is dispatched a job at 2000 ms
curtain at 1500            # the light curtain is broken at 1500 ms (default: never)
reset at 3000              # the operator resets the cell at 3000 ms (default: never)
stuck = a in               # robot a or b fails to confirm move 'in' or 'out' (default: none)
```

Its expected log (`scenarios/<name>.expected.txt`) has one line per arrow to or
from a controller or the coordinator, in order, as the log prints it (the
arrows between the operator and the hardware are not logged). A line `...`
stands for any number of messages, and a line `or` separates alternatives;
without a final `...`, nothing may follow the last line, so the end of the log
is checked too. A label (`t1:`) names a line, and a later line may bound its
time from it: `after <ms> of t1` (at least) and `within <ms> of t1` (at most,
plus `SLACK`), with the required time of SPEC.md, section 2.2, named in a
comment. The full notation is in [tracecheck/README.md](tracecheck/README.md).

The messages, and the form each takes in the log, are in SPEC.md, Table 4. To
write an expected log, follow the scenario through the state machines (SPEC.md,
section 3.3): each message a controller receives (`In`) is followed by the
outputs of the transition it triggers, in the order the state machine lists
them. A `GRANT_LIMIT` or `ZONE_LIMIT` bound is measured from the robot's
`In(X, Job)`, not from its `Out(X, Request)`: P2 and P3 are written from the
`Request`, so measuring from the `Job` starts the clock one message earlier and
makes the bound stricter than the property asks, which is the safe direction.
Every expected log here does it that way.

A robot's `Request` is followed by the coordinator's `LockOut(Granted(…))`
if the token is free, and its `Release` by the next robot's
`LockOut(Granted(…))` if one is waiting; the robot's own received `Granted` is
left out, as Table 4 explains. S1's expected log, complete, is the worked
example. When only the end of a log matters, start it with `...` and then the first
message that shows what the scenario is about, as S4 does; every other expected
log here is complete, which also checks that nothing comes before.

```text
...                                               # only the end of the log is compared
In(A, InZone)
t1: Out(A, StartTimer(5000))
In(A, Timeout)              after 5000 of t1  within 5000 of t1    # P5: MAX_DWELL
Out(A, Move(Out))
Out(A, StartTimer(2000))
In(A, Clear)
Out(A, StopTimer)
Out(A, Release)
```

A scenario whose expected log has alternatives (S5) runs 10 times, the others
once; `REPEAT=n pytest` runs each n times, and never fewer than 10 for one with
alternatives. The scenarios run one after the
other, so that they do not delay each other's threads. For each, the test
writes the actual log to `tests/actuals/<name>.actual.txt`, in the format of
the expected log with each message's time as a comment. Never copy an actual
log into an expected log (criterion 2).

### 3.4 Testing on real threads

Everything runs on real threads with `RunContext(speed)` advancing cell time
`speed` times faster than real time. The cell does not know it (SPEC.md, D9):
the run passes `Timing.SPEC` and the hardware's `travel` and `work` times
unchanged, while `RunContext` reports cell time from `now_ms()` and converts
queue waits back to real seconds (and the test driver scales its real-time
sleeps between operator actions by `speed`). Because `RunContext` timestamps
every log entry with `now_ms()` and `StartTimer` uses the unchanged cell
times, logs and expected logs are already in the cell's time with no
conversion. `speed` must divide 1000.

**Python threads take turns.** Because of the global interpreter lock, only one
thread runs Python at a time, and the operating system hands the lock around in
chunks; a thread can wait tens of milliseconds for it. So this project runs at
**`speed` = 5** (not the airlock's 10), which doubles the real-time gap between
events.

**`SLACK` = 200 ms** in the cell's time (40 ms of real time at speed 5). It has
to cover the threads' lateness and no more, because a slack as wide as the bound
it tolerates makes that bound untestable: with `SLACK` = `STOP_LIMIT` = 1000 ms,
as it was, S2 and S11 accepted a stop command 2 000 ms after the broken curtain,
twice what P4 allows, which we confirmed by delaying the coordinator's stop by
1 900 ms and watching both scenarios pass. So the value is measured, not chosen
for comfort: over the whole suite the worst a bounded line has run beyond its
bound is 28 ms, and the curtain stops of S2, S7, S8 and S11 land within 2 ms of
the break. 200 ms is about seven times that worst case, and leaves P4 checked at
1 200 ms. If a scenario ever fails on a bound rather than on an order, measure
the actual logs before widening this. Then:

- Scenarios keep independent events apart, by half a second or more in the
  cell's time (100 ms of real time at speed 5), which makes a change of order
  unlikely. Where several orders remain possible, the expected log allows each,
  with `or` or with a gap (`...`): in S5, a robot's request may reach the
  coordinator just before the other robot releases the token, or just after.
- A `within` bound allows `SLACK` more than the requirement, since threads are
  late. An `after` bound allows nothing less: a correct timer never fires early.
  That relies on the implementation logging `StartTimer` before it sets the
  deadline.
- The scenarios are the same every time, but their timing is not, so a failure
  may not repeat: run it again (`REPEAT`), and read its actual log.

#### Table 7. Times and test values

| Name | Value | Where | Meaning |
|---|---|---|---|
| `MAX_DWELL` | 5 000 ms | SPEC.md, P5 | the longest a robot may stay in the zone |
| `STOP_LIMIT` | 1 000 ms | SPEC.md, P4 | the longest from a broken curtain to the stop command |
| `GRANT_LIMIT` | 9 000 ms | SPEC.md, P2 | the longest from a request to the zone being granted |
| `ZONE_LIMIT` | 11 000 ms | SPEC.md, P3 | the longest from a request to the robot being in the zone |
| `MOVE_TIMEOUT` | 2 000 ms | SPEC.md, P6 | the longest allowed for a move (in or out) to be confirmed by its sensor |
| `RESET_LIMIT` | 2 000 ms | SPEC.md, P7 | the longest from a reset to the zone being available again |
| `TRAVEL` | 1 000 ms | here; `robot_hardware.py` | fake hardware: time a robot takes to move in or out, unless the scenario says otherwise |
| `WORK_TIME` | 500 ms | here; `robot_hardware.py` | fake hardware: time a job in the zone takes, unless the scenario says otherwise |
| `speed` | 5 | here; `scenario_runner.py` | how much faster than real time the tests run (must divide 1000) |
| `SLACK` | 200 ms | here; `scenario_runner.py` | how late a bounded line may be beyond its bound (`tracecheck --slack`) |
