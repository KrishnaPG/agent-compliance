"""The hooks find the project by CLAUDE_PROJECT_DIR (Claude Code's hook environment), so a builder's
cd into a subfolder never moves the packet they read or the facts they write into the product tree."""

import importlib.util
import json
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[2] / "hooks"


def common():
    spec = importlib.util.spec_from_file_location("hooks_common", HOOKS / "_common.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_a_cd_into_a_subfolder_keeps_the_project_root(tmp_path, monkeypatch):
    c = common()
    (tmp_path / ".brick-harness" / "packets").mkdir(parents=True)
    (tmp_path / ".brick-harness" / "packets" / "gh-1.json").write_text("{}")
    sub = tmp_path / "db" / "auction"
    sub.mkdir(parents=True)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
    root = c.project_dir({"cwd": str(sub)})
    assert root == tmp_path and c.has_packet({}, root)
    c.record_fact(root, "h0_bypass", "x")
    assert not (sub / ".brick-harness").exists()  # nothing written into the product tree
    assert json.loads(next((tmp_path / ".brick-harness" / "hook-facts").glob("*.json")).read_text())["kind"] == "h0_bypass"


def test_without_the_variable_the_event_cwd_is_the_root(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    assert common().project_dir({"cwd": str(tmp_path)}) == tmp_path
