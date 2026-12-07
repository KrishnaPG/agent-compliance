"""A faulty acceptance test goes back to its author (R3, IR-M2, L3), and an item whose acceptance
tests are red on main is finished before a stale item is rebuilt (Kanban: finish before start).

The toy: json-writer is built first; its author's test counts the writes since import, so it
leaks the module's state between tests. csv2json's build makes its own test call the writer
before that test runs, so json-writer's test passes alone and fails in the suite (an Interacting
Test, xUnit Test Patterns). The builder of csv2json may not edit tests: it claims the defect, the
program runs the test alone, and json-writer's author corrects it.
"""

import json

import bhcore  # noqa: E402
from test_bhorch import ACCEPT, fake, orch, run  # noqa: F401  (fake is a fixture)
from test_existing_tests import guard_only_scripts
from test_toy import ROOT, commit_all, git

TOY = ROOT / "examples" / "toy"

HEAD = "import importlib\nimport sys\nfrom pathlib import Path\n\nsys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))\n\n\n"
LEAKY = HEAD + (
    "def test_json_writer_AC1_counts_writes():\n"
    '    """json-writer-AC1"""\n'
    "    w = importlib.import_module('json_writer')\n"
    "    w.write_rows([{'a': '1'}])\n"
    "    assert w.WRITES == 1  # counts every write since import: the state of earlier tests\n"
)
OWNED = HEAD + (
    "def test_json_writer_AC1_counts_writes():\n"
    '    """json-writer-AC1"""\n'
    "    w = importlib.import_module('json_writer')\n"
    "    w.WRITES = 0  # the test sets up the state it reads\n"
    "    w.write_rows([{'a': '1'}])\n"
    "    assert w.WRITES == 1\n"
)
PRETTY = HEAD + (
    "def test_csv2json_AC1_indents():\n"
    '    """csv2json-AC1"""\n'
    "    c = importlib.import_module('csv2json')\n"
    "    assert c.convert('a\\n1\\n', indent=1) == '[\\n {\\n  \"a\": \"1\"\\n }\\n]'\n"
)
WRITER = (  # the toy's json-writer, counting its writes in module state
    "import json\n\nWRITES = 0\n\n\n"
    "def write_rows(rows, indent=None):\n"
    "    global WRITES\n"
    "    WRITES += 1\n"
    "    return json.dumps(rows, ensure_ascii=False, indent=indent)\n"
)
CSV2JSON = (TOY / "src" / "csv2json.py").read_text().replace(
    "def convert(text: str) -> str:\n    return write_rows(read_rows(text))",
    "def convert(text: str, indent: int | None = None) -> str:\n    return write_rows(read_rows(text), indent=indent)",
)
LEAKY_ID = "tests/acceptance/test_json_writer.py::test_json_writer_AC1_counts_writes"
OWN_ID = "tests/acceptance/test_csv2json.py::test_csv2json_AC1_indents"


def crit(item):  # stage 2's answer: the item's criteria (decision 0006)
    return {"output": {"acceptance": ACCEPT[item]["acceptance"]}}


def answer(item, code, verdict="correct"):
    decision = {"verdict": verdict, "passage": "PLAN.md:5", "reason": "as the spec says"}
    return {"output": {"acceptance": ACCEPT[item]["acceptance"], "test_code": code, "decision": decision}}


def spec(fake, json_writer_tests, csv2json_rounds):  # noqa: F811
    fake.spec(
        rounds_by_item={
            "harness-test-author": {
                "csv-reader": [{"output": ACCEPT["csv-reader"]}],
                "json-writer": [crit("json-writer"), *(answer("json-writer", c) for c in json_writer_tests)],
                "csv2json": [crit("csv2json"), answer("csv2json", PRETTY)],
            },
            "harness-builder": {
                "json-writer": [{"files": {"src/json_writer.py": WRITER}}],
                "csv2json": csv2json_rounds,
            },
        }
    )


def roles(res, item):
    return [j.get("role") or j.get("step") for j in res["jobs"] if j.get("item") == item]


def inputs(toy, item):
    found = [json.loads(f.read_text()) for f in (toy / ".brick-harness" / "out" / "jobs").glob("*.input.json")]
    return [i for i in found if i.get("task") == "test_author" and i.get("item") == item]


