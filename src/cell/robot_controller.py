"""One robot's controller: the state machine M1 (SPEC.md, section 3.3) and its
own timer (D5). The decision function ``on_input`` only decides (D4): no I/O, no
threads, no clock. The thread ``run`` does what it decides.

    # Implements: J1, J2, J3, J4, A1, E1, E2, P1-P7, D4, D5, D6, T1-T9, T15, T16, T23
"""

from __future__ import annotations

import queue
from dataclasses import dataclass
from enum import Enum, auto
from typing import ClassVar

from .messages import (
    Alarm,
    Clear,
    Done,
    Granted,
    InZone,
    Job,
    Message,
    Motion,
    Move,
    Release,
    Request,
    Resume,
    Robot,
    StartTimer,
    Stop,
    StopTimer,
    Timeout,
)
from .run_context import RunContext


@dataclass(frozen=True)
class Timing:
    """The required times of SPEC.md, section 2.2, in cell (real-system) ms."""

    max_dwell: int  # P5
    stop_limit: int  # P4
    grant_limit: int  # P2: request -> Granted
    zone_limit: int  # P3: request -> InZone (end to end)
    move_timeout: int  # P6: Move -> InZone / Clear
    reset_limit: int  # P7: Reset -> the zone available again

    SPEC: ClassVar[Timing]  # the required times of SPEC.md, section 2.2 (D9)


# The required times of SPEC.md, section 2.2, as the named constants Table 5
# says this module exposes. Timing.SPEC is built from them (D9), so a time is
# written once and the tests can refer to it by its name in the specification.
MAX_DWELL = 5000  # P5: the longest a robot may stay in the zone
STOP_LIMIT = 1000  # P4: broken curtain -> stop command
GRANT_LIMIT = 9000  # P2: Request -> Granted
ZONE_LIMIT = 11000  # P3: Request -> InZone
MOVE_TIMEOUT = 2000  # P6: Move -> InZone / Clear
RESET_LIMIT = 2000  # P7: Reset -> the zone available again (the holder's exit)

Timing.SPEC = Timing(
    max_dwell=MAX_DWELL,
    stop_limit=STOP_LIMIT,
    grant_limit=GRANT_LIMIT,
    zone_limit=ZONE_LIMIT,
    move_timeout=MOVE_TIMEOUT,
    reset_limit=RESET_LIMIT,
)


class State(Enum):
    IDLE = auto()
    WAITING = auto()
    ENTERING = auto()
    IN_ZONE = auto()
    LEAVING = auto()
    STOPPED = auto()  # latched (D7)


def on_input(
    state: State, msg: Message, robot: Robot, timing: Timing
) -> tuple[State, list[Message]]:
    """The decision function for M1. Returns the next state and the messages to
    send, in order. Every message with no transition is ignored (D6); STOPPED is
    latched until a Resume tells the robot to leave (T23, D7). Review this
    against Figure 4 (SPEC.md), transition by transition.

        # Implements: P6, P7, T15, T16, T23
        # Verifies against: M1 (SPEC.md, section 3.3)
    """
    match state, msg:
        case State.IDLE, Job():  # T1
            return State.WAITING, [Request(robot)]
        case State.WAITING, Granted():  # T2
            return State.ENTERING, [Move(Motion.IN), StartTimer(timing.move_timeout)]
        case State.ENTERING, InZone():  # T3 (replaces move-in timer per D5)
            return State.IN_ZONE, [StartTimer(timing.max_dwell)]
        case State.IN_ZONE, Done():  # T4
            return State.LEAVING, [StopTimer(), Move(Motion.OUT), StartTimer(timing.move_timeout)]
        case State.IN_ZONE, Timeout():  # T5 (auto-leave at MAX_DWELL)
            return State.LEAVING, [Move(Motion.OUT), StartTimer(timing.move_timeout)]
        case State.LEAVING, Clear():  # T6
            return State.IDLE, [StopTimer(), Release(robot)]
        case State.IN_ZONE, Stop():  # T7 (emergency in the zone; dwell timer running)
            return State.STOPPED, [Stop(), StopTimer()]
        case State.ENTERING, Stop():  # T8 (emergency while entering; move timer running)
            return State.STOPPED, [Stop(), StopTimer()]
        case State.LEAVING, Stop():  # T9 (emergency while leaving; move timer running)
            return State.STOPPED, [Stop(), StopTimer()]
        case State.ENTERING, Timeout():  # T15 (P6: move-in timeout)
            return State.STOPPED, [Stop(), Alarm(robot)]
        case State.LEAVING, Timeout():  # T16 (P6: move-out timeout)
            return State.STOPPED, [Stop(), Alarm(robot)]
        case State.STOPPED, Resume():  # T23 (E2: the cell is reset, so leave the zone)
            return State.LEAVING, [Move(Motion.OUT), StartTimer(timing.move_timeout)]
        case _:  # ignored (D6); STOPPED is left only by T23 (D7)
            return state, []


class RobotController:
    """The active object: its thread owns ``state`` and the timer deadline;
    nothing else touches them (D1)."""

    def __init__(
        self,
        ctx: RunContext,
        robot: Robot,
        timing: Timing,
        inbox: queue.Queue[Message],
        to_hardware: queue.Queue[Message],
        to_coordinator: queue.Queue[Message],
    ) -> None:
        self.ctx = ctx
        self.robot = robot
        self.timing = timing
        self.inbox = inbox
        self.to_hardware = to_hardware
        self.to_coordinator = to_coordinator
        self.state = State.IDLE

    def run(self) -> None:
        """Receive, decide, act, until the stop flag is set. One deadline, held
        by this thread (D5): the loop waits on the inbox for at most the time
        left before the timer fires, and when nothing arrives by then it feeds
        itself a ``Timeout``."""
        deadline: int | None = None  # cell-time ms when the timer fires, or None
        while not self.ctx.stopped():
            left = None if deadline is None else max(0, deadline - self.ctx.now_ms())
            msg = self.ctx.receive(self.inbox, left)
            if msg is None:
                # nothing arrived: either the timer fired, or it was just a
                # stop-flag poll (the deadline is still in the future).
                if deadline is not None and self.ctx.now_ms() >= deadline:
                    msg, deadline = Timeout(), None
                else:
                    continue
            # Log what we received. Messages from the hardware (and our own
            # Timeout) are logged here as In(...); the coordinator logs the
            # Granted/Stop it sends us (Table 4), so we do not log those.
            if isinstance(msg, Job | InZone | Clear | Done | Timeout):
                self.ctx.inp(self.robot, msg)
            self.state, actions = on_input(self.state, msg, self.robot, self.timing)
            for action in actions:
                deadline = self._do(action, deadline)

    def _do(self, action: Message, deadline: int | None) -> int | None:
        """Carry out one decided action, log it as Out(...), and return the
        (possibly changed) timer deadline."""
        match action:
            case StartTimer(ms):
                # log before arming, so an `after` bound never sees an early timer
                self.ctx.out(self.robot, action)
                return self.ctx.now_ms() + ms
            case StopTimer():
                self.ctx.out(self.robot, action)
                return None
            case Move() | Stop():
                self.ctx.out(self.robot, action)
                self.ctx.send(self.to_hardware, action)
            case Request() | Release() | Alarm():
                self.ctx.out(self.robot, action)
                self.ctx.send(self.to_coordinator, action)
        return deadline
