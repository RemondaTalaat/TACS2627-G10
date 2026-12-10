"""The shared vocabulary of the cell: the messages the components exchange, and
how each appears in the event log. Immutable data, no behaviour; depends on
nothing (SPEC.md, section 3.1, Table 4).

Logging rule (so actual logs match the expected logs):
- A message is logged exactly once, by the real component (controller or
  coordinator) involved; the fake hardware and the environment do not log.
- Between a controller and the coordinator (both real), the SENDER logs it:
  the controller as ``Out(A, Request)``, the coordinator as
  ``LockOut(Granted(A))``.
- Between a controller and its hardware, the controller logs it: received from
  hardware as ``In(A, Job)``, sent to hardware as ``Out(A, Move(In))``.
- The curtain, sent by the environment to the coordinator, is logged by the
  coordinator as received: ``LockIn(CurtainBroken)``.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Robot(Enum):
    A = "A"
    B = "B"

    def __str__(self) -> str:
        return self.value


class Motion(Enum):
    IN = "In"
    OUT = "Out"

    def __str__(self) -> str:
        return self.value


# --- environment -> robot hardware ---------------------------------------
@dataclass(frozen=True)
class Dispatch:
    """The operator dispatches a job to a robot. Not logged (Table 4): the
    hardware passes it on to the controller as ``Job``, which is."""


# --- robot hardware -> its controller ------------------------------------
@dataclass(frozen=True)
class Job:
    """A dispatched job, passed on by the hardware."""


@dataclass(frozen=True)
class InZone:
    """The drive's sensor: the robot is fully in the zone."""


@dataclass(frozen=True)
class Clear:
    """The drive's sensor: the robot is fully out of the zone."""


@dataclass(frozen=True)
class Done:
    """The work-done signal: the job in the zone is finished."""


# --- a controller -> its hardware ----------------------------------------
@dataclass(frozen=True)
class Move:
    """Start driving the robot into or out of the zone."""

    motion: Motion


@dataclass(frozen=True)
class Stop:
    """Stop a drive at once. Carries a robot only when the coordinator sends it
    to a controller (logged ``Stop(A)``); the controller forwards it to its
    hardware with no robot (logged ``Stop``)."""

    robot: Robot | None = None


# --- controller <-> coordinator ------------------------------------------
@dataclass(frozen=True)
class Request:
    """Ask the coordinator for the zone."""

    robot: Robot


@dataclass(frozen=True)
class Release:
    """Give the zone back to the coordinator."""

    robot: Robot


@dataclass(frozen=True)
class Alarm:
    """A move was not confirmed within MOVE_TIMEOUT; the robot has stopped
    and keeps the zone."""

    robot: Robot


@dataclass(frozen=True)
class Granted:
    """The coordinator grants the zone to a robot."""

    robot: Robot


# --- environment -> coordinator ------------------------------------------
@dataclass(frozen=True)
class CurtainBroken:
    """The light curtain was broken (D11)."""


# --- environment -> coordinator, and -> each robot's hardware ------------
@dataclass(frozen=True)
class Reset:
    """The operator resets the cell after an emergency (E2, D12). The
    coordinator decides what follows; each robot's hardware releases the drive
    latch its ``Stop`` set."""


# --- coordinator -> a controller -----------------------------------------
@dataclass(frozen=True)
class Resume:
    """The cell is reset and this robot still holds the zone: leave it."""

    robot: Robot


# --- a controller's own timer (self-messages) ----------------------------
@dataclass(frozen=True)
class StartTimer:
    """Set the timer to ``ms`` from now, replacing any running one."""

    ms: int


@dataclass(frozen=True)
class StopTimer:
    """Stop the running timer."""


@dataclass(frozen=True)
class Timeout:
    """The timer has run out."""


Message = (
    Dispatch
    | Job
    | InZone
    | Clear
    | Done
    | Move
    | Stop
    | Request
    | Release
    | Alarm
    | Granted
    | CurtainBroken
    | Reset
    | Resume
    | StartTimer
    | StopTimer
    | Timeout
)


def core(msg: Message) -> str:
    """How a message reads inside a controller's log entry ``In(A, ...)`` /
    ``Out(A, ...)``: the robot is the entry's first field, so it is not repeated
    here."""
    match msg:
        case Job():
            return "Job"
        case InZone():
            return "InZone"
        case Clear():
            return "Clear"
        case Done():
            return "Done"
        case Move(motion):
            return f"Move({motion})"
        case Stop():
            return "Stop"
        case Request():
            return "Request"
        case Release():
            return "Release"
        case Alarm():
            return "Alarm"
        case StartTimer(ms):
            return f"StartTimer({ms})"
        case StopTimer():
            return "StopTimer"
        case Timeout():
            return "Timeout"
        case _:
            raise ValueError(f"not a controller-logged message: {msg!r}")


def lock_core(msg: Message) -> str:
    """How a message reads inside a coordinator's log entry ``LockIn(...)`` /
    ``LockOut(...)``: a granted/stop target carries its robot inside."""
    match msg:
        case Granted(robot):
            return f"Granted({robot})"
        case Resume(robot):
            return f"Resume({robot})"
        case Reset():
            return "Reset"
        case Stop(robot) if robot is not None:
            return f"Stop({robot})"
        case CurtainBroken():
            return "CurtainBroken"
        case _:
            raise ValueError(f"not a coordinator-logged message: {msg!r}")


@dataclass(frozen=True)
class Entry:
    """One line of the event log: the time in ms (in the cell's own clock) and
    the message text, exactly as ``tracecheck`` compares it."""

    time_ms: int
    text: str
