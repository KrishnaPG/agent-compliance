"""b9: the builder's shared clone, its generated settings, the program's commit and the SG-01 hooks."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parent.parent / "lib"
sys.path.insert(0, str(LIB))
pytest.importorskip("jsonschema")
import bhbuilder  # noqa: E402
import bhcore  # noqa: E402
import bhpacket  # noqa: E402

PLUGIN = LIB.parents[1]
PACKET = json.loads((LIB.parent / "acceptance" / "fixtures" / "packet" / "toy_item" / "valid.json").read_text())
STUB = LIB.parent / "acceptance" / "keywords" / "stub_claude.py"


def run(*args, cwd, env=None):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, env={**os.environ, **(env or {})})


def make_repo(path: Path) -> str:
    run("git", "init", "-q", "-b", "main", str(path), cwd=path.parent)
    (path / "tests" / "acceptance").mkdir(parents=True)
    (path / "tests" / "acceptance" / "test_a.py").write_text("def test_a(): pass\n")
    (path / "src").mkdir()
    (path / "src" / "m.py").write_text("x = 1\n")
    (path / ".brick-harness" / "packets").mkdir(parents=True)
    (path / ".brick-harness" / "packets" / "toy_item.json").write_text(json.dumps(PACKET))
    run("git", "add", "-A", "-f", cwd=path)
    run("git", "-c", "user.email=a@b", "-c", "user.name=n", "commit", "-qm", "base", cwd=path)
    return run("git", "rev-parse", "HEAD", cwd=path).stdout.strip()


def test_clone_is_shared_at_the_base_with_no_remote_and_its_ref_changes_stay_in_it(tmp_path):
    root = tmp_path / "src_repo"
    root.mkdir()
    base = make_repo(root)
    refs = run("git", "for-each-ref", cwd=root).stdout
    clone = bhcore.clones_dir(root) / "toy_item-x"
    bhbuilder.make_clone(root, clone, base)
    assert (clone / ".git" / "objects" / "info" / "alternates").is_file()
    assert run("git", "remote", cwd=clone).stdout.strip() == ""
    assert run("git", "rev-parse", "HEAD", cwd=clone).stdout.strip() == base
    run("git", "update-ref", "-d", "refs/heads/main", cwd=clone)
    assert run("git", "for-each-ref", cwd=root).stdout == refs


def test_the_program_commits_as_itself_with_packet_and_acceptance_trailers(tmp_path):
    root = tmp_path / "r"
    root.mkdir()
    base = make_repo(root)
    clone = bhcore.clones_dir(root) / "toy_item-x"
    bhbuilder.make_clone(root, clone, base)
    (clone / "src" / "m.py").write_text("x = 2\n")
    (clone / ".brick-harness").mkdir(exist_ok=True)
    (clone / ".brick-harness" / "state").write_text("not part of the change")
    env = {"GIT_AUTHOR_NAME": "Fixture", "GIT_COMMITTER_NAME": "Fixture"}
    os.environ.update(env)
    try:
        sha = bhbuilder.commit_build(clone, PACKET, "d" * 64)
    finally:
        for k in env:
            os.environ.pop(k)
    log = run("git", "log", "-1", "--format=%an|%cn|%s%n%b", cwd=clone).stdout
    assert log.startswith("bh|bh|feat(toy_item): ")
    assert f"Packet: toy_item@{'d' * 64}" in log and "Acceptance: toy_item-AC1" in log
    assert run("git", "show", "--name-only", "--format=", sha, cwd=clone).stdout.split() == ["src/m.py"]
    assert bhbuilder.commit_build(clone, PACKET, "d" * 64) == sha  # nothing changed: no second commit


def hook(name, data, root):
    p = subprocess.run([sys.executable, str(PLUGIN / "hooks" / name)], input=json.dumps({**data, "cwd": str(root)}),
                       capture_output=True, text=True, cwd=root)
    return json.loads(p.stdout)


def test_sg01_refuses_an_acceptance_test_edit(tmp_path):
    root = tmp_path / "r"
    root.mkdir()
    make_repo(root)
    ev = {"agent_type": "builder", "tool_name": "Edit"}
    hit = hook("sg01.py", {**ev, "tool_input": {"file_path": str(root / "tests/acceptance/test_a.py")}}, root)
    assert hit["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "SG-01" in hit["hookSpecificOutput"]["permissionDecisionReason"]
    assert "hookSpecificOutput" not in hook("sg01.py", {**ev, "tool_input": {"file_path": str(root / "src/m.py")}}, root)


def test_the_builder_runs_as_the_operator_with_full_permissions_on_its_items_branch(tmp_path, monkeypatch):
    """Decision 0002, O4: no sandbox and no settings file; the clone starts at the item's branch
    (its plan commit) and names it, so the builder's bh check measures against the same base."""
    root = tmp_path / "r"
    root.mkdir()
    make_repo(root)
    plan = run("git", "rev-parse", "HEAD", cwd=root).stdout.strip()
    run("git", "update-ref", bhpacket.PLAN_REF.format(item="toy_item"), plan, cwd=root)
    bin_dir = tmp_path / "stubbin"
    bin_dir.mkdir()
    (bin_dir / "claude").write_text(STUB.read_text())
    (bin_dir / "claude").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    log = tmp_path / "model.log"
    monkeypatch.setenv("ATDD_MODEL_LOG", str(log))
    said = "AC1 reads a view that lists completed auctions only, and the test never completes the lot"
    fx = tmp_path / "reply.json"
    fx.write_text(json.dumps({"replies": [{"stdout": json.dumps({"type": "result", "subtype": "success", "result": said, "structured_output": {}})}]}))
    monkeypatch.setenv("ATDD_MODEL_FIXTURE", str(fx))
    code, out, err = bhpacket.step("launch_builder", root, "toy_item")
    assert code == 0, err
    assert json.loads(out)["jobs"][0]["result"] == said  # the builder's last message is in its record (audit)
    launched = json.loads(log.read_text().splitlines()[-1])
    argv = launched["argv"]
    assert argv[argv.index("--permission-mode") + 1] == "bypassPermissions"
    assert launched["path"].split(os.pathsep)[0] == str(PLUGIN / "bin")  # its bh is this plugin's, not the caller's
    assert "--settings" not in argv and "--allowedTools" not in argv
    clone = next(bhcore.clones_dir(root).iterdir())
    assert run("git", "rev-parse", "HEAD", cwd=clone).stdout.strip() == plan
    assert run("git", "rev-parse", bhpacket.PLAN_REF.format(item="toy_item"), cwd=clone).stdout.strip() == plan
    assert run("git", "symbolic-ref", "HEAD", cwd=clone).stdout.strip() == bhpacket.PLAN_REF.format(item="toy_item")  # handed the branch


def test_the_write_guard_teaches_a_write_outside_the_clone_and_lets_one_inside_pass(tmp_path):
    root = tmp_path / "clone"
    (root / ".brick-harness" / "packets").mkdir(parents=True)
    (root / ".brick-harness" / "packets" / "toy_item.json").write_text(json.dumps(PACKET))
    out = hook("sg01.py", {"hook_event_name": "PreToolUse", "tool_name": "Write", "agent_type": "builder", "cwd": str(root), "tool_input": {"file_path": str(tmp_path / "outside.txt")}}, root)
    reason = out["hookSpecificOutput"]["permissionDecisionReason"]
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny" and reason.startswith("[R4] path is outside the clone")
    inside = hook("sg01.py", {"hook_event_name": "PreToolUse", "tool_name": "Write", "agent_type": "builder", "cwd": str(root), "tool_input": {"file_path": str(root / "src" / "m.py")}}, root)
    assert "hookSpecificOutput" not in inside
