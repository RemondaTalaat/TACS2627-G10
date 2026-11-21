"""The coordinator: the token for the zone and the FIFO queue of waiting robots
(D2), plus the light curtain and the emergency stop (D10). The state machine M2
(SPEC.md, section 3.3). ``on_input`` only decides (D4).

    # Implements: P1, P2, P3, T10-T14
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto

from .messages import (
    CurtainBroken,
    Granted,
    Message,
    Release,
    Request,
    Robot,
    Stop,
)
from .run_context import RunContext


class Kind(Enum):
    FREE = auto()
    HELD = auto()
    EMERGENCY = auto()  # latched (D7)


@dataclass(frozen=True)
class State:
    kind: Kind
    holder: Robot | None = None
    queue: tuple[Robot, ...] = field(default=())


State.FREE = State(Kind.FREE)  # type: ignore[attr-defined]


def on_input(state: State, msg: Message) -> tuple[State, list[Message]]:
    """The decision function for M2. A request from the holder or a queued
    robot, a release from a non-holder, and a curtain break while free are all
    ignored; once in EMERGENCY every message is ignored (the zone stays blocked
    until reset, out of scope). Review against Figure 6 (SPEC.md).

        # Verifies against: M2 (SPEC.md, section 3.3)
    """
    match state.kind, msg:
        case Kind.FREE, Request(d):  # T10
            return State(Kind.HELD, holder=d, queue=()), [Granted(d)]
        case Kind.HELD, Request(d) if d != state.holder and d not in state.queue:  # T11
            return State(Kind.HELD, state.holder, state.queue + (d,)), []
        case Kind.HELD, Release(d) if d == state.holder:
            if state.queue:  # T13
                nxt, *rest = state.queue
                return State(Kind.HELD, nxt, tuple(rest)), [Granted(nxt)]
            return State(Kind.FREE), []  # T12
        case Kind.HELD, CurtainBroken():  # T14
            return (
                State(Kind.EMERGENCY, holder=state.holder, queue=state.queue),
                [Stop(robot=state.holder)],
            )
        case _:  # ignored (D6); EMERGENCY is latched (D7)
            return state, []


# -------------------------------------------------------------------------
# Thread: minimum test infrastructure, to be completed with the S1 test.
# -------------------------------------------------------------------------
class Coordinator:
    def __init__(
        self,
        ctx: RunContext,
        inbox: "object",
        to_controller: "dict[Robot, object]",
    ) -> None:
        self.ctx = ctx
        self.inbox = inbox
        self.to_controller = to_controller
        self.state = State(Kind.FREE)

    def run(self) -> None:
        """Receive, decide (``on_input``), act. The coordinator has no timer, so
        it blocks on its inbox a poll interval at a time and checks the stop
        flag. TODO (test-first, S1): wire the receive, send each action
        (``Granted`` / ``Stop``) to the right controller, and log it as
        ``LockOut`` (received ``CurtainBroken`` is logged ``LockIn``; a received
        ``Request`` / ``Release`` is logged by the sending controller, not
        here). See SPEC.md, section 3.4."""
        raise NotImplementedError("S1 generate step: implement the run loop")
