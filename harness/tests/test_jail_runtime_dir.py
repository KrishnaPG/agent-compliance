"""The seal gives its command a runtime directory it can write (XDG Base Directory spec:
``$XDG_RUNTIME_DIR`` is the user's own, 0700, read-write), never the host's read-only one:
tools such as ``just`` write their scripts there (agent-compliance#17)."""

import os
import shutil
import subprocess
from pathlib import Path

import bhcore
import pytest


@pytest.mark.skipif(shutil.which("bwrap") is None, reason="needs bwrap")
def test_a_sealed_command_writes_to_its_own_runtime_dir(tmp_path):
    host = Path(f"/run/user/{os.getuid()}")
    env = {**os.environ, "XDG_RUNTIME_DIR": str(host)}
    probe = 'cd "$XDG_RUNTIME_DIR" && touch probe && test "$(stat -c %a .)" = 700 && pwd'
    argv = bhcore._jail(["sh", "-c", probe], tmp_path, tmp_path, [], [])
    r = subprocess.run(argv, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert not (host / "probe").exists() and r.stdout.strip() != str(host)
