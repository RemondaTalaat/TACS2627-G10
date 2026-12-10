"""Starts the system: creates the five components' inbox queues, builds them,
and starts their threads; stops them. Knows nothing of the operator or the
scenario (SPEC.md, section 3.4, Table 5).

    # Implements: D1, D3, D9, D11, D12
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Mapping

from .coordinator import Coordinator
from .messages import CurtainBroken, Dispatch, Reset, Robot
from .robot_controller import RobotController, Timing
from .robot_hardware import Config, RobotHardware
from .run_context import RunContext

JOIN_SECONDS = 2.0  # real seconds to wait for a thread to notice the stop flag


class Cell:
    """The five active objects of one run and the links between them. The links
    are the inboxes: a component is given the inboxes it sends to, and never
    gets a queue from another component (D1)."""

    def __init__(
        self, ctx: RunContext, timing: Timing, config: Config | Mapping[Robot, Config]
    ) -> None:
        self.ctx = ctx
        self.timing = timing
        self.config = config
        configs = {robot: config for robot in Robot} if isinstance(config, Config) else config
        # One bounded, blocking inbox per component (RunContext.QUEUE).
        self._to_hardware = {robot: ctx.new_inbox() for robot in Robot}
        self._to_controller = {robot: ctx.new_inbox() for robot in Robot}
        self._to_coordinator = ctx.new_inbox()
        self._coordinator = Coordinator(ctx, self._to_coordinator, self._to_controller)
        self._controllers = {
            robot: RobotController(
                ctx,
                robot,
                timing,
                self._to_controller[robot],
                self._to_hardware[robot],
                self._to_coordinator,
            )
            for robot in Robot
        }
        self._hardware = {
            robot: RobotHardware(
                ctx, robot, configs[robot], self._to_hardware[robot], self._to_controller[robot]
            )
            for robot in Robot
        }
        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        """Start every component's thread, one per active object (D1)."""
        threads: list[tuple[str, Callable[[], None]]] = [
            ("coordinator", self._coordinator.run)
        ]
        for robot in Robot:
            threads.append((f"controller-{robot}", self._controllers[robot].run))
            threads.append((f"hardware-{robot}", self._hardware[robot].run))
        # daemon threads: a thread that somehow outlives its join cannot keep
        # the process alive, so a run always ends.
        self._threads = [
            threading.Thread(target=target, name=name, daemon=True) for name, target in threads
        ]
        for thread in self._threads:
            thread.start()

    def dispatch(self, robot: Robot) -> None:
        """The operator dispatches a job to a robot's hardware (D3)."""
        self.ctx.send(self._to_hardware[robot], Dispatch())

    def curtain_broken(self) -> None:
        """The environment breaks the light curtain (D11): send CurtainBroken to
        the coordinator."""
        self.ctx.send(self._to_coordinator, CurtainBroken())

    def reset(self) -> None:
        """The operator resets the cell after an emergency (E2, D12).

        The drives are released first, then the coordinator is told. That order
        is not a nicety: the coordinator answers a reset by sending ``Resume``
        to the holder, whose controller answers with ``Move(Out)``, so the
        earliest that ``Move`` can reach a drive's inbox is two hops after the
        reset was delivered to it. Putting ``Reset`` on the drive's inbox first
        therefore guarantees, by FIFO alone, that the latch is released before
        the move arrives -- no timing assumption needed.
        """
        for robot in Robot:
            self.ctx.send(self._to_hardware[robot], Reset())
        self.ctx.send(self._to_coordinator, Reset())

    def stop(self) -> None:
        """Set the stop flag and join every thread. Every join is bounded, so a
        thread that is stuck cannot hang the run; each component checks the flag
        at least every RunContext.POLL_MS. A thread still running after its join
        is recorded as a failure of the run: a join that times out returns
        exactly as a clean one does, so without this check a component that hung
        would leave no trace and the run would look normal."""
        self.ctx.request_stop()
        for thread in self._threads:
            thread.join(timeout=JOIN_SECONDS)
            if thread.is_alive():
                self.ctx.fail(f"thread {thread.name} did not stop within {JOIN_SECONDS} s")
        self._threads = []
