"""Decision 0003: an item's acceptance tests live on its branch bh/<item> (GitHub flow), off main,
pushed as soon as they are written and deleted once the build that passes them merges. The plan
commit is read by its subject, never as the branch tip, so a commit added on the branch is never
taken as the tests (R4)."""

import json
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))

import bhcore  # noqa: E402
import bhpacket  # noqa: E402
from test_bhorch import ACCEPT, JSON_WRITER, fake, orch, run  # noqa: E402, F401  (fake is a fixture)
from test_toy import commit_all, git, toy  # noqa: E402, F401

TEST = "tests/acceptance/test_json_writer.py"
REF = bhpacket.PLAN_REF.format(item="json-writer")


def with_origin(repo, tmp_path):
    bare = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", str(bare))
    git(repo, "remote", "add", "origin", str(bare))
    return bare


def test_the_items_branch_is_pushed_and_deleted_and_main_stays_as_it_was(toy, tmp_path):  # noqa: F811
    bare = with_origin(toy, tmp_path)
    head = git(toy, "rev-parse", "HEAD")
    o = orch(toy)
    sha = bhcore.commit_on_ref(toy, REF, head, {TEST: "def test_x():\n    assert False\n"}, bhcore.plan_message("json-writer", "json-writer@x"))
    o.share(REF)
    assert git(toy, "rev-parse", "HEAD") == head and not (toy / TEST).exists()  # main, index and tree untouched
    assert git(bare, "rev-parse", REF) == sha and not o.errors  # on the remote as soon as it exists
    assert bhcore.plan_commit(toy, "json-writer") == sha
    o.share(REF, delete=True)
    assert git(bare, "for-each-ref", REF) == ""  # deleted once merged


def test_a_commit_added_on_the_branch_is_never_taken_as_the_tests(toy):  # noqa: F811
    head = git(toy, "rev-parse", "HEAD")
    plan = bhcore.commit_on_ref(toy, REF, head, {TEST: "def test_x():\n    assert False\n"}, bhcore.plan_message("json-writer", "json-writer@x"))
    git(toy, "checkout", "-q", "bh/json-writer")
    (toy / TEST).write_text("def test_x():\n    assert True\n")  # someone weakens the test on the branch
    commit_all(toy, "make it pass", "tests")
    git(toy, "checkout", "-q", "main")
    assert git(toy, "rev-parse", REF) != plan
    assert bhcore.plan_commit(toy, "json-writer") == plan  # the tests are the plan commit's
    assert bhcore.plan_commit(toy, "json") == ""  # a prefix of another item's id names no plan


def test_run_with_item_builds_only_that_item(toy, monkeypatch, capsys):  # noqa: F811
    """`bh run --item X`: one item through the whole flow; the rest of the queue waits (no agent for it)."""
    import json as _json

    import bhorch

    started = []

    async def flow(self, item, facts):
        started.append(item)
        return "unmet"

    monkeypatch.setattr(bhorch.Orchestrator, "packet_flow", flow)
    monkeypatch.chdir(toy)
    assert bhorch.main(["run", "--item", "json-writer"]) == 0, capsys.readouterr().out
    assert started == ["json-writer"]
    result = _json.loads((toy / ".brick-harness" / "out" / "run-result.json").read_text())
    assert result["phases"]["gaps"] is None and result["phases"]["plan"] is None


V240_PLAN = "brick-harness: acceptance {item}\n\nPacket: {item}@{digest}\n"  # 2.4.0's plan message, frozen (its bhorch.py:1288)