def test_a_confirmed_test_defect_goes_to_its_author_and_the_item_ends_met(toy, fake):  # noqa: F811
    guard_only_scripts(toy)  # json-writer's test is its author's to correct, not nobody's (a protected tests/)
    commit_all(toy, "the toy's tests are their authors'")
    claim = {"test_defects": [{"test": LEAKY_ID, "evidence": "passes alone, fails after test_csv2json ran"}]}
    built = {"src/csv2json.py": CSV2JSON}
    spec(fake, [LEAKY, OWNED], [{"files": built, "output": claim}, {"files": built}])
    res = run(orch(toy).run(skip=["harvest"]))
    assert {r["item"]: r["status"] for r in res["phases"]["rounds"]} == {"csv-reader": "met", "json-writer": "met", "csv2json": "met"}
    c2j = roles(res, "csv2json")
    assert c2j[:10] == ["criteria", "reviewer", "test_author", "red_run", "reviewer", "builder", "measurer", "red_run", "reviewer", "test_defect"]
    assert c2j.count("builder") == 2 and c2j[-1] == "merge"  # rebuilt on the corrected tests, then merged
    fixes = [i for i in inputs(toy, "json-writer") if i.get("feedback")]
    assert len(fixes) == 1 and "passes alone and fails in the suite" in json.dumps(fixes[0]["feedback"])
    assert "fresh fixture" in json.dumps(fixes[0]["feedback"])  # wrong -> right -> prevent
    log = git(toy, "log", "--format=%s", "main")
    assert "brick-harness: acceptance csv2json: the tests of json-writer corrected" in log
    assert (toy / "tests" / "acceptance" / "test_json_writer.py").read_text() == OWNED  # the author's bytes, no hand edit
    assert "tests/conftest.py" not in git(toy, "ls-files")
    assert res["status"]["all_met"], res["status"]  # json-writer, stale after its tests changed, settles too


def test_a_false_test_defect_claim_is_refused_by_its_author_and_costs_its_round(toy, fake):  # noqa: F811
    """The program never judges a claim: it goes to the test's author, who keeps a right test; the
    claim is then refused (the author's decision) and the round stays spent."""
    claim = {"test_defects": [{"test": OWN_ID, "evidence": "the expected text looks wrong"}]}
    fake.spec(
        rounds_by_item={
            "harness-test-author": {
                "csv-reader": [{"output": ACCEPT["csv-reader"]}],
                "json-writer": [crit("json-writer"), answer("json-writer", OWNED)],
                "csv2json": [crit("csv2json"), answer("csv2json", PRETTY), answer("csv2json", PRETTY, "keep")],  # the author keeps it
            },
            "harness-builder": {
                "json-writer": [{"files": {"src/json_writer.py": WRITER}}],
                "csv2json": [{"files": {}, "output": claim}, {"files": {"src/csv2json.py": CSV2JSON}}],
            },
        }
    )
    res = run(orch(toy).run(skip=["harvest"]))
    rnd = next(r for r in res["phases"]["rounds"] if r["item"] == "csv2json")
    assert rnd["status"] == "met"
    c2j = roles(res, "csv2json")
    assert c2j[:7] == ["criteria", "reviewer", "test_author", "red_run", "reviewer", "builder", "measurer"] and c2j.count("test_author") == 2  # the claim went to its author
    report = (toy / ".brick-harness" / "run-report.txt").read_text()
    assert f"test_defect_refused: csv2json: {OWN_ID}" in report  # the claimed test named by its file (one resolver)
    rounds = [j["round"] for j in res["jobs"] if j.get("role") == "builder" and j.get("item") == "csv2json"]
    assert rounds == [1, 2]  # the refused claim spent round 1


