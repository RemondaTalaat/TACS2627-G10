"""One robot's controller: the state machine M1 (SPEC.md, section 3.3) and its
own timer (D5). The decision function ``on_input`` only decides (D4): no I/O, no
threads, no clock. The thread ``run`` does what it decides.

    # Implements: J1, J2, J3, A1, E1, P1, P2, P3, P4, T1-T7
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto

from .messages import (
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

    max_dwell: int  # P4
    stop_limit: int  # P3
    grant_limit: int  # P2
    move_timeout: int  # P5 (reserved; not used in version 1)


Timing.SPEC = Timing(max_dwell=5000, stop_limit=1000, grant_limit=11000, move_timeout=2000)  # type: ignore[attr-defined]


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
    latched (D7). Review this against Figure 5 (SPEC.md), transition by
    transition.

        # Verifies against: M1 (SPEC.md, section 3.3)
    """
    match state, msg:
        case State.IDLE, Job():  # T1
            return State.WAITING, [Request(robot)]
        case State.WAITING, Granted():  # T2
            return State.ENTERING, [Move(Motion.IN)]
        case State.ENTERING, InZone():  # T3
            return State.IN_ZONE, [StartTimer(timing.max_dwell)]
        case State.IN_ZONE, Done():  # T4
            return State.LEAVING, [StopTimer(), Move(Motion.OUT)]
        case State.IN_ZONE, Timeout():  # T5 (auto-leave at MAX_DWELL)
            return State.LEAVING, [Move(Motion.OUT)]
        case State.LEAVING, Clear():  # T6
            return State.IDLE, [Release(robot)]
        case State.IN_ZONE, Stop():  # T7 (emergency; from the coordinator)
            return State.STOPPED, [Stop(), StopTimer()]
        case _:  # ignored (D6); STOPPED is latched (D7)
            return state, []


# -------------------------------------------------------------------------
# NOTE: the thread below is minimum test infrastructure, to be completed and
# driven green by the S1 test (TEST.md, section 2) in the first generate step.
# The decision function above is complete and should be reviewed first.
# -------------------------------------------------------------------------
class RobotController:
    def __init__(
        self,
        ctx: RunContext,
        robot: Robot,
        timing: Timing,
        inbox: "object",
        to_hardware: "object",
        to_coordinator: "object",
    ) -> None:
        self.ctx = ctx
        self.robot = robot
        self.timing = timing
        self.inbox = inbox
        self.to_hardware = to_hardware
        self.to_coordinator = to_coordinator
        self.state = State.IDLE

    def run(self) -> None:
        """Receive, decide (``on_input``), act. One deadline, checked by this
        thread (D5): blocks on the inbox for at most the time left, and treats a
        timeout as a ``Timeout`` message. TODO (test-first, S1): wire the inbox
        receive, the routing of actions to ``to_hardware`` / ``to_coordinator`` /
        the timer, and the logging (``In`` for hardware messages and ``Timeout``;
        the coordinator's ``Granted`` / ``Stop`` are logged by the coordinator,
        not here). See SPEC.md, section 3.4, and run_context.receive."""
        raise NotImplementedError("S1 generate step: implement the run loop")