def test_a_plan_an_older_release_left_unreviewed_passes_the_gate_whole_and_is_built(toy, fake):  # noqa: F811
    """Upgrade from 2.4.0: its packet is on main and its tests on bh/<item>, with no review. The gate
    supersedes that commit, reviews its whole change from main, and the item is built on the admitted plan."""
    o = orch(toy)
    bhpacket.write_plan_packet(o.cfg, "json-writer")
    path = bhpacket.packet_path(toy, "json-writer")
    pk = {**json.loads(path.read_text()), "acceptance": ACCEPT["json-writer"]["acceptance"]}
    path.write_text(json.dumps(pk, indent=2) + "\n")
    commit_all(toy, "brick-harness: packet json-writer")
    test = bhpacket.acceptance_file(pk)
    old = bhcore.commit_on_ref(toy, REF, git(toy, "rev-parse", "HEAD"), {test: ACCEPT["json-writer"]["test_code"]}, V240_PLAN.format(item="json-writer", digest="0" * 64))
    fake.spec(files={"harness-builder": {"src/json_writer.py": JSON_WRITER}}, outputs={"harness-reviewer": {"findings": []}})
    res = run(o.run(skip=["harvest"], only=["json-writer"]))
    assert {r["item"]: r["status"] for r in res["phases"]["rounds"]} == {"json-writer": "met"}, res["phases"]["rounds"]
    jobs = [j.get("job") or j.get("role") or j.get("step") for j in res["jobs"] if j.get("item") == "json-writer"]
    assert jobs[:3] == ["red_run", "review", "builder"], jobs  # the old plan's tests, gated as they are: no author job
    gate = [c for c in fake.calls() if c["agent"] == "harness-reviewer"][0]
    diff = json.loads(open(gate["stdin"].split("Input file (read it first; it names every other path): ")[1].split()[0]).read())["diff"]
    assert old[:12] not in diff  # reviewed from main, never as an empty diff over the old commit
    assert (toy / test).read_text() == ACCEPT["json-writer"]["test_code"] and (toy / "src" / "json_writer.py").exists()  # merged


LONG_WRONG = "AC1 searches the source for a string, " + "so a comment naming it passes with no behaviour behind it; " * 6 + "the spec line asks for the refusal itself"
GATE_FINDING = {"summary": LONG_WRONG + " -> assert the behaviour . prevent: test what the spec requires", "rule": "tests-match-spec", "severity": "S2", "evidence": "reproduced", "where": "tests/acceptance/test_json_writer.py:9"}


def test_a_refused_version_stays_on_the_branch_and_the_next_run_resumes_from_its_findings(toy, fake):  # noqa: F811
    """Draft pull request: a version the gate refused is kept, pushed and never built on; the next run's
    author starts from it and its findings, so no run repeats a review of the same version."""
    fake.spec(
        outputs={"harness-reviewer": {"findings": []}},
        outputs_by_item={"harness-test-author": ACCEPT},
        files={"harness-builder": {"src/json_writer.py": JSON_WRITER}},
        rounds_by_item={"harness-reviewer": {"json-writer": [{"output": {"findings": [GATE_FINDING]}}] * 2 + [{"output": {"findings": []}}]}},
    )
    first = run(orch(toy).run(skip=["harvest"], only=["json-writer"]))
    assert {r["item"]: r["status"] for r in first["phases"]["rounds"]} == {"json-writer": "stuck"}
    draft = bhcore.plan_commit(toy, "json-writer")
    msg = git(toy, "log", "-1", "--format=%B", draft)
    assert not bhcore.admitted(toy, draft) and bhcore.refusal(msg) and "the spec line asks for the refusal itself" in bhcore.refusal(msg)[0]  # whole, past any prompt cap
    assert "Refused-by: bh-review " in msg and "Refused-by: bh-review unknown" not in msg  # names the review that refused it
    assert "builder" not in [j.get("role") for j in first["jobs"]]  # never built on
    second = run(orch(toy).run(skip=["harvest"], only=["json-writer"]))
    assert {r["item"]: r["status"] for r in second["phases"]["rounds"]} == {"json-writer": "met"}
    jobs = [j.get("job") or j.get("role") or j.get("step") for j in second["jobs"] if j.get("item") == "json-writer"]
    assert jobs[0] == "test_author", jobs  # straight to its author: the refused version is not reviewed again
    found = [json.loads(f.read_text()) for f in (toy / ".brick-harness" / "out" / "jobs").glob("*.input.json")]
    resumed = [i for i in found if i.get("task") == "test_author" and i.get("item") == "json-writer" and any("the spec line asks for the refusal itself" in str(f.get("error")) for f in i.get("feedback") or [])]
    assert resumed and resumed[-1]["test_code"].strip() == git(toy, "show", f"{draft}:{TEST}").strip()  # from the refused version
