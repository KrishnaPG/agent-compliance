"""b9: the builder's clone and the program's commit of its change.

OSS and host used, nothing else: ``git clone --shared`` (objects stay in the source and are
immutable; refs are the clone's own). The builder runs as the operator, with no sandbox (decision
0002, superseded 2026-12-07 by its option O4): measurement integrity comes from structure, not from
the builder's isolation. The program commits the build; the measurer lays the plan commit's
protected paths over it and reports a change to them as tampering; main's entry check runs again.
The SG-01 hook refuses a file-tool edit of a protected acceptance test while the builder works.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

PROGRAM = "bh"  # the program's git identity: the builder never commits

def _git(cwd: Path, *args: str, env: dict[str, str] | None = None) -> str:
    p = subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True, env={**os.environ, **(env or {})}
    )
    if p.returncode:
        raise RuntimeError(f"git {args[0]} failed in {cwd}: {p.stderr.strip()[:200]}")
    return p.stdout.strip()


def make_clone(root: Path, clone: Path, base: str, plan_ref: str = "") -> None:
    """A clone at the base commit the program recorded: no remote is left to fetch from, and
    nothing the builder does to its refs reaches the source's. The base commit holds the packet of
    every item planned so far; the clone checks out none of them (git sparse-checkout), so the one
    packet in it is the one ``register`` puts there, the packet the hooks deliver and scope by.
    ``shared`` false (a runner's builder account, decision 0002): a full clone, group-writable, with no
    alternates into the source's ``.git``, which the builder account cannot read."""
    from bhpacket import PACKETS_DIR

    if clone.exists():
        return
    _git(root, "clone", "-q", "--shared", "--no-checkout", str(root), str(clone))
    _git(clone, "remote", "remove", "origin")
    _git(clone, "sparse-checkout", "set", "--no-cone", "/*", f"!/{PACKETS_DIR}/")
    if plan_ref:  # the builder is handed the item's branch, checked out at its plan commit
        _git(clone, "checkout", "-q", "-B", plan_ref.removeprefix("refs/heads/"), base)
    else:
        _git(clone, "checkout", "-q", "--detach", base)


def commit_message(packet: dict[str, Any], digest: str) -> str:
    """Conventional Commits 1.0: the subject names the item, the trailers carry the packet identity
    and the acceptance ids the change answers."""
    goal = " ".join(str(packet.get("goal", "")).split())[:60] or "build"
    ids = ", ".join(a["id"] for a in packet.get("acceptance", []))
    from bhpacket import trailer  # the one derivation of the trailer value, from the kept packet

    return f"feat({packet['id']}): {goal}\n\nPacket: {trailer(packet, digest)}\nAcceptance: {ids}\n"


def commit_build(clone: Path, packet: dict[str, Any], digest: str) -> str:
    """The program stages and commits the builder's change as itself; the builder holds no commit.
    The program's own state in the clone is not part of the change. Returns the commit, or the base
    when the builder changed nothing."""
    env = {
        "GIT_AUTHOR_NAME": PROGRAM,
        "GIT_AUTHOR_EMAIL": f"{PROGRAM}@localhost",
        "GIT_COMMITTER_NAME": PROGRAM,
        "GIT_COMMITTER_EMAIL": f"{PROGRAM}@localhost",
    }
    _git(clone, "add", "-A", "--", ".", ":(exclude).brick-harness", env=env)
    if subprocess.run(["git", "-C", str(clone), "diff", "--cached", "--quiet"]).returncode:
        _git(clone, "commit", "-q", "-m", commit_message(packet, digest), env=env)
    return _git(clone, "rev-parse", "HEAD")
