"""Starts the system: creates the five components' inbox queues, builds them,
and starts their threads; stops them. Knows nothing of the operator or the
scenario (SPEC.md, section 3.4, Table 5).

    # Implements: D1, D9
"""

from __future__ import annotations

from .messages import CurtainBroken, Robot
from .robot_controller import Timing
from .robot_hardware import Config
from .run_context import RunContext


class Cell:
    def __init__(self, ctx: RunContext, timing: Timing, config: Config) -> None:
        self.ctx = ctx
        self.timing = timing
        self.config = config
        # TODO (test-first, S1): create one inbox per component (ctx.new_inbox),
        # build the two RobotControllers, the two RobotHardwares and the
        # Coordinator, wiring each component's "to_*" targets to the right
        # inboxes, and keep the hardware inboxes (for Dispatch) and the
        # coordinator inbox (for CurtainBroken).

    def start(self) -> None:
        """Start every component's thread."""
        raise NotImplementedError("S1 generate step: start the threads")

    def dispatch(self, robot: Robot) -> None:
        """The operator dispatches a job to a robot's hardware."""
        raise NotImplementedError

    def curtain_broken(self) -> None:
        """The environment breaks the light curtain (D11): send CurtainBroken to
        the coordinator."""
        raise NotImplementedError

    def stop(self) -> None:
        """Set the stop flag and join every thread (with a timeout)."""
        raise NotImplementedError
