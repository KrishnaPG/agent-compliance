"""The sealed measurer exports BH_OUT to the test command, so that folder is writable inside the jail.

The inferred test entry writes JUnit XML to `{out}/junit.xml` (bhinfer.test_run), and the measurer exports
`BH_OUT=out` (bhcore.measure_ref). A runner that exports an output path mounts it writable in its sandbox
(Bazel's XML_OUTPUT_FILE and TEST_UNDECLARED_OUTPUTS_DIR); least privilege adds only that one folder."""

import shutil
import subprocess
from pathlib import Path

import bhcore
import pytest


def git(d, *a):
    subprocess.run(["git", "-C", str(d), *a], check=True, capture_output=True)


@pytest.mark.skipif(not all(shutil.which(t) for t in ("just", "bwrap")), reason="needs just and bwrap")
def test_a_sealed_measurement_can_write_the_bh_out_it_exports(tmp_path: Path) -> None:
    (tmp_path / "justfile").write_text('test:\n    echo written > "$BH_OUT/probe"\n')
    (tmp_path / ".gitignore").write_text(".brick-harness/\n")
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "-c", "user.email=t@t", "-c", "user.name=t", "add", "-A")
    git(tmp_path, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "base")

    res = bhcore.measure_ref(bhcore.Config(tmp_path / ".brick-harness" / "config.json", partial=True))

    out = tmp_path / res["items"][0]["out"]
    assert (out / "probe").read_text().strip() == "written", "the test command could not write $BH_OUT in the jail"
    assert not (Path.home() / "probe").exists()