def test_an_item_red_on_branch_is_finished_before_a_stale_item_is_rebuilt(toy, fake):  # noqa: F811
    """The deadlock of a run: csv2json's tests are red on main (its build ran out of rounds) and a
    hand commit makes json-writer stale. json-writer is measured with csv2json's red tests in its
    suite, so it can never be met first, and csv2json waited for it. Now csv2json goes first."""
    spec(fake, [OWNED], [{"files": {}}, {"files": {"src/csv2json.py": CSV2JSON}}])
    first = orch(toy)
    first.cfg.data["max_rounds"] = 1
    res = run(first.run(skip=["harvest"]))
    assert {r["item"]: r["status"] for r in res["phases"]["rounds"]}["csv2json"] == "unmet"
    (q,) = [q for q in res["owner_questions"] if q["summary"].startswith("csv2json: its build")]  # its rounds spent: its owner rules
    bhcore.record_answer(first.cfg, q["id"], "one more builder round", "PLAN.md:7", ["unmet-after-rounds"], ["PLAN.md"], write=True)
    (toy / "src" / "json_writer.py").write_text(WRITER + "# a hand edit\n")
    conf = toy / ".brick-harness" / "config.json"
    data = json.loads(conf.read_text())  # each item measured by the whole suite, as a project's own recipe runs it
    data["commands"]["test"]["run"] = data["commands"]["test"]["run"].replace("tests/{item}", "tests")
    conf.write_text(json.dumps(data, indent=2) + "\n")
    commit_all(toy, "a hand edit of json-writer; the whole suite per item")
    res = run(orch(toy).run(skip=["harvest"]))
    assert res["phases"]["rounds"][0]["item"] == "csv2json"
    assert {r["item"]: r["status"] for r in res["phases"]["rounds"]}["csv2json"] == "met"
    assert "builder" not in roles(res, "json-writer")  # re-measured after the merge, never rebuilt
    assert res["status"]["all_met"], res["status"]


UNPASSABLE = PRETTY.replace("'[\\n {\\n  \"a\": \"1\"\\n }\\n]'", "'[{\"a\": \"1\"}]'")  # indent=1 can never print one line


def unpassable_spec(fake, csv2json_tests, first_build):  # noqa: F811
    built = {"src/csv2json.py": CSV2JSON}
    claim = {"test_defects": [{"test": OWN_ID, "kind": "unpassable", "evidence": "indent=1 prints one key per line; the test expects one line"}]}
    fake.spec(
        rounds_by_item={
            "harness-test-author": {
                "csv-reader": [{"output": ACCEPT["csv-reader"]}],
                "json-writer": [crit("json-writer"), answer("json-writer", OWNED)],
                "csv2json": [crit("csv2json"), *(answer("csv2json", c, "correct" if k and c != csv2json_tests[k - 1] else "keep") for k, c in enumerate(csv2json_tests))],
            },
            "harness-builder": {
                "json-writer": [{"files": {"src/json_writer.py": WRITER}}],
                "csv2json": [{"files": first_build, "output": claim}, {"files": built}],
            },
        }
    )


def test_a_test_no_build_can_pass_goes_to_its_author_who_corrects_it(toy, fake):  # noqa: F811
    """A wrong assertion (not shared state) has a route too: the builder says the test cannot pass and
    why; its author, not the builder, decides and corrects it on the item's branch (ATDD)."""
    unpassable_spec(fake, [UNPASSABLE, PRETTY], {"src/csv2json.py": CSV2JSON})
    res = run(orch(toy).run(skip=["harvest"]))
    assert {r["item"]: r["status"] for r in res["phases"]["rounds"]}["csv2json"] == "met"
    fixes = [i for i in inputs(toy, "csv2json") if i.get("feedback")]
    assert len(fixes) == 1 and fixes[0]["feedback"][0]["evidence"].startswith("indent=1 prints one key per line")
    assert fixes[0]["test_code"] == UNPASSABLE  # the author starts from the file on the branch
    assert (toy / "tests" / "acceptance" / "test_csv2json.py").read_text() == PRETTY  # merged with the build


def test_a_test_its_author_keeps_is_refused_and_the_round_is_spent(toy, fake):  # noqa: F811
    unpassable_spec(fake, [PRETTY, PRETTY], {})  # the test was right and the first round built nothing
    res = run(orch(toy).run(skip=["harvest"]))
    report = (toy / ".brick-harness" / "run-report.txt").read_text()
    assert f"test_defect_refused: csv2json: {OWN_ID}" in report  # the claimed test named by its file (one resolver)
    rounds = [j["round"] for j in res["jobs"] if j.get("role") == "builder" and j.get("item") == "csv2json"]
    assert rounds == [1, 2]  # the refused claim spent round 1; round 2 built it
    assert {r["item"]: r["status"] for r in res["phases"]["rounds"]}["csv2json"] == "met"


