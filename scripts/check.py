"""The one command that runs every check (Assignment, section 6): the tests
(unit tests and every scenario through tracecheck), the linter and the type
checker. It runs all three even when one fails, so one run shows everything,
and exits non-zero if any failed. CI runs this same command.

    python scripts/check.py
"""

from __future__ import annotations

import subprocess
import sys

CHECKS = [
    ("pytest", [sys.executable, "-m", "pytest"]),
    ("ruff", [sys.executable, "-m", "ruff", "check", "."]),
    ("mypy", [sys.executable, "-m", "mypy", "src", "tests", "scripts"]),
]


def main() -> int:
    failed = []
    for name, command in CHECKS:
        print(f"\n=== {name}: {' '.join(command[2:])}", flush=True)
        if subprocess.run(command, check=False).returncode != 0:
            failed.append(name)
    print("\n=== " + (f"FAILED: {', '.join(failed)}" if failed else "all checks passed"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
