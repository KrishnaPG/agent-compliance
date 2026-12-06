"""A project whose test entry caches results outside the checkout (Bazel's disk cache, fr8x decision 0049): the
seal lets it write the folders the configuration declares (``commands.test.writable``), and the measurer reads
one JUnit report per suite through a declared glob (``commands.test.junit``), as CI report readers do."""

import json

import bhcore
from test_measure import JUNIT_OK, PY, T_OK, commit

SUITE = '<testsuite name="{n}" tests="{t}" failures="0" errors="0" skipped="0">{cases}</testsuite>'


def suite(name: str, n: int) -> str:
    return SUITE.format(n=name, t=n, cases="".join(f'<testcase classname="{name}" name="t{i}"/>' for i in range(n)))


def test_a_glob_of_reports_is_read_as_one(tmp_path):
    (tmp_path / "junit").mkdir()
    (tmp_path / "junit" / "a.xml").write_text(suite("a", 2))
    (tmp_path / "junit" / "b.xml").write_text(f"<testsuites>{suite('b', 1)}</testsuites>")
    got = bhcore.parse_junit(tmp_path / "junit" / "*.xml")
    assert got["total"] == 3 and got["failed"] == 0


def test_the_seal_writes_the_declared_cache_and_the_measurer_reads_every_suites_report(tmp_path):
    cache = tmp_path.parent / f"{tmp_path.name}-cache"
    cache.mkdir()
    write = (
        f"{PY} -c \"import sys,pathlib; o=pathlib.Path(sys.argv[1]); (o/'junit').mkdir(exist_ok=True); "
        f"(o/'junit'/'a.xml').write_text(sys.argv[2]); (o/'junit'/'b.xml').write_text(sys.argv[3]); "
        f"pathlib.Path(sys.argv[4]).write_text('hit')\" {{out}} '{suite('a', 2)}' '{suite('b', 1)}' {cache}/entry"
    )
    (tmp_path / "bricks.json").write_text(json.dumps({"bricks": [{"id": "a", "job": "x"}]}))
    (tmp_path / "targets.json").write_text(json.dumps({"targets": T_OK}))
    paths = {"targets": "targets.json", "bricks": "bricks.json", "catalogue": "cat.json", "scoreboard": "sb.json", "scoreboard_md": "sb.md"}
    test = {"run": write, "junit": "{out}/junit/*.xml", "writable": [str(cache)]}
    (tmp_path / "c.json").write_text(json.dumps({"paths": paths, "commands": {"test": test, "timeout_s": 30}, "ecosystems": ["python"]}))
    commit(tmp_path)
    r = bhcore.measure(bhcore.Config(tmp_path / "c.json"), [("a", "HEAD")])["items"]["a"]
    assert r["status"] == "met" and r["metrics"]["tests.passed"] == 3, r
    assert (cache / "entry").read_text() == "hit"  # written from inside the seal
