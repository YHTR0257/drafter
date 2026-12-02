"""Best-effort fast-forward pull at agent startup; failures never block a session."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path


def pull_latest(root: Path) -> None:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env.setdefault("GIT_SSH_COMMAND", "ssh -oBatchMode=yes -oConnectTimeout=5")
    try:
        subprocess.run(
            ["git", "pull", "--ff-only", "--no-rebase", "--no-autostash"],
            cwd=root,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass


if __name__ == "__main__":
    pull_latest(Path(__file__).resolve().parents[2])
