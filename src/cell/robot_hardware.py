"""Fake drive and sensors of one robot (D3): one thread, standing for both the
driver and the physical robot. It never decides for the controller; it only
turns commands into the sensor events a real robot would produce, after a
delay.

Behaviour (SPEC.md, section 3.4, Table 5; TEST.md, section 3.2):
- ``Dispatch`` (from the operator)      -> ``Job`` to the controller
- ``Move(In)``   -> after ``travel`` ms -> ``InZone``; then start the job
- after entering -> after ``work`` ms   -> ``Done``
- ``Move(Out)``  -> after ``travel`` ms -> ``Clear``; cancel any pending ``Done``
- ``Stop``       -> halt: no further sensor events
- ``Reset``      -> release that halt: the drive answers commands again (E2, D12)

It logs nothing: its messages are logged by the controller at the other end
(messages.py, the logging rule).

    # Implements: D3, D12
"""

from __future__ import annotations

import queue
from dataclasses import dataclass

from .messages import (
    Clear,
    Dispatch,
    Done,
    InZone,
    Job,
    Message,
    Motion,
    Move,
    Reset,
    Robot,
    Stop,
)
from .run_context import RunContext

TRAVEL = 1000  # TEST.md, Table 7: a move takes this long unless a scenario says otherwise
WORK_TIME = 500  # TEST.md, Table 7: a job in the zone takes this long, likewise


@dataclass(frozen=True)
class Config:
    travel_ms: int = TRAVEL
    work_ms: int = WORK_TIME
    stuck: Motion | None = None  # S3 / S9: withhold confirmation for this direction (P6)


class RobotHardware:
    def __init__(
        self,
        ctx: RunContext,
        robot: Robot,
        config: Config,
        inbox: queue.Queue[Message],
        to_controller: queue.Queue[Message],
    ) -> None:
        self.ctx = ctx
        self.robot = robot
        self.config = config
        self.inbox = inbox
        self.to_controller = to_controller

    def run(self) -> None:
        """Receive a command, act, until the stop flag is set. One pending
        sensor event with its deadline, held by this thread, as the controller
        holds its timer (D5): the loop waits on the inbox for at most the time
        left before the event is due, and reports it when nothing arrives by
        then. A new command replaces the pending event, which is how a
        ``Move(Out)`` cancels the job's ``Done`` and a ``Stop`` cancels
        everything."""
        pending: Message | None = None  # the sensor event still to report
        deadline: int | None = None  # cell-time ms at which it is due
        halted = False  # a stopped drive reports nothing more (D7)
        while not self.ctx.stopped():
            left = None if deadline is None else max(0, deadline - self.ctx.now_ms())
            command = self.ctx.receive(self.inbox, left)
            if command is None:
                # nothing arrived: either the pending event is due, or it was
                # just a stop-flag poll (the deadline is still in the future).
                if deadline is not None and self.ctx.now_ms() >= deadline:
                    pending, deadline = self._report(pending)
                continue
            if isinstance(command, Reset):
                # E2, D12: a Stop latches the drive and only the operator's reset
                # releases it. Handled before the `halted` guard below, which is
                # what a latched drive would otherwise drop it on.
                halted, pending, deadline = False, None, None
                continue
            if halted:
                continue
            match command:
                case Dispatch():  # passed on at once, as a field bus would
                    self.ctx.send(self.to_controller, Job())
                case Move(motion):  # Move(Out) gives up the job: any pending Done goes
                    if self.config.stuck == motion:
                        pending, deadline = None, None
                    else:
                        event: Message = InZone() if motion is Motion.IN else Clear()
                        pending, deadline = event, self.ctx.now_ms() + self.config.travel_ms
                case Stop():
                    halted, pending, deadline = True, None, None
                case _:  # no other message reaches a drive
                    pass

    def _report(self, pending: Message | None) -> tuple[Message | None, int | None]:
        """Report the sensor event that is due, and return the event that
        follows it with its deadline: entering the zone starts the job, whose
        ``Done`` comes ``work`` ms later; nothing follows the rest."""
        if pending is None:
            return None, None
        self.ctx.send(self.to_controller, pending)
        if isinstance(pending, InZone):
            return Done(), self.ctx.now_ms() + self.config.work_ms
        return None, None