def test_a_claim_chains_upstream_stage_by_stage_and_each_author_decides_its_own(toy, fake):  # noqa: F811
    """Decision 0006: the builder claims a test (stage 4 -> 3); its writer finds the criterion itself is
    at fault and claims it (3 -> 2); the criteria author keeps it, and that decision comes back to the
    writer, who then decides the builder's claim. No program decides any claim."""
    claim = {"test_defects": [{"test": OWN_ID, "kind": "unpassable", "evidence": "indent=1 cannot print one line"}]}
    upstream = {"output": {"test_code": PRETTY, "criteria_defects": [{"criterion": "csv2json-AC1", "evidence": "PLAN.md:7 asks for no indent at all"}]}}
    fake.spec(
        rounds_by_item={
            "harness-test-author": {
                "csv-reader": [{"output": ACCEPT["csv-reader"]}],
                "json-writer": [crit("json-writer"), answer("json-writer", OWNED)],
                "csv2json": [crit("csv2json"), answer("csv2json", PRETTY), upstream, crit("csv2json"), answer("csv2json", PRETTY, "keep")],
            },
            "harness-builder": {
                "json-writer": [{"files": {"src/json_writer.py": WRITER}}],
                "csv2json": [{"files": {}, "output": claim}, {"files": {"src/csv2json.py": CSV2JSON}}],
            },
        }
    )
    res = run(orch(toy).run(skip=["harvest"]))
    assert {r["item"]: r["status"] for r in res["phases"]["rounds"]}["csv2json"] == "met"
    crit_in = [i for i in (json.loads(f.read_text()) for f in (toy / ".brick-harness" / "out" / "jobs").glob("*.input.json")) if i.get("task") == "criteria" and i.get("item") == "csv2json" and i.get("feedback")]
    assert crit_in and "cannot be tested as written" in json.dumps(crit_in[0]["feedback"])  # 3 -> 2, to the criteria's author
    assert any("its author kept it as written" in json.dumps(i.get("feedback")) for i in inputs(toy, "csv2json"))  # 2's decision, back to 3
    report = (toy / ".brick-harness" / "run-report.txt").read_text()
    assert f"test_defect_refused: csv2json: {OWN_ID}" in report  # 3 decided the builder's claim: kept


def test_a_claim_past_the_correction_budget_asks_its_owner_and_the_ruling_starts_a_new_budget(toy, fake):  # noqa: F811
    """A dead letter with an owner (andon): past ``limits.test_corrections`` the item stops with an owner
    question, never silently. The budget is counted per packet (an SRE retry budget per input), so the
    owner's ruling, which joins the packet, lets the next claim reach the test's author again."""
    still = UNPASSABLE + "# still one line\n"
    claim = {"test_defects": [{"test": OWN_ID, "kind": "unpassable", "evidence": "indent=1 prints one key per line; the test expects one line"}]}
    fake.spec(
        rounds_by_item={
            "harness-test-author": {
                "csv-reader": [{"output": ACCEPT["csv-reader"]}],
                "json-writer": [crit("json-writer"), answer("json-writer", OWNED)],
                "csv2json": [crit("csv2json"), answer("csv2json", UNPASSABLE), answer("csv2json", still), answer("csv2json", PRETTY)],
            },
            "harness-builder": {
                "json-writer": [{"files": {"src/json_writer.py": WRITER}}],
                "csv2json": [{"files": {}, "output": claim}, {"files": {}, "output": claim}, {"files": {}, "output": claim}, {"files": {"src/csv2json.py": CSV2JSON}}],
            },
        }
    )
    first = orch(toy)
    res = run(first.run(skip=["harvest"]))
    assert {r["item"]: r["status"] for r in res["phases"]["rounds"]}["csv2json"] != "met"
    (q,) = [q for q in res["owner_questions"] if q["id"].startswith("stuck:csv2json:")]  # the stop asks its owner
    assert "claimed again" in q["summary"] and "indent=1 prints one key per line" in q["summary"] and "bh-answer" in q["summary"]
    bhcore.record_answer(first.cfg, q["id"], "the test expects one line; indent=1 never prints one: correct it", "PLAN.md:7", ["unmet-after-rounds"], ["PLAN.md"], write=True)
    commit_all(toy, "the owner's ruling")
    res = run(orch(toy).run(skip=["harvest"]))
    assert {r["item"]: r["status"] for r in res["phases"]["rounds"]}["csv2json"] == "met", res["phases"]["rounds"]
    assert (toy / "tests" / "acceptance" / "test_csv2json.py").read_text() == PRETTY  # its author corrected it, under the ruling
