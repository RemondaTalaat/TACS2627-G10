# Two-robot work-zone controller: specification

This document specifies the context, requirements and design of a controller
for two robots that share a single work zone, independently of the programming
language. The test plan is in [TEST.md](TEST.md); the implementation is in
Python 3.12 (`src/`, `tests/`). Every item has an id, so that it can be cross
referenced from the documents, the code (`# Implements: P1`) and the tests
(`# Verifies: P1`).

This is TACS 2026/27 Assignment II, problem 10, by group G10. The architecture
follows the teaching team's worked example, a two-door airlock
(<https://github.com/joaopascoalfariafeup/airlock>); parts of its documents,
scenarios and `tracecheck` tool are adapted here, as recorded in
[AGENT_LOG.md](AGENT_LOG.md).


## 1. Context

Two industrial robots, A and B, stand at a shared work zone: a region of the
cell that both can reach but that only one may occupy at a time, because their
arms would otherwise collide. Each robot does jobs; some jobs need the robot to
enter the zone, work there for a while, and leave.

The cell has:

- for each robot, a **drive** that moves it into or out of the zone, and two
  position sensors: *in zone* (the robot has fully entered) and *clear* (the
  robot has fully left);
- for each robot, a **work-done** signal that reports when the current job in
  the zone is finished;
- a single **light curtain** across the entrance to the zone: a safety beam
  that, when broken (a person or obstacle crosses it), must bring the robot in
  the zone to an immediate stop.

A robot is told to start a job by an **operator** (in the tests, the test
driver). The controller never sees the operator directly: a dispatched job
reaches the robot's controller as a `Job` message from its hardware, exactly
as a real field bus would deliver it.


## 2. Requirements

### 2.1 Functional requirements

What the controller does for the cell: the journeys the robots make, and the
alternative and exception flows that can happen in them. They say *what*
happens; section 2.2 says *within what limits*.

#### Table 1. Robot journeys

| # | Journey |
|---|---|
| J1 | Robot A does a job in the zone: when dispatched, it requests the zone, enters when granted, does its work, and leaves. |
| J2 | Robot B does a job in the zone: the same, for B. |
| J3 | A robot does two jobs in a row: it is dispatched again after finishing the first, and takes the zone a second time. |
| J4 | Both robots are dispatched at once: each does its job, one at a time, in the order the zone is granted. |

#### Table 2. Alternative and exception flows

| # | Flow | What the controller does |
|---|---|---|
| A1 | A robot's work is not finished by the time its allowed stay in the zone runs out. | The robot leaves the zone anyway, freeing it for the other robot; the job must be dispatched again to be finished (section 2.2, P5). |
| E1 | The light curtain is broken (a person reaches into the zone), whether a robot is entering, working or leaving, or no robot holds the zone at all, or a drive fails to confirm a move within `MOVE_TIMEOUT` (section 2.2, P6). | The controller stops the robot that holds the zone, if there is one, at once, and keeps the zone blocked: no robot may enter until the cell is reset (E2). |
| E2 | The cell is reset after an emergency stop: the operator has cleared the zone and the curtain's beam, and presses reset. | The coordinator commands the robot that holds the zone out of it, and the zone becomes available again only once that robot's *clear* sensor confirms it has left -- free, or granted to a robot that asked for it while the cell was blocked (section 2.2, P7). With no robot to clear, the zone becomes available at once. |


### 2.2 Non-functional requirements: temporal properties

How well, and within what limits, the controller must do what section 2.1
says: safety, timeliness and robustness, each with a named time.

#### Table 3. Temporal properties

| # | Kind | Property | Hazard if violated |
|---|---|---|---|
| P1 | safety | The two robots are never in the zone at the same time, even partially (from the moment a robot is told to move in until it is confirmed clear). | the robots collide (severe) |
| P2 | bounded response | A robot's `Request` for the zone is answered by `Granted` within `GRANT_LIMIT` = 9 s, unless an emergency comes first. This is the worst case: the other robot has just been granted the zone, so it enters (`MOVE_TIMEOUT`), stays as long as it may (`MAX_DWELL`) and leaves (`MOVE_TIMEOUT`). | a robot waits for ever to be let into the zone (medium) |
| P3 | bounded response | A `Request` is followed by that robot actually being in the zone within `ZONE_LIMIT` = 11 s (P2 plus this robot's own entry, `MOVE_TIMEOUT`), unless an emergency comes first. | a robot is granted the zone but never reaches it (medium) |
| P4 | safety + bounded response | When the light curtain is broken, a robot that holds the zone and is still under power -- entering it, in it, or leaving it -- is commanded to stop within `STOP_LIMIT` = 1 s. A holder already in `Stopped` is not commanded again: its drive was halted when it was stopped, so there is nothing left to stop (D7, and S16). And no robot enters the zone afterwards until reset, whether or not a robot held it at the break (E1). | a robot moves next to a person (severe) |
| P5 | timing | A robot in the zone starts leaving when its work is done or when `MAX_DWELL` = 5 s has elapsed since it entered, whichever happens first (A1). | a robot that never finishes keeps the other waiting for ever (P2, P3) (medium) |
| P6 | robustness | A move (in or out) not confirmed by its sensor (`InZone` or `Clear`) within `MOVE_TIMEOUT` = 2 s raises the alarm (`Alarm`) and stops the robot at that moment, and only then (E1). | a stuck or failed drive leaves the controller waiting without halting or alerting |
| P7 | bounded response | After a `Reset`, the zone is available again -- free, or granted to a robot that was waiting -- within `RESET_LIMIT` = 2 s, unless the stopped robot's own exit fails (P6). This is the worst case: the robot that holds the zone drives out, which may take up to `MOVE_TIMEOUT` (E2). | the cell cannot be brought back into service, and the operator is tempted to bypass the curtain instead (medium) |

All are *temporal properties*: statements about the valid traces of events over
time, checkable on the event log. P1 is a *safety property*: nothing bad ever
happens. P2 to P7 are *real-time properties*: something good happens within a
time limit (*bounded liveness*), and, for P5, not before its time either
(*safety*), and, for P6, raises the alarm at `MOVE_TIMEOUT`, and never before
or on a confirmed move, and, for P7, brings the zone back into service within
`RESET_LIMIT` of the reset. The protocol between the components that makes P1 hold
is part of the design (section 3.1).

**Assumptions for the bounded-response properties.** P2 and P3 hold only while
the holding robot's own movements and work are themselves bounded (it enters,
stays at most `MAX_DWELL`, and leaves): a robot cannot enter the zone if the
other never leaves it. They also hold only while the cell has not latched
`Emergency`: a broken curtain, with the zone held (T14) or free (T18), and a
move-timeout `Alarm` (T17) all end the obligation to grant the zone -- for the
request already waiting and for every later one, since the zone then stays
blocked until the cell is reset. So "unless an emergency comes
first" in P2 and P3 means before the obligation is discharged: before the zone is
granted, for P2, and before the robot is in the zone, for P3. That takes in an
emergency latched before the request was even made (S14), and one that arrives
after the grant but before the robot has entered -- in S16 the drive's own
failure raises it (P6), and A, granted at once, never reaches the zone, so it is
the `Alarm` and not a late grant that ends P3's obligation.

P4 holds while a robot that holds the zone obeys the stop command, and its first
half asks nothing of a holder that is already `Stopped`: the stop it would
command has already been given. Its second half, that no robot enters until
reset, holds in every case and has no such exception.

P7 holds while the stopped robot's drive answers the reset and leaves the zone
within `MOVE_TIMEOUT`; if that exit is not confirmed either, the move timeout
raises the alarm again (T16, P6) and the cell returns to `Emergency`, which ends
P7's obligation exactly as it ends P2's and P3's.

**The derived times assume message passing takes no time.** `GRANT_LIMIT`,
`ZONE_LIMIT` and `RESET_LIMIT` are each a sum of the components they are built
from -- a move, a stay, a move -- and a decision function takes no time (D4), so
the only thing left inside those windows is the handing of messages from one
component's inbox to the next. The derivations treat that as instantaneous. It
is not: in these scenarios it costs on the order of tens of milliseconds, so the
worst case of each of the three can be exceeded by about that much
(`GRANT_LIMIT` = 2 000 + 5 000 + 2 000 is reached at 8 998 ms by the components
alone, and `RESET_LIMIT` = 2 000 at 1 999). This is a deliberate simplification,
and it is where the tests take over rather than the specification: every
`within` bound is checked with a tolerance sized from measured lateness
(`SLACK`, TEST.md, Table 7). A cell whose inboxes were deep enough for message
latency to matter at the scale of these times would already have broken the
assumption in section 2.4 that the inboxes are not backed up.


### 2.3 Main journey, as the cell sees it

```mermaid
sequenceDiagram
    actor O as operator
    participant A as robot A
    participant Z as work zone
    O->>A: Dispatch
    A->>Z: Request
    Note over A,Z: only when free (P1); granted within GRANT_LIMIT = 9 s (P2), in the zone within ZONE_LIMIT = 11 s (P3)
    Z->>A: Granted
    Note over A: works in the zone, at most MAX_DWELL = 5 s (P5)
    A->>Z: Release
    Note over A,Z: the zone is free again for the other robot
```

**Figure 1.** *UML sequence diagram of the main journey, J1, as the cell sees
it, with the properties and times of section 2.2. The work zone stands for the
shared resource, arbitrated by the coordinator (section 3). A robot whose work
is not finished within `MAX_DWELL` leaves anyway and must be dispatched again
(P5, A1). Section 3.2 adds the interactions inside the controller.*


### 2.4 Constraints, assumptions and exclusions

Constraints, on the solution:

- Each component runs on its own thread, and they share nothing but bounded
  message queues and the run context: the event log, the clock and the stop
  flag (section 3.4).
- The hardware (drives, sensors, light curtain) is faked by threads, behind
  the same queues that drivers for real devices would use.
- The code uses only the Python standard library and a test framework
  (`pytest`), checked by `ruff` and `mypy`.

Assumptions:

- A robot is in the zone only once its *in zone* sensor has reported; it is out
  only once its *clear* sensor has reported. Partial presence between the two
  is treated as "in the zone" for safety.
- A dispatched robot eventually completes and leaves, within its limits
  (section 2.2); otherwise P2 does not apply to the robot waiting for it.
- The operator clears the zone and the curtain's beam before pressing reset
  (E2), and the drives answer again once reset: a `Stop` latches a drive, and
  the reset is what releases that latch (D12).
- The inboxes are not backed up. The emergency stop travels as an ordinary
  message, through the coordinator's inbox and then the controller's, and each
  component has one bounded inbox shared by all of its senders, with no
  priority between them (D1). So `STOP_LIMIT` assumes a stop is never queued
  behind a backlog of normal traffic. A real cell would also wire the curtain
  to a hardware safety relay; this controller is the software half of that
  interlock, not the whole of it.
- `STOP_LIMIT`, `GRANT_LIMIT` and `ZONE_LIMIT` are requirements on the
  controller, not mechanisms inside it: no component measures them, and nothing
  raises an alarm when one is exceeded. They are checked on the event log, by
  the tests (TEST.md). Only `MAX_DWELL` and `MOVE_TIMEOUT` are enforced at run
  time, by the robot's own timer (D5, P5, P6). A watchdog that noticed a missed
  bound while the cell was running is a later refinement.

Exclusions:

- Restoring the curtain's beam is not modelled, and neither is any interlock
  that would check it: the `Reset` *is* the operator asserting that the zone and
  the beam are clear (E2). A reset pressed with a person still in the beam would
  be accepted, and the cell would carry on. In a real cell the beam's own state
  would gate the reset; here the operator is trusted for it.
- Two faults are modelled: the broken curtain (E1, P4) and a drive that fails
  to confirm a move within `MOVE_TIMEOUT` (E1, P6). Lost or duplicated messages
  and other sensor faults are out of scope.
- The operator is not modelled inside the system; the test driver plays it
  (section 3.1).


## 3. Design

### 3.1 Structure

The runtime structure is a communication diagram (Figure 2): each box is an
active object (`name : Class`) with its own thread and one bounded inbox, that
shares no memory with the others (D1); each line is a link, labelled with the
messages it carries and their direction (↓ from the upper object to the lower,
↑ the other way). A line is not a queue: each object has a single inbox that
receives the messages of all its links, so its thread waits in one place only.
The dashed object is the environment: the operator and the person who may break
the curtain, both played by the tests on the test's thread.

```mermaid
flowchart TB
    env((operator / curtain / reset))
    hwA["robot A hardware : RobotHardware (fake)"]
    hwB["robot B hardware : RobotHardware (fake)"]
    ctrlA["robot A controller : RobotController"]
    ctrlB["robot B controller : RobotController"]
    co["coordinator : Coordinator"]
    env ---|"Dispatch, Reset, Pass-through faults ↓"| hwA
    env ---|"Dispatch, Reset ↓"| hwB
    env -.->|"CurtainBroken, Reset ↓ (D11, D12)"| co
    hwA ---|"Job, InZone, Clear, Done ↓\n↑ Move, Stop"| ctrlA
    hwB ---|"Job, InZone, Clear, Done ↓\n↑ Move, Stop"| ctrlB
    ctrlA ---|"Request, Release, Alarm ↓\n↑ Granted, Stop, Resume"| co
    ctrlB ---|"Request, Release, Alarm ↓\n↑ Granted, Stop, Resume"| co
    classDef envc stroke-dasharray: 5 5
    class env envc
```

**Figure 2.** *UML communication diagram (adapted) of the active objects at
runtime and the message types they exchange, and with the environment. The
environment's reset reaches the coordinator, which decides what happens next,
and each robot's hardware, whose drive it releases (D12).*

Table 4 lists every message, with how it appears in the event log; the expected
logs of TEST.md are written in this form, with the robot's name, `A` or `B`.
The log is written by the robot controllers and the coordinator: each logs the
messages it receives (`In`, `LockIn`) and those it sends (`Out`, `LockOut`). A
message between a robot's hardware and its controller is logged once: as
received if it comes from the hardware (`In(A, Job)`), as sent if it goes to it
(`Out(A, Move(In))`). A message between a robot controller and the coordinator
is logged once, by the **sender** (`Out(A, Request)`, `Out(A, Alarm)`,
`LockOut(Granted(A))`, `LockOut(Stop(A))`); the receiving side does not log it.
So the log holds one line per arrow, which is what lets an expected log with no
gaps match it at all: a log that also carried the received copies
(`LockIn(Request(A))`, `In(A, Granted)`) could never match one. Messages between the environment and the hardware
(`Dispatch`) are not logged; they reach the controller as `Job`. The curtain,
owned by the coordinator (D10, D11), is logged by it as received,
`LockIn(CurtainBroken)`. A message is logged when it arrives or is sent,
whatever the state machine then does with it (D8): one with no transition is
logged as received and nothing follows it, which is how an expected log shows
that it was ignored rather than acted on (D6, and S12's second `In(A, Job)`).

#### Table 4. Messages

| Message | From → to | Meaning | In the log |
|---|---|---|---|
| `Dispatch` | operator → robot hardware | a job is dispatched to the robot | not logged |
| `Job` | robot hardware → controller | a dispatched job, passed on | `In(A, Job)` |
| `InZone` | robot hardware → controller | the drive's sensor: the robot is fully in the zone | `In(A, InZone)` |
| `Clear` | robot hardware → controller | the drive's sensor: the robot is fully out of the zone | `In(A, Clear)` |
| `Done` | robot hardware → controller | the work-done signal: the job in the zone is finished | `In(A, Done)` |
| `Move(In)`, `Move(Out)` | controller → robot hardware | start driving the robot into / out of the zone | `Out(A, Move(In))` |
| `Stop` | controller → robot hardware | stop the robot's drive at once (emergency) | `Out(A, Stop)` |
| `Request`, `Release` | controller → coordinator | ask for the zone; give it back | `Out(A, Request)`, `Out(A, Release)` |
| `Alarm` | controller → coordinator | a move was not confirmed within `MOVE_TIMEOUT`; the robot has stopped and keeps the zone | `Out(A, Alarm)` |
| `Granted` | coordinator → controller | the robot now holds the zone | `LockOut(Granted(A))` |
| `Stop` | coordinator → controller | abort: the curtain was broken, stop now | `LockOut(Stop(A))` |
| `CurtainBroken` | environment → coordinator | the light curtain was broken (D11) | `LockIn(CurtainBroken)` |
| `Reset` | environment → coordinator, and → each robot's hardware | the operator resets the cell after an emergency (E2, D12) | `LockIn(Reset)`, by the coordinator; the hardware's copy is not logged, as `Dispatch` is not |
| `Resume` | coordinator → controller | the cell is reset and you still hold the zone: leave it | `LockOut(Resume(A))` |
| `StartTimer(ms)`, `StopTimer` | controller → itself | set its timer to `ms` from now, replacing any running one; stop it | `Out(A, StartTimer(5000))`, `Out(A, StopTimer)` |
| `Timeout` | the robot's timer → controller | the timer has run out | `In(A, Timeout)` |

The two robot controllers and the coordinator make up the controller. The
shared resource is the right to be in the zone, a token held by the
coordinator, with a FIFO queue of the robots waiting for it (D2). With each
robot's hardware they make up the system; only the operator and the curtain are
outside it.

The robots and the coordinator use the token through a protocol: the
coordinator grants it to one robot at a time, a robot enters only while it holds
it, and it releases it only once its *clear* sensor has confirmed it has left
(D2). This protocol is what makes P1 hold; the main scenario (section 3.2) and
the state machines (section 3.3) specify it in full, and the tests check that
the implementation follows it (TEST.md, criterion 3).

Each robot's hardware is part of the system (D3). Here it is a fake: one thread
per robot, standing for both the drive and its sensors. Real drivers would
replace it behind the same queues, and nothing else would change.


### 3.2 Main scenario with internal interactions (S1)

The main journey (J1, section 2.3) expanded with the internal participants.
Robot B is dispatched while A is still in the zone, so B's request is queued and
granted only once A has left. Other scenarios (the fault, the dwell timer,
two robots at once) are described in TEST.md, section 2.

```mermaid
sequenceDiagram
    actor O as operator
    participant HA as robot A hardware
    participant A as robot A controller
    participant C as coordinator
    participant B as robot B controller
    participant HB as robot B hardware
    Note left of O: t = 0 ms
    O->>HA: Dispatch
    HA->>A: Job
    A->>C: Request
    C->>A: Granted
    A->>HA: Move(In)
    A->>A: StartTimer(MOVE_TIMEOUT)
    HA->>A: InZone
    A->>A: StartTimer(MAX_DWELL)
    HA->>A: Done
    A->>A: StopTimer
    A->>HA: Move(Out)
    A->>A: StartTimer(MOVE_TIMEOUT)
    Note left of O: t = 2 000 ms
    O->>HB: Dispatch
    HB->>B: Job
    B->>C: Request
    Note over C: A holds the token: B is queued
    HA->>A: Clear
    A->>A: StopTimer
    A->>C: Release
    C->>B: Granted
    B->>HB: Move(In)
    B->>B: StartTimer(MOVE_TIMEOUT)
    HB->>B: InZone
    B->>B: StartTimer(MAX_DWELL)
    HB->>B: Done
    B->>B: StopTimer
    B->>HB: Move(Out)
    B->>B: StartTimer(MOVE_TIMEOUT)
    HB->>B: Clear
    B->>B: StopTimer
    B->>C: Release
```

**Figure 3.** *UML sequence diagram of the main scenario, S1, with the
interactions inside the controller. Robot B is dispatched while A is still in
the zone, so B waits for the token, which A releases once its* clear *sensor
confirms it has left. The expected log of S1 is copied from this diagram
(TEST.md, section 3.3).*

Every arrow answers one received before it: the robot enters because the zone
was granted, and it leaves because its work is done (or its dwell timer fired).
Timers are self-messages, since each robot keeps its own (D5).


### 3.3 State machines

Each relevant component behaves as a state machine. In the code, each is a
decision function: given the state and a message, it returns the next state and
what to do, with no I/O, threads or clock; the component's thread does what was
decided (D4). The code can then be reviewed against the diagram, transition by
transition.

**M1: Robot controller**

```mermaid
stateDiagram-v2
    direction LR
    state RobotController {
        [*] --> Idle
        Idle --> Waiting: T1 Job / Request
        Waiting --> Entering: T2 Granted / Move(In), StartTimer(MOVE_TIMEOUT)
        Entering --> InZone: T3 InZone / StartTimer(MAX_DWELL)
        InZone --> Leaving: T4 Done / StopTimer, Move(Out), StartTimer(MOVE_TIMEOUT)
        InZone --> Leaving: T5 Timeout / Move(Out), StartTimer(MOVE_TIMEOUT)
        Leaving --> Idle: T6 Clear / StopTimer, Release
        InZone --> Stopped: T7 Stop / Stop, StopTimer
        Entering --> Stopped: T8 Stop / Stop, StopTimer
        Leaving --> Stopped: T9 Stop / Stop, StopTimer
        Entering --> Stopped: T15 Timeout / Stop, Alarm
        Leaving --> Stopped: T16 Timeout / Stop, Alarm
        Stopped --> Leaving: T23 Resume / Move(Out), StartTimer(MOVE_TIMEOUT)
    }
```

**Figure 4.** *UML state machine M1, of a robot controller: 12 transitions, each
labelled `id event / actions`. Every other message is ignored (D6), and
`Stopped` is left only by a reset (T23, D7).*

`Stopped` is latched until the cell is reset (D7): a stopped robot stays
stopped, and the coordinator keeps the zone blocked, until a `Resume` tells it
to leave (`T23`, E2). It then drives out like any other holder, and `Clear`
returns it to `Idle` and releases the zone (`T6`); if that exit is not confirmed
either, `T16` stops it and raises the alarm again. All other messages with no
transition are ignored (D6). In particular, a second `Job` while the robot is
busy is ignored: a job dispatched while the robot is not `Idle` is lost and
must be dispatched again (version 1 simplification). Each move arms the
`MOVE_TIMEOUT` timer (`T2`, `T4`, `T5`): `InZone` replaces it with the
`MAX_DWELL` timer (`T3`, D5), `Done` explicitly cancels `MAX_DWELL` before
arming the exit move timer (`T4`), and `Clear` cancels the exit move timer
before releasing (`T6`). The light curtain is handled whenever the robot holds
the zone: in it (`T7`), while entering (`T8`) or while leaving (`T9`); in all
three the robot stops its drive, cancels its running timer (`StopTimer`), and
latches `Stopped`. If a move is not confirmed before `MOVE_TIMEOUT` fires
(`T15` while entering, `T16` while leaving), the controller halts the drive
(`Stop`), raises `Alarm` to the coordinator, and latches `Stopped` without
releasing the zone.

**M2: Coordinator**

```mermaid
stateDiagram-v2
    direction LR
    state Coordinator {
        state next <<choice>>
        [*] --> Free
        Free --> Held: T10 Request(d) / holder = d, Granted(d)
        Held --> Held: T11 Request(d) [d != holder, d not in queue] / add d at the end of queue
        Held --> next: Release(d) [d = holder]
        next --> Free: T12 [queue empty]
        next --> Held: T13 [queue not empty] / holder = take first of queue, Granted(holder)
        Held --> Emergency: T14 CurtainBroken / Stop(holder)
        Free --> Emergency: T18 CurtainBroken /
        Held --> Emergency: T17 Alarm(d) [d = holder] /
        state reset <<choice>>
        Emergency --> Held: T19 Reset [holder exists] / keep holder and queue, Resume(holder)
        Emergency --> reset: Reset [no holder]
        reset --> Free: T20 [queue empty]
        reset --> Held: T21 [queue not empty] / holder = take first of queue, Granted(holder)
        Emergency --> Emergency: T22 Request(d) [d != holder, d not in queue] / add d at the end of queue
    }
```

**Figure 5.** *UML state machine M2, of the coordinator: the token is free, or
held by one robot, with a FIFO queue of the robots waiting for it (D2). A
release goes through a choice, on whether a robot is waiting (T12 or T13). A
broken curtain while the token is held stops the holder and latches
`Emergency` (T14, D10); broken while the token is free it latches `Emergency`
with nobody to stop, so that no robot is let into a zone whose beam is broken
(T18, P4); a move-timeout `Alarm` from the holder also latches `Emergency`
without sending a duplicate stop (T17). A `Reset` is the only way out of
`Emergency` (E2): with a holder it returns to `Held` and tells that robot to
leave (T19), and with no holder the zone becomes available at once, through the
same choice a release goes through (T20, T21). A `Request` that arrives while
the cell is blocked is queued rather than lost (T22), so the robot that made it
is served once the cell is back.*

Variables: `holder`, the robot that has the token (in the code, part of the
state, `Held(holder)`); and `queue`, the waiting robots in FIFO order, empty
when `Free`. A `Request` from the holder or from a robot already in the queue,
and a `Release` or `Alarm` from a robot that is not the holder, are ignored. An
`Alarm` while `Free` is ignored, since no robot is moving to raise one; a
`CurtainBroken` while `Free` is not, because the beam is broken whether or not
a robot is in the zone: it latches `Emergency` with no holder and nothing to
stop (T18), so the next `Request` is never granted and nobody is driven in
beside the person who broke it (P4). T18 leaves `holder` unset, since there was
none; that is what the guards of T20, T21 and T22 read when they ask whether
anybody holds the zone. In `Emergency` the coordinator keeps the
holder it had, so a stopped robot is never asked to move again until it is told
to leave, and it still queues a `Request` (T22), so a robot that asked while the
cell was blocked is not left waiting for ever. Everything else is ignored there,
and only a `Reset` leaves it (T19, T20, T21): the zone stays blocked until the
operator resets the cell (E2). The token is never freed with a robot still
inside the zone -- after T19 the holder keeps it until its own `Clear` releases
it (T6, then T12 or T13) -- which is what keeps P1 true across a reset too.


### 3.4 Implementation modules and dependencies

Each module is a file in `src/cell/`, with a class of the same name; the
decision function of each state machine is `on_input`.

```mermaid
flowchart TB
    subgraph modules [" "]
        cell["Cell"]
        ctrl["RobotController"]
        co["Coordinator"]
        hw["RobotHardware"]
        ctx["RunContext"]
        cell -.-> ctrl
        cell -.-> co
        cell -.-> hw
        ctrl -.-> ctx
        co -.-> ctx
        hw -.-> ctx
    end
    msg["Messages"]
    modules -.-> msg
```

**Figure 6.** *Module dependency diagram (a dashed arrow means "uses"). Every
module uses `Messages`, the shared vocabulary. The test driver, which uses
`Cell` from outside, is in TEST.md, section 3.1.*

#### Table 5. Implementation modules

| Module | Responsibility | Exposes |
|---|---|---|
| `Cell` (`cell.py`) | starts the system: creates the inbox queues of the five components, starts their threads, and stops them; knows nothing of the operator or the scenario. Queues are bounded and blocking. | `Cell(context, timing, hardware config)`, which creates the queues and the components; `start()`, which starts their threads; the operator inputs (`Dispatch` to a robot's hardware), the curtain input (`CurtainBroken` to the coordinator) and the reset (`Reset` to the coordinator and to both drives, D12); `stop()`, which joins every thread and records one that does not end |
| `RobotController` (`robot_controller.py`) | one robot's controller: the state machine M1 and its own timer (D5); its state belongs to its thread | the required times `MAX_DWELL`, `MOVE_TIMEOUT`, `GRANT_LIMIT`, `ZONE_LIMIT`, `STOP_LIMIT`, `RESET_LIMIT`; `Timing`, with `Timing.SPEC` (D9); `State`; the decision function `on_input` (D4); `run`, the robot's thread |
| `Coordinator` (`coordinator.py`) | the token and the FIFO queue of waiting robots (D2); the light curtain and the emergency stop (D10); the reset, which commands the holder out of the zone before the token is free again (E2, D12); its state belongs to its thread | `State`; the decision function `on_input`; `run`, its thread |
| `RobotHardware` (`robot_hardware.py`) | fake drive and sensors of one robot: on `Move(In)`/`Move(Out)` it waits its configured travel time and then reports `InZone`/`Clear` (unless configured as stuck for that direction, S3/S9/S13/S15); entering the zone starts the job, which takes its configured work time and reports one `Done`, unless `Move(Out)` comes first, which gives up the job and cancels that `Done`; it passes a `Dispatch` on as `Job` at once and nothing else, so a further `Dispatch` while a job is running neither starts nor restarts one (entering is what schedules the single `Done`, S12); on `Stop` it halts, and only a `Reset` releases that latch, after which it answers commands again (E2, D12); the job a `Stop` interrupted is given up, not resumed, so no `Done` follows a reset | `TRAVEL`, `WORK_TIME`; `Config`, with `travel_ms`, `work_ms` and `stuck`; `run`, its thread |
| `RunContext` (`run_context.py`) | what the threads of one run share: the event log (under a lock, with the time read inside it, so the log is in time order), the clock (its start never changes, advancing cell time `speed` times faster than real time while queue waits convert back to real seconds), and the stop flag (an atomic boolean, read by every thread at least every `POLL_MS`), and what went wrong in the plumbing, which is not part of the event log; helpers for queues and threads | `now_ms`, `log`, `fail`, `failures`, `request_stop`, `stopped`, `send`, `receive`, `new_inbox`; `POLL_MS`, `QUEUE` |
| `Messages` (`messages.py`) | the shared vocabulary: every message of section 3.1 and the log entry; immutable data, no behaviour; depends on nothing | `Robot`, `Motion`; the messages (`Dispatch`, `Job`, `InZone`, `Clear`, `Done`, `Move`, `Stop`, `Request`, `Release`, `Alarm`, `Granted`, `CurtainBroken`, `Reset`, `Resume`, `StartTimer`, `StopTimer`, `Timeout`); the log entry `Entry` |

Apart from the queues and the `RunContext`, nothing is shared between threads
(D1). Each component's `run` is its thread, started by `Cell.start` and ended by
`Cell.stop`. Every message, internal ones included, is logged with its time in
the `RunContext` (D8); the robots are given their times when the cell starts
(D9).


### 3.5 Summary of design decisions

#### Table 6. Design decisions and their rationale

| # | Decision | Rationale | Serves |
|---|---|---|---|
| D1 | The controller is implemented by active objects (two robot controllers and a coordinator), each with its own thread and inbox; they share no memory and only exchange messages. | no data races; each component can be understood and reviewed alone | P1 to P4 |
| D2 | The right to be in the zone is a token held by the coordinator, with a FIFO queue of waiting robots; a robot releases it only once its *clear* sensor confirms it has left. | P1, as long as every robot follows the protocol; first come, first served bounds the wait (P2, P3) | P1, P2, P3 |
| D3 | Each robot's hardware is a component of the system, and the operator talks only to it. | the boundary is what the operator dispatches; real drivers replace the fake with no other change | P1 to P4 |
| D4 | Each component decides in a function with no I/O, threads or clock; its thread does what was decided. | the decisions can be reviewed against the state machines line by line | all |
| D5 | Each robot keeps one timer (either `MOVE_TIMEOUT` while entering/leaving, or `MAX_DWELL` while in the zone), a deadline its own thread checks; starting a timer replaces the previous one. | no timer thread, and no late timeout from an old timer | P5, P6 |
| D6 | Messages with no transition are ignored. | many arrive in normal operation because of timing (e.g. a `Job` while the robot is busy); abnormal ones can be checked in the log | P1 |
| D7 | `Stopped` and `Emergency` are latched, and keep the token. | safety before service: the zone stays blocked until the cell is reset | P1, P4, P6 |
| D8 | All messages are logged with their time, including internal ones. | the tests can check the whole system, the protocol between components included | all |
| D9 | The robots' times are parameters, given when the cell starts (`Timing`, `Config`); `RunContext(speed)` runs the cell's clock `speed` times faster than real time and converts queue waits back to real seconds, so the components work in cell time without knowing `speed`. | the tests run faster by scaling the clock in `RunContext` with `Timing.SPEC` and hardware times unchanged (and logged timestamps already in cell time); the times can still be calibrated without changing the code | P2 to P7 |
| D10 | The coordinator owns the light curtain and drives the emergency stop, because it knows which robot holds the zone (entering, in it, or leaving), and whether anybody holds it at all. | safety is decided where the shared resource lives; the stop targets exactly the robot that holds the zone, with no shared state, and a break with the zone free still blocks the next entry (T18) | P1, P4 |
| D11 | The environment trips the curtain directly into the coordinator; a fake curtain-hardware driver (as for the robots, D3) is a later refinement. | keeps the system to five components; the injection point is unambiguous for the tests | P4 |
| D12 | The reset is one operator action delivered to the coordinator, which decides what follows, and to each robot's hardware, which releases the drive latch its `Stop` set. No robot moves until the coordinator tells it to, and the token is not freed until the robot that held it reports *clear*. | the emergency is owned by the coordinator (D10), so its end is too; a latched drive is released where the latch is, in the hardware; and reusing the release protocol (T6, T12, T13) is what keeps P1 true across a reset instead of asserting it | P1, P4, P7 |
