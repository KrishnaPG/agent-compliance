"""The canary is the measurer's own check, run by the measurer's own pinned pytest: a host whose PATH has no
`python` still gets a canary that runs and fails, and a canary that could not run is an error, never `tampered`."""

import os
import shutil
import subprocess
from pathlib import Path

import bhcore
import pytest


def git(d, *a):
    subprocess.run(["git", "-C", str(d), *a], check=True, capture_output=True)


@pytest.mark.skipif(not shutil.which("bwrap"), reason="needs bwrap")
def test_the_canary_runs_and_fails_with_no_python_on_path(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_p.py").write_text("def test_plain():\n    assert True\n")
    (tmp_path / ".gitignore").write_text(".brick-harness/\n")
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "-c", "user.email=t@t", "-c", "user.name=t", "add", "-A")
    git(tmp_path, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "base")
    # the host's PATH without any folder that holds a `python` or a `pytest`
    path = [d for d in os.environ["PATH"].split(os.pathsep) if not any(Path(d, n).exists() for n in ("python", "pytest"))]
    if not shutil.which("sh", path=os.pathsep.join(path)):
        pytest.skip("this host keeps sh beside a python")
    monkeypatch.setenv("PATH", os.pathsep.join(path))

    res = bhcore.measure_ref(bhcore.Config(tmp_path / ".brick-harness" / "config.json", partial=True))

    assert not res["items"][0].get("errors"), res["items"][0].get("errors")
    facts = {(f["kind"], f["detail"]) for f in res["facts"]}
    assert ("tampered", "canary") not in facts, f"a canary run by the measurer's own pytest is never tampered: {res['facts']}"
    junit = tmp_path / res["items"][0]["out"] / "junit.xml"
    failed = {c.name for s in bhcore._suites(bhcore.read_junit(junit)) for c in s if c.result}
    assert "test_bh_canary" in failed, "the canary did not run and fail"
