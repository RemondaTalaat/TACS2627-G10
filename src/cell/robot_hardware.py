"""Fake drive and sensors of one robot (D3): one thread, standing for both the
driver and the physical robot. It never decides for the controller; it only
turns commands into the sensor events a real robot would produce, after a
delay.

Behaviour (SPEC.md, section 3.4, Table 5):
- ``Dispatch`` (from the operator)      -> ``Job`` to the controller
- ``Move(In)``   -> after ``travel`` ms -> ``InZone``; then start the job
- after entering -> after ``work`` ms   -> ``Done``
- ``Move(Out)``  -> after ``travel`` ms -> ``Clear``; cancel any pending ``Done``
- ``Stop``       -> halt: no further sensor events

    # Implements: D3
"""

from __future__ import annotations

from dataclasses import dataclass

from .messages import Robot
from .run_context import RunContext


@dataclass(frozen=True)
class Config:
    travel_ms: int = 1000
    work_ms: int = 500
    # stuck: reserved for the P5 fault scenario (S3), not used in version 1


class RobotHardware:
    def __init__(
        self,
        ctx: RunContext,
        robot: Robot,
        config: Config,
        inbox: "object",
        to_controller: "object",
    ) -> None:
        self.ctx = ctx
        self.robot = robot
        self.config = config
        self.inbox = inbox
        self.to_controller = to_controller

    def run(self) -> None:
        """TODO (test-first, S1): implement the fake drive. Use the run
        context's clock and a single pending-event deadline, like the
        controller (no sleeping in a decision function elsewhere, but the fake
        hardware is allowed to wait on its own thread). Translate commands to
        delayed sensor events; forward ``Dispatch`` as ``Job`` at once."""
        raise NotImplementedError("S1 generate step: implement the fake hardware")
