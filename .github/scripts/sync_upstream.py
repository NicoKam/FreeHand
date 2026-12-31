"""Prepare a merge on an automation branch; never update main or resolve conflicts automatically."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess

BRANCH = "automation/sync-upstream"


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], text=True, capture_output=True, check=check)


def ancestor(older: str, newer: str) -> bool:
    return git("merge-base", "--is-ancestor", older, newer, check=False).returncode == 0


def prepare() -> bool:
    if git("status", "--porcelain").stdout.strip():
        raise RuntimeError("Refusing to sync a dirty checkout.")
    if ancestor("upstream/main", "origin/main"):
        return False
    remote = f"origin/{BRANCH}"
    if git("rev-parse", "--verify", remote, check=False).returncode == 0:
        if ancestor("origin/main", remote) and ancestor("upstream/main", remote):
            git("switch", "-C", BRANCH, remote)
            return True  # Reuse a pending PR without rewriting its merge commit each day.
    git("switch", "-C", BRANCH, "origin/main")
    result = git("merge", "--no-edit", "upstream/main", check=False)
    if result.returncode:
        conflicts = git("diff", "--name-only", "--diff-filter=U").stdout.strip()
        git("merge", "--abort", check=False)
        raise RuntimeError("Upstream merge failed; main and the remote sync branch were not changed.\n"
                           + ("Conflicting files:\n" + conflicts if conflicts else result.stderr))
    return True


def main() -> None:
    try:
        changed = prepare()
    except (RuntimeError, subprocess.CalledProcessError) as error:
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with Path(summary).open("a") as stream:
                stream.write("## Upstream sync needs attention\n\n```text\n" + str(error) + "\n```\n")
        raise
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with Path(output).open("a") as stream:
            stream.write(f"changed={str(changed).lower()}\n")
    print("Prepared upstream sync branch." if changed else "Upstream is already included in main.")


if __name__ == "__main__":
    main()
