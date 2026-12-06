"""The plugin's hooks act only in a harness builder session. Claude Code runs an enabled plugin's
hooks.json in every session of every repository, so in any other session each hook must end with
exit 0 and no output before it needs the harness's toolchain (uv and its managed Python): a host
where uv does not resolve must see nothing. In a builder session the hook still runs through uv
with the managed interpreter, its stdin passed through unchanged."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[2]
COMMANDS = [
    h["command"]
    for groups in json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"].values()
    for g in groups
    for h in g["hooks"]
]
FAKE_UV = '#!/bin/sh\nprintf "%s\\n" "$@" > "$UV_ARGS"\ncat > "$UV_STDIN"\n'


def host_bin(tmp_path: Path, with_uv: bool) -> Path:
    """A PATH holding only the POSIX tools a host has; uv only when asked, as a recorder."""
    d = tmp_path / "bin"
    d.mkdir()
    for tool in ("sh", "cat", "grep"):
        (d / tool).symlink_to(shutil.which(tool))
    if with_uv:
        (d / "uv").write_text(FAKE_UV)
        (d / "uv").chmod(0o755)
    return d


def run(cmd: str, data: dict, tmp_path: Path, with_uv: bool) -> subprocess.CompletedProcess:
    env = {
        "PATH": str(host_bin(tmp_path, with_uv)),
        "CLAUDE_PLUGIN_ROOT": str(PLUGIN),
        "UV_ARGS": str(tmp_path / "uv-args"),
        "UV_STDIN": str(tmp_path / "uv-stdin"),
        "HOME": os.environ.get("HOME", str(tmp_path)),
    }
    return subprocess.run(["sh", "-c", cmd], input=json.dumps(data), env=env, cwd=tmp_path,
                          capture_output=True, text=True, timeout=30)


@pytest.mark.parametrize("cmd", COMMANDS)
@pytest.mark.parametrize("agent_type", [None, "", "general-purpose", "Explore", "agent-compliance:harness-planner"])
def test_outside_a_builder_session_a_hook_is_silent_without_uv(cmd, agent_type, tmp_path):
    data = {"session_id": "s", "cwd": str(tmp_path), "hook_event_name": "PostToolUse", "tool_name": "Bash"}
    if agent_type is not None:
        data["agent_type"] = agent_type
    p = run(cmd, data, tmp_path, with_uv=False)
    assert (p.returncode, p.stdout) == (0, ""), p.stderr


@pytest.mark.parametrize("cmd", COMMANDS)
@pytest.mark.parametrize("agent_type", ["builder", "harness-builder", "agent-compliance:harness-builder"])
def test_in_a_builder_session_a_hook_runs_its_script_through_uv(cmd, agent_type, tmp_path):
    data = {"session_id": "s", "cwd": str(tmp_path), "hook_event_name": "PostToolUse", "agent_type": agent_type}
    p = run(cmd, data, tmp_path, with_uv=True)
    assert p.returncode == 0, p.stderr
    args = (tmp_path / "uv-args").read_text().splitlines()
    assert args[:4] == ["run", "--script", "--no-config", "--managed-python"]
    assert Path(args[4]).parent == PLUGIN / "hooks" and Path(args[4]).suffix == ".py"
    assert json.loads((tmp_path / "uv-stdin").read_text()) == data
