"""Starts the system: creates the five components' inbox queues, builds them,
and starts their threads; stops them. Knows nothing of the operator or the
scenario (SPEC.md, section 3.4, Table 5).

    # Implements: D1, D3, D9, D11
"""

from __future__ import annotations

import threading

from .coordinator import Coordinator
from .messages import CurtainBroken, Job, Robot
from .robot_controller import RobotController, Timing
from .robot_hardware import Config, RobotHardware
from .run_context import RunContext

# Real seconds to wait for each thread to end after the stop flag is set.
JOIN_TIMEOUT_S = 2.0


class Cell:
    """The five components (two robot controllers, two fake robot hardwares,
    one coordinator), each with its own bounded inbox and thread (D1). Only the
    inboxes and the RunContext are shared."""

    def __init__(self, ctx: RunContext, timing: Timing, config: Config) -> None:
        self.ctx = ctx
        self.timing = timing  # D9: the robots' times, given at start
        self.config = config

        # One inbox per component; components get them here, never from each other.
        coordinator_inbox = ctx.new_inbox()
        controller_inbox = {r: ctx.new_inbox() for r in Robot}
        self._hardware_inbox = {r: ctx.new_inbox() for r in Robot}  # for Dispatch (D3)
        self._coordinator_inbox = coordinator_inbox  # for CurtainBroken (D11)

        self.coordinator = Coordinator(ctx, coordinator_inbox, controller_inbox)
        self.controllers = {
            r: RobotController(
                ctx,
                r,
                timing,
                controller_inbox[r],
                to_hardware=self._hardware_inbox[r],
                to_coordinator=coordinator_inbox,
            )
            for r in Robot
        }
        self.hardware = {
            r: RobotHardware(
                ctx,
                r,
                config,
                self._hardware_inbox[r],
                to_controller=controller_inbox[r],
            )
            for r in Robot
        }
        self.threads: list[threading.Thread] = []

    def start(self) -> None:
        """Start every component's thread."""
        targets = [("coordinator", self.coordinator.run)]
        for r in Robot:
            targets.append((f"controller-{r}", self.controllers[r].run))
            targets.append((f"hardware-{r}", self.hardware[r].run))
        self.threads = [threading.Thread(target=t, name=n, daemon=True) for n, t in targets]
        for thread in self.threads:
            thread.start()

    def dispatch(self, robot: Robot) -> None:
        """The operator dispatches a job to a robot's hardware (D3), which
        passes it on to its controller as ``Job``. Not logged (Table 4)."""
        self.ctx.send(self._hardware_inbox[robot], Job())

    def curtain_broken(self) -> None:
        """The environment breaks the light curtain (D11): send CurtainBroken to
        the coordinator, which logs it."""
        self.ctx.send(self._coordinator_inbox, CurtainBroken())

    def stop(self) -> None:
        """Set the stop flag and join every thread, each with a timeout. Raises
        if a thread did not end, so a hung thread is reported, not hidden."""
        self.ctx.request_stop()
        for thread in self.threads:
            thread.join(timeout=JOIN_TIMEOUT_S)
        alive = [t.name for t in self.threads if t.is_alive()]
        if alive:
            raise RuntimeError(f"threads did not stop within {JOIN_TIMEOUT_S} s: {alive}")
