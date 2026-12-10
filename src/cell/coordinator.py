"""The coordinator: the token for the zone and the FIFO queue of waiting robots
(D2), plus the light curtain and the emergency stop (D10). The state machine M2
(SPEC.md, section 3.3). ``on_input`` only decides (D4); ``run`` is the thread.

    # Implements: J4, P1, P2, P3, P4, P6, P7, D2, D4, D6, D7, D10, D12, T10-T14, T17-T22
"""

from __future__ import annotations

import queue
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import ClassVar

from .messages import (
    Alarm,
    CurtainBroken,
    Granted,
    Message,
    Release,
    Request,
    Reset,
    Resume,
    Robot,
    Stop,
)
from .run_context import RunContext


class Kind(Enum):
    FREE = auto()
    HELD = auto()
    EMERGENCY = auto()  # left only by a Reset (T19-T21, D7)


@dataclass(frozen=True)
class State:
    kind: Kind
    holder: Robot | None = None
    queue: tuple[Robot, ...] = field(default=())

    FREE: ClassVar[State]  # the token, held by nobody


State.FREE = State(Kind.FREE)


def on_input(state: State, msg: Message) -> tuple[State, list[Message]]:
    """The decision function for M2. A request from the holder or a queued
    robot, a release or alarm from a non-holder, and an alarm while free are
    ignored; a curtain break is not, free or held (T14, T18). In EMERGENCY a
    Request is queued so the robot that made it is served once the cell is back
    (T22), a Reset leaves it (T19-T21), and everything else is ignored. Review
    against Figure 5 (SPEC.md).

        # Implements: P4, P6, P7, T17, T18, T19-T22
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
            return State.FREE, []  # T12
        case Kind.HELD, CurtainBroken():  # T14
            return (
                State(Kind.EMERGENCY, holder=state.holder, queue=state.queue),
                [Stop(robot=state.holder)],
            )
        case Kind.FREE, CurtainBroken():  # T18 (P4: the beam is broken, zone free)
            # Nobody holds the zone, so there is nothing to stop; latching
            # EMERGENCY is what keeps the next Request from ever being granted,
            # so no robot is driven in beside the person who broke the beam.
            return State(Kind.EMERGENCY), []
        case Kind.HELD, Alarm(d) if d == state.holder:  # T17 (P6: move-timeout emergency)
            return State(Kind.EMERGENCY, holder=state.holder, queue=state.queue), []
        case Kind.EMERGENCY, Reset() if state.holder is not None:  # T19 (E2)
            # The token stays with the holder: it is told to leave, and only its
            # own Clear releases the zone (T6, then T12 or T13). That is what
            # keeps P1 true across a reset instead of asserting it.
            return State(Kind.HELD, state.holder, state.queue), [Resume(state.holder)]
        case Kind.EMERGENCY, Reset():  # T20 / T21 (E2: nobody to clear)
            if state.queue:  # T21
                nxt, *rest = state.queue
                return State(Kind.HELD, nxt, tuple(rest)), [Granted(nxt)]
            return State.FREE, []  # T20
        case Kind.EMERGENCY, Request(d) if d != state.holder and d not in state.queue:  # T22
            # Queued, not lost: otherwise the robot waits in WAITING for ever,
            # since nothing would ever grant it the zone (E2).
            return State(Kind.EMERGENCY, state.holder, state.queue + (d,)), []
        case _:  # ignored (D6); EMERGENCY is left only by a Reset (D7)
            return state, []


class Coordinator:
    """The active object: its thread owns the token and the queue; nothing else
    touches them (D1)."""

    def __init__(
        self,
        ctx: RunContext,
        inbox: queue.Queue[Message],
        to_controller: dict[Robot, queue.Queue[Message]],
    ) -> None:
        self.ctx = ctx
        self.inbox = inbox
        self.to_controller = to_controller
        self.state = State.FREE

    def run(self) -> None:
        """Receive, decide, act, until the stop flag is set. No timer, so it
        waits a poll interval at a time. It logs the curtain and the reset it
        receives as LockIn; the Request/Release it receives are logged by the
        sending controller (Table 4), so not here."""
        while not self.ctx.stopped():
            msg = self.ctx.receive(self.inbox, None)
            if msg is None:
                continue
            if isinstance(msg, CurtainBroken | Reset):
                self.ctx.lock_in(msg)
            self.state, actions = on_input(self.state, msg)
            for action in actions:
                # every action is a Granted, Stop or Resume naming a robot: log
                # it as LockOut and route it to that robot's controller.
                self.ctx.lock_out(action)
                target = action.robot if isinstance(action, Granted | Stop | Resume) else None
                if target is None:
                    # an `assert` would vanish under `python -O`, and this is the
                    # routing invariant of M2: every output names a robot.
                    raise TypeError(f"not a Granted, Stop or Resume naming a robot: {action!r}")
                self.ctx.send(self.to_controller[target], action)
