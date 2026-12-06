"""Decision 0002: with a runner configured, a builder runs through it (its own account, its own unit): a full clone under
the runner's clones root, the project's install stage run through the runner first, and claude started through the runner
with full permissions and no sandbox settings."""

import json
import sys
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parent.parent / "lib"
sys.path.insert(0, str(LIB))
sys.path.insert(0, str(Path(__file__).resolve().parent))
pytest.importorskip("jsonschema")
import bhpacket  # noqa: E402
from test_builder_round_outcome import git, repo_with_an_earlier_packet  # noqa: E402


def fake_runner(tmp_path: Path, log: Path) -> Path:
    """A runner that records each call (its clone, plugin root and command), runs the command in the clone, and answers a
    claude call with one --output-format json result."""
    result = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "num_turns": 2,
        "result": "done",
        "total_cost_usd": 0.0,
    }
    exe = tmp_path / "runner"
    exe.write_text(
        "#!/bin/sh\n"
        f'clone=$1; plugin=$2; shift 3; echo "$clone|$plugin|$*" >> {log}\n'
        'cd "$clone"\n'
        f"if [ \"$1\" = claude ]; then cat > /dev/null; echo 'x = 2' > src/m.py; echo '{json.dumps(result)}'; exit 0; fi\n"
        'exec "$@"\n'
    )
    exe.chmod(0o755)
    return exe


def test_a_runner_builds_in_a_full_clone_after_the_install_and_starts_claude_through_itself(
    tmp_path,
):
    root = tmp_path / "r"
    root.mkdir()
    repo_with_an_earlier_packet(root)
    log = tmp_path / "calls"
    clones = tmp_path / "builds"
    clones.mkdir()
    config = {
        "launch": {
            "refuse_groups": [],
            "runner": [str(fake_runner(tmp_path, log))],
            "clones_root": str(clones),
        },
        "commands": {"env_setup": "echo installed > installed.txt"},
    }
    (root / ".brick-harness" / "config.json").write_text(json.dumps(config))
    code, out, err = bhpacket.step("launch_builder", root, "toy_item")
    assert code == 0, err
    clone = next(clones.iterdir())
    assert not (
        clone / ".git" / "objects" / "info" / "alternates"
    ).exists()  # no reach into the operator's .git
    assert not (root / bhpacket.CLONES_DIR).exists()
    calls = log.read_text().splitlines()
    assert calls[0].startswith(f"{clone}|") and calls[0].endswith(
        "sh -c echo installed > installed.txt"
    )
    claude = calls[1].split("|", 2)[2].split()
    assert (
        claude[0] == "claude"
        and "bypassPermissions" in claude
        and "--settings" not in claude
        and "--allowedTools" not in claude
    )
    job = json.loads(out)["jobs"][0]
    assert (job["exit_code"], job["num_turns"], job["tree_changed"]) == (0, 2, True)
    ref = bhpacket.BUILD_REF.format(item="toy_item")
    assert git("rev-parse", ref, cwd=root) == git(
        "rev-parse", "HEAD", cwd=clone
    )  # the program's commit, as before


def test_a_failed_install_refuses_the_launch_and_says_how_to_fix_it(tmp_path):
    root = tmp_path / "r"
    root.mkdir()
    repo_with_an_earlier_packet(root)
    clones = tmp_path / "builds"
    clones.mkdir()
    config = {
        "launch": {
            "refuse_groups": [],
            "runner": [str(fake_runner(tmp_path, tmp_path / "calls"))],
            "clones_root": str(clones),
        },
        "commands": {"env_setup": "exit 3"},
    }
    (root / ".brick-harness" / "config.json").write_text(json.dumps(config))
    code, _, err = bhpacket.step("launch_builder", root, "toy_item")
    assert code == 1 and "[builder-install]" in err and "decision 0002" in err
    assert len((tmp_path / "calls").read_text().splitlines()) == 1  # no builder was started
