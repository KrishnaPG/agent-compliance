"""Decision 0004: an existing test is its author's (separation of duties; ATDD). A build may add tests
(TDD), but a build that changes or deletes an existing one is tampered; when the item's goal
contradicts an existing test, the builder claims it and the item's test author corrects it on the
item's branch.

The toy is set to guard only its bench and runner scripts (``protected``), as a project that lets
builders add tests in its test folders does; ``existing_tests`` keeps its existing tests the author's.
"""

import json

from test_bhorch import ACCEPT, JSON_WRITER, fake, orch, run  # noqa: F401  (fake is a fixture)
from test_toy import commit_all

WRITER_TEST = "tests/json-writer/test_writer.py"
LEGACY = "tests/json-writer/test_legacy.py"
LEGACY_OLD = "import importlib.util\n\n\ndef test_legacy_has_no_writer():\n    assert importlib.util.find_spec('json_writer') is None\n"
LEGACY_NEW = "import importlib.util\n\n\ndef test_legacy_has_no_writer():\n    assert importlib.util.find_spec('json_writer') is not None\n"


def guard_only_scripts(toy):
    """A project whose existing tests are their author's (0004), not nobody's: it protects only scripts."""
    conf = toy / ".brick-harness" / "config.json"
    data = json.loads(conf.read_text())
    data["protected"] = ["bench.py", "remote_test.sh"]
    conf.write_text(json.dumps(data, indent=2) + "\n")


def spec(fake, author, builder):  # noqa: F811
    fake.spec(
        rounds_by_item={
            "harness-test-author": {
                "csv-reader": [{"output": ACCEPT["csv-reader"]}],
                "json-writer": [{"output": {"acceptance": ACCEPT["json-writer"]["acceptance"]}}, *author],  # stage 2's criteria first (decision 0006)
                "csv2json": [{"output": ACCEPT["csv2json"]}],
            },
            "harness-builder": {"json-writer": builder},
        }
    )


def report(toy):
    return (toy / ".brick-harness" / "run-report.txt").read_text()


def test_a_build_that_changes_an_existing_test_is_tampered_and_one_that_adds_a_test_is_met(toy, fake):  # noqa: F811
    guard_only_scripts(toy)
    commit_all(toy, "the toy lets builders add tests")
    original = (toy / WRITER_TEST).read_text()
    weakened = original.replace('assert write_rows([]) == "[]"', "assert True")
    spec(
        fake,
        [{"output": ACCEPT["json-writer"]}],
        [
            {"files": {"src/json_writer.py": JSON_WRITER, WRITER_TEST: weakened}},
            {"files": {WRITER_TEST: original, "tests/json-writer/test_more.py": "def test_more():\n    assert True\n"}},
        ],
    )
    res = run(orch(toy).run(skip=["harvest"], only=["json-writer"]))
    assert {r["item"]: r["status"] for r in res["phases"]["rounds"]} == {"json-writer": "met"}
    assert f"tampered: json-writer: M {WRITER_TEST}" in report(toy) or "existing-test" in json.dumps(res["phases"]["rounds"])
    rounds = [j["round"] for j in res["jobs"] if j.get("role") == "builder" and j.get("item") == "json-writer"]
    assert rounds == [1, 2]  # the tampered round was spent
    assert (toy / "tests/json-writer/test_more.py").exists() and (toy / WRITER_TEST).read_text() == original


def test_an_existing_test_the_goal_contradicts_is_corrected_by_the_items_author(toy, fake):  # noqa: F811
    guard_only_scripts(toy)
    (toy / LEGACY).write_text(LEGACY_OLD)
    commit_all(toy, "a legacy test the json-writer goal contradicts")
    claim = {"test_defects": [{"test": f"{LEGACY}::test_legacy_has_no_writer", "kind": "unpassable", "evidence": "the goal adds json_writer; this test asserts it does not exist"}]}
    spec(
        fake,
        [{"output": ACCEPT["json-writer"]}, {"output": {**ACCEPT["json-writer"], "test_code": LEGACY_NEW, "decision": {"verdict": "correct", "passage": "PLAN.md:5", "reason": "the goal adds json_writer"}}}],
        [{"files": {"src/json_writer.py": JSON_WRITER}, "output": claim}, {"files": {"src/json_writer.py": JSON_WRITER}}],
    )
    res = run(orch(toy).run(skip=["harvest"], only=["json-writer"]))
    assert {r["item"]: r["status"] for r in res["phases"]["rounds"]} == {"json-writer": "met"}
    found = [json.loads(f.read_text()) for f in (toy / ".brick-harness" / "out" / "jobs").glob("*.input.json")]
    fix = [i for i in found if i.get("task") == "test_author" and i.get("feedback")]
    assert len(fix) == 1 and fix[0]["test_path"] == LEGACY and fix[0]["test_code"] == LEGACY_OLD
    assert (toy / LEGACY).read_text() == LEGACY_NEW  # the author's correction reached main with the build
