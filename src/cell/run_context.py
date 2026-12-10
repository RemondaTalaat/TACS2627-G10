"""What the threads of one run share: the event log, the clock and the stop
flag, with helpers for the bounded inbox queues (SPEC.md, section 3.4, D8, D9).

Nothing else is shared between components (D1). The log is under a lock, with
the time read inside it, so entries are in time order. The clock runs ``speed``
times faster than real time: ``now_ms`` reports the cell's own time (real
elapsed x speed), so the components and the log work entirely in cell time and
never divide by speed themselves; only the real waits on the queues are
converted back, here.

    # Implements: D1, D8, D9 (bounded inboxes and nothing else shared; every
    #              message logged with its time, in time order; the scaled clock)
"""

from __future__ import annotations

import queue
import threading
import time

from .messages import Entry, Message, Robot, core, lock_core

QUEUE = 16  # inbox capacity: bounded and blocking (D1, no unbounded queues)
POLL_MS = 500  # cell time between stop-flag checks while a thread waits


class RunContext:
    def __init__(self, speed: int) -> None:
        if 1000 % speed:
            raise ValueError("speed must divide 1000")
        self._speed = speed
        self._start = time.monotonic()
        self._log: list[Entry] = []
        self._failures: list[str] = []
        self._lock = threading.Lock()
        self._stop = threading.Event()

    # --- clock -----------------------------------------------------------
    def now_ms(self) -> int:
        """Cell time since start, in ms (real elapsed x speed)."""
        return round((time.monotonic() - self._start) * 1000 * self._speed)

    def _real_seconds(self, cell_ms: int) -> float:
        """Real seconds to wait for a cell-time duration."""
        return max(0.0, cell_ms / (1000 * self._speed))

    # --- event log (D8) --------------------------------------------------
    def _append(self, text: str) -> None:
        with self._lock:
            self._log.append(Entry(self.now_ms(), text))

    def inp(self, robot: Robot, msg: Message) -> None:
        """A controller logs a message received from its hardware."""
        self._append(f"In({robot}, {core(msg)})")

    def out(self, robot: Robot, msg: Message) -> None:
        """A controller logs a message it sends (to its hardware, the
        coordinator, or its own timer)."""
        self._append(f"Out({robot}, {core(msg)})")

    def lock_in(self, msg: Message) -> None:
        """The coordinator logs a message it receives from the environment."""
        self._append(f"LockIn({lock_core(msg)})")

    def lock_out(self, msg: Message) -> None:
        """The coordinator logs a message it sends to a controller."""
        self._append(f"LockOut({lock_core(msg)})")

    def log(self) -> list[Entry]:
        with self._lock:
            return list(self._log)

    # --- queues and threads ---------------------------------------------
    def new_inbox(self) -> queue.Queue[Message]:
        return queue.Queue(maxsize=QUEUE)

    def send(self, inbox: queue.Queue[Message], msg: Message) -> None:
        """Put a message on a component's inbox, blocking while it is full (it
        should not be, in these scenarios). Never drops a message silently: an
        inbox that stays full is a failure of the whole run, not of one message,
        because letting ``queue.Full`` out of here would end the sending
        component's thread and remove it from the system unnoticed -- every
        later scenario message would then simply be missing from the log. So it
        is recorded and the run is stopped (D1: the queues are bounded so that
        back pressure is visible)."""
        try:
            inbox.put(msg, timeout=self._real_seconds(POLL_MS) * 4)
        except queue.Full:
            self.fail(f"inbox full, {msg!r} not delivered")

    def receive(self, inbox: queue.Queue[Message], within_ms: int | None) -> Message | None:
        """Wait for one message, at most ``within_ms`` of cell time (or just a
        poll interval when ``within_ms`` is None). Returns the message, or None
        if nothing arrived in that time. The caller decides whether a None means
        a timer fired or just a stop-flag poll (see RobotController.run)."""
        wait = POLL_MS if within_ms is None else min(POLL_MS, within_ms)
        try:
            return inbox.get(timeout=self._real_seconds(wait))
        except queue.Empty:
            return None

    # --- failures --------------------------------------------------------
    def fail(self, what: str) -> None:
        """Record something that went wrong in the plumbing, with its time, and
        stop the run. Not a message and not part of the event log (D8): the
        tests read it beside the log, and a run that records one fails."""
        with self._lock:
            self._failures.append(f"{self.now_ms()} ms: {what}")
        self.request_stop()

    def failures(self) -> list[str]:
        with self._lock:
            return list(self._failures)

    # --- stop flag -------------------------------------------------------
    def request_stop(self) -> None:
        self._stop.set()

    def stopped(self) -> bool:
        return self._stop.is_set()
