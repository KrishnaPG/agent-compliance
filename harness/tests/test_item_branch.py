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
import bhorch  # noqa: E402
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
    assert jobs[:4] == ["review", "red_run", "review", "builder"], jobs  # its criteria, then its tests, each gated as they are: no author job
    gate = [c for c in fake.calls() if c["agent"] == "harness-reviewer"][0]
    diff = json.loads(open(gate["stdin"].split("Input file (read it first; it names every other path): ")[1].split()[0]).read())["diff"]
    assert old[:12] not in diff  # reviewed from main, never as an empty diff over the old commit
    assert (toy / test).read_text() == ACCEPT["json-writer"]["test_code"] and (toy / "src" / "json_writer.py").exists()  # merged


LONG_WRONG = "AC1 searches the source for a string, " + "so a comment naming it passes with no behaviour behind it; " * 6 + "the spec line asks for the refusal itself"
GATE_FINDING = {"summary": LONG_WRONG + " -> assert the behaviour . prevent: test what the spec requires", "rule": "tests-match-spec", "severity": "S2", "evidence": "reproduced", "where": "tests/acceptance/test_json_writer.py:9"}


def test_a_refused_version_stays_on_the_branch_and_the_next_run_resumes_from_its_findings(toy, fake):  # noqa: F811
    """Draft pull request: a version the gate refused is kept, pushed and never built on. Its stage spent its
    budget, so the item waits for its owner's ruling (no run samples it again); with the ruling, the
    author starts from the refused version, its findings and the ruling."""
    fake.spec(
        outputs={"harness-reviewer": {"findings": []}},
        files={"harness-builder": {"src/json_writer.py": JSON_WRITER}},
        rounds_by_item={
            "harness-reviewer": {"json-writer": [{"output": {"findings": []}}] + [{"output": {"findings": [GATE_FINDING]}}] * 2 + [{"output": {"findings": []}}]},  # criteria admitted; the tests refused twice; then all admit
            # each answer revises the file: an identical one is the same commit, and its review replays from the cache
            "harness-test-author": {"json-writer": [{"output": {**ACCEPT["json-writer"], "test_code": ACCEPT["json-writer"]["test_code"] + f"\n# revision {n}\n"}} for n in range(4)]},
        },
    )
    first = run(orch(toy).run(skip=["harvest"], only=["json-writer"]))
    assert {r["item"]: r["status"] for r in first["phases"]["rounds"]} == {"json-writer": "stuck"}
    draft = bhcore.plan_commit(toy, "json-writer")
    msg = git(toy, "log", "-1", "--format=%B", draft)
    assert not bhcore.admitted(toy, draft) and bhcore.refusal(msg) and "the spec line asks for the refusal itself" in bhcore.refusal(msg)[0]  # whole, past any prompt cap
    assert "Refused-by: bh-review " in msg and "Refused-by: bh-review unknown" not in msg  # names the review that refused it
    assert "builder" not in [j.get("role") for j in first["jobs"]]  # never built on
    held = run(orch(toy).run(skip=["harvest"], only=["json-writer"]))
    assert not [j for j in held["jobs"] if j.get("item") == "json-writer"]  # its budget is spent: it waits for its owner
    (q,) = [q for q in first["owner_questions"] if q["summary"].startswith("json-writer: its tests")]
    o = orch(toy)
    bhcore.record_answer(o.cfg, q["id"], "test the behaviour, never the source text", "PLAN.md:5", ["unmet-after-rounds"], ["PLAN.md"], write=True)
    commit_all(toy, "the owner's ruling")
    second = run(orch(toy).run(skip=["harvest"], only=["json-writer"]))
    assert {r["item"]: r["status"] for r in second["phases"]["rounds"]} == {"json-writer": "met"}
    jobs = [j.get("job") or j.get("role") or j.get("step") for j in second["jobs"] if j.get("item") == "json-writer"]
    assert "test_author" in jobs and jobs.index("test_author") < jobs.index("red_run"), jobs  # to its author: the refused version is not reviewed again
    found = [json.loads(f.read_text()) for f in (toy / ".brick-harness" / "out" / "jobs").glob("*.input.json")]
    resumed = [i for i in found if i.get("task") == "test_author" and i.get("item") == "json-writer" and any("the spec line asks for the refusal itself" in str(f.get("error")) for f in i.get("feedback") or [])]
    assert any(i["test_code"].strip() == git(toy, "show", f"{draft}:{TEST}").strip() for i in resumed)  # from the refused version


SPEC = "decisions/0001-python-stdlib.md"  # a passage json-writer's packet cites
QUESTION = "which make does a hosted seller offer? Its terms hold none, and the check needs one"
CITED = {**ACCEPT["json-writer"], "acceptance": [{**c, "traces_to": [f"{SPEC}:3"]} for c in ACCEPT["json-writer"]["acceptance"]]}  # criteria tracing to the cited passage
GAP = {"spec_gaps": [{"passage": f"{SPEC}:3", "question": QUESTION}], "acceptance": CITED["acceptance"]}
REFUSE = {"output": {"findings": [GATE_FINDING]}}


def citing(toy):  # noqa: F811
    """json-writer's packet citing a passage, as fr8x's packets cite their spec lines."""
    o = orch(toy)
    path = bhpacket.write_plan_packet(o.cfg, "json-writer")
    pk = json.loads(path.read_text())
    pk["constraints"]["decisions"] = [{"id": f"{SPEC}:3-3", "text": (toy / SPEC).read_text().splitlines()[2]}]
    path.write_text(json.dumps(pk, indent=2) + "\n")
    commit_all(toy, "brick-harness: packet json-writer")
    return o


def jobs(res):
    return [j.get("job") or j.get("role") or j.get("step") for j in res["jobs"] if j.get("item") == "json-writer"]


def test_a_requirement_no_test_can_verify_waits_for_its_owners_answer_which_reaches_its_author(toy, fake):  # noqa: F811
    """Spec §0 G4 (decisions first; ISO/IEC/IEEE 29148): the owner grades the claim; the item waits, at no
    cost, and the run goes on; bh-answer's answer joins the packet, so the author writes again with it."""
    o = citing(toy)
    fake.spec(
        outputs={"harness-reviewer": {"findings": []}},
        files={"harness-builder": {"src/json_writer.py": JSON_WRITER}},
        rounds_by_item={"harness-test-author": {"json-writer": [{"output": GAP}, {"output": CITED}]}},
    )
    first = run(o.run(skip=["harvest"], only=["json-writer"]))
    assert {r["item"]: r["status"] for r in first["phases"]["rounds"]} == {"json-writer": "waiting"}
    assert jobs(first) == ["criteria"]  # stage 2 claims it upstream: nothing invented, reviewed or built
    asked = [q for q in first["owner_questions"] if "which make" in q["summary"]]
    assert len(asked) == 1 and asked[0]["evidence"][0]["file"] == SPEC, first["owner_questions"]
    calls = len(fake.calls())
    second = run(orch(toy).run(skip=["harvest"], only=["json-writer"]))
    assert len(fake.calls()) == calls and not jobs(second)  # held for its answer: no agent job
    bhcore.record_answer(o.cfg, asked[0]["id"], "approved makes only", f"{SPEC}:3", ["untestable-requirement"], ["decisions/"], write=True)
    commit_all(toy, "the owner's answer")
    third = run(orch(toy).run(skip=["harvest"], only=["json-writer"]))
    assert {r["item"]: r["status"] for r in third["phases"]["rounds"]} == {"json-writer": "met"}, third["phases"]["rounds"]
    author = [i for i in (json.loads(f.read_text()) for f in (toy / ".brick-harness" / "out" / "jobs").glob("*.input.json")) if i.get("task") == "test_author"]
    assert any("approved makes only" in json.dumps(i["packet"]) for i in author)  # the answer reached its author


def test_a_spec_gap_outside_the_items_passages_goes_back_to_its_author(toy, fake):  # noqa: F811
    o = citing(toy)
    outside = {**GAP, "spec_gaps": [{"passage": "PLAN.md:6", "question": QUESTION}]}
    fake.spec(outputs={"harness-reviewer": {"findings": []}}, files={"harness-builder": {"src/json_writer.py": JSON_WRITER}}, rounds_by_item={"harness-test-author": {"json-writer": [{"output": outside}, {"output": CITED}]}})
    res = run(o.run(skip=["harvest"], only=["json-writer"]))
    assert {r["item"]: r["status"] for r in res["phases"]["rounds"]} == {"json-writer": "met"}
    fed = [json.loads(f.read_text()) for f in (toy / ".brick-harness" / "out" / "jobs").glob("*.input.json")]
    assert any("cites no line of a passage json-writer's packet cites" in json.dumps(i.get("feedback")) for i in fed if i.get("task") == "criteria")  # stage 2's author gets it back
    assert not [q for q in res["owner_questions"] if "which make" in q["summary"]]


def test_each_stage_is_validated_before_the_next_and_each_defect_goes_back_to_its_own_author(toy, fake):  # noqa: F811
    """Decision 0006 (the owner's cycle; the V-model): a criteria defect comes back to the criteria author
    alone; no test is written before the criteria are admitted on main; a test writer's claim that a
    criterion cannot be tested goes back to the criteria author, who decides."""
    o = citing(toy)
    stray = {**CITED, "acceptance": [{**c, "traces_to": ["PLAN.md:6"]} for c in CITED["acceptance"]]}  # traces to no cited passage
    claim = {"test_code": CITED["test_code"], "criteria_defects": [{"criterion": "json-writer-AC1", "evidence": f"it contradicts {SPEC}:3"}]}
    fake.spec(
        outputs={"harness-reviewer": {"findings": []}},
        files={"harness-builder": {"src/json_writer.py": JSON_WRITER}},
        rounds_by_item={"harness-test-author": {"json-writer": [{"output": stray}, {"output": CITED}, {"output": claim}, {"output": CITED}, {"output": CITED}]}},
    )
    res = run(o.run(skip=["harvest"], only=["json-writer"]))
    assert {r["item"]: r["status"] for r in res["phases"]["rounds"]} == {"json-writer": "met"}, " | ".join(jobs(res)) + " || " + " | ".join(f["kind"] + ":" + f["detail"][:200] for f in res["phases"]["rounds"][0]["facts"])
    js = jobs(res)
    assert js[:3] == ["criteria", "criteria", "review"], js  # the program's trace check sent round 1 back, with no review spent
    assert js.index("test_author") > js.index("review")  # tests only after the criteria passed their gate
    admitted = [m for m in git(toy, "log", "--format=%B%x1e", "main").split("\x1e") if m.strip().startswith("brick-harness: packet json-writer")]
    assert admitted and bhcore.trailer(admitted[0], bhcore.REVIEWED) is not None  # stage 2's outcome, admitted on main
    fed = [json.loads(f.read_text()) for f in (toy / ".brick-harness" / "out" / "jobs").glob("*.input.json")]
    crit = [i for i in fed if i.get("task") == "criteria" and i.get("feedback")]
    tests = [i for i in fed if i.get("task") == "test_author" and i.get("feedback")]
    assert any("traces to PLAN.md:6" in json.dumps(i["feedback"]) and f"{SPEC}:" in json.dumps(i["feedback"]) for i in crit)  # the criteria defect, to its author, naming the valid targets
    assert any("cannot be tested as written" in json.dumps(i["feedback"]) for i in crit)  # the test writer's claim, upstream
    assert not any("traces to" in json.dumps(i["feedback"]) for i in tests)  # never to the test writer


def test_an_open_spec_question_on_its_passages_holds_an_item_at_stage_1(toy, fake):  # noqa: F811
    """Stage 1 (decision 0006): an owner question the gaps reader raised on a line the item's packet cites
    holds the item, with no agent job, until it is answered."""
    o = citing(toy)
    line = (toy / SPEC).read_text().splitlines()[2]
    q = {"kind": "contradiction", "tag": "owner-decides", "summary": "the passage contradicts decision 0002", "evidence": [{"file": SPEC, "line": 3, "quote": line}]}
    assert not o.write_gaps([q], "review").get("rejected")
    fake.spec(outputs={"harness-reviewer": {"findings": []}}, outputs_by_item={"harness-test-author": {"json-writer": CITED}}, files={"harness-builder": {"src/json_writer.py": JSON_WRITER}})
    held = run(o.run(skip=["harvest", "gaps"], only=["json-writer"]))
    assert not jobs(held) and not fake.calls()
    gid = next(g["id"] for g in bhcore._gaps_doc(o.cfg)["gaps"] if g.get("source") == "review")
    bhcore.record_answer(o.cfg, gid, "the passage holds; 0002 is about isolation", f"{SPEC}:3", ["contradiction"], ["decisions/"], write=True)
    commit_all(toy, "the owner's answer")
    res = run(orch(toy).run(skip=["harvest", "gaps"], only=["json-writer"]))
    assert {r["item"]: r["status"] for r in res["phases"]["rounds"]} == {"json-writer": "met"}


def test_admitted_tests_are_judged_again_against_criteria_that_changed_since(toy, fake):  # noqa: F811
    """Each stage's outcome holds only for the upstream outcome it was validated against: when the owner's
    ruling joins the packet, the admitted criteria and tests go through their gates again, as they are."""
    o = citing(toy)
    o.cfg.data["max_rounds"] = 1
    fake.spec(outputs={"harness-reviewer": {"findings": []}}, outputs_by_item={"harness-test-author": {"json-writer": CITED}}, files={"harness-builder": {}})
    first = run(o.run(skip=["harvest"], only=["json-writer"]))
    assert bhcore.admitted(toy, bhcore.plan_commit(toy, "json-writer"))
    (q,) = [q for q in first["owner_questions"] if q["summary"].startswith("json-writer: its build")]  # its builder rounds spent
    bhcore.record_answer(o.cfg, q["id"], "approved makes only", f"{SPEC}:3", ["unmet-after-rounds"], ["decisions/"], write=True)
    commit_all(toy, "the owner's ruling")
    second = orch(toy)
    second.cfg.data["max_rounds"] = 1
    res = run(second.run(skip=["harvest"], only=["json-writer"]))
    assert jobs(res)[:3] == ["review", "red_run", "review"], jobs(res)  # criteria, then tests, each re-judged as they are: no author job


def test_a_stuck_item_holds_back_only_the_items_that_depend_on_it(toy, fake):  # noqa: F811
    """No head-of-line blocking: csv-reader's criteria never pass their gate, and json-writer, which does not
    depend on it, is still built in the same run; csv2json, which does, waits."""
    refuse = {"output": {"findings": [{**GATE_FINDING, "where": "PLAN.md:5"}]}}
    fake.spec(
        outputs={"harness-reviewer": {"findings": []}},
        outputs_by_item={"harness-test-author": ACCEPT},
        files={"harness-builder": {"src/json_writer.py": JSON_WRITER}},
        rounds_by_item={"harness-reviewer": {"csv-reader": [refuse, refuse]}},
    )
    res = run(orch(toy).run(skip=["harvest"]))
    status = {r["item"]: r["status"] for r in res["phases"]["rounds"]}
    assert status["csv-reader"] == "stuck" and status.get("json-writer") == "met", status
    assert "csv2json" not in status  # it depends on the stuck item: not started


def test_an_agent_job_that_keeps_failing_on_one_input_is_not_paid_for_again(toy, fake):  # noqa: F811
    """A retry budget per input (SRE): past ``limits.job_attempts`` failures on the same input, the job is
    not started again; the item is reported, and a changed input (or the record removed) starts it."""
    fake.spec(fail=["harness-test-author"])
    for _ in range(2):
        run(orch(toy).run(skip=["harvest"], only=["json-writer"]))
    calls = len(fake.calls())
    third = run(orch(toy).run(skip=["harvest"], only=["json-writer"]))
    assert len(fake.calls()) == calls  # not started a third time
    assert any("failed 2 times on the same input" in str(j.get("error")) for j in third["jobs"])


def test_a_stage_that_spends_its_budget_holds_its_item_for_the_owners_ruling_which_starts_it_again(toy, fake):  # noqa: F811
    """A dead-letter queue with an owner: the same input is never sampled again for another verdict; the
    owner's ruling (bh-answer) joins the packet, so its author and reviewer act on it and the item goes on."""
    refuse = {"output": {"findings": [{**GATE_FINDING, "where": "PLAN.md:5"}]}}
    fake.spec(
        outputs={"harness-reviewer": {"findings": []}},
        outputs_by_item={"harness-test-author": ACCEPT},
        files={"harness-builder": {"src/json_writer.py": JSON_WRITER}},
        rounds_by_item={"harness-reviewer": {"json-writer": [refuse, {"output": {"findings": []}}]}},  # round 2's identical criteria replay round 1's review
    )
    o = orch(toy)
    first = run(o.run(skip=["harvest"], only=["json-writer"]))
    assert {r["item"]: r["status"] for r in first["phases"]["rounds"]} == {"json-writer": "stuck"}
    (q,) = [q for q in first["owner_questions"] if q["summary"].startswith("json-writer: its criteria")]
    assert "the spec line asks for the refusal itself" in q["summary"] and "bh-answer" in q["summary"]
    calls = len(fake.calls())
    run(orch(toy).run(skip=["harvest"], only=["json-writer"]))
    assert len(fake.calls()) == calls  # held for the ruling: not one agent job, nothing sampled again
    bhcore.record_answer(o.cfg, q["id"], "AC1 is right as the plan states it", "PLAN.md:5", ["unmet-after-rounds"], ["PLAN.md"], write=True)
    commit_all(toy, "the owner's ruling")
    third = run(orch(toy).run(skip=["harvest"], only=["json-writer"]))
    assert {r["item"]: r["status"] for r in third["phases"]["rounds"]} == {"json-writer": "met"}
    fed = [json.loads(f.read_text()) for f in (toy / ".brick-harness" / "out" / "jobs").glob("*.input.json")]
    assert any("AC1 is right as the plan states it" in json.dumps(i.get("packet")) for i in fed if i.get("task") == "criteria")  # the ruling reached its author


def test_a_changed_model_is_a_new_input_and_a_failure_with_no_answer_never_spends_the_retry_budget(toy, fake):  # noqa: F811
    """Hermetic cache keys (the model the project picks for a phase is part of the input); and an agent
    job that never answered (its CLI did not start) is infrastructure's failure, never counted."""
    o = orch(toy)
    o.claude = "/nonexistent/claude"
    for _ in range(3):
        o2 = orch(toy)
        o2.claude = "/nonexistent/claude"
        res = run(o2.run(skip=["harvest"], only=["json-writer"]))
    assert not any("failed 2 times" in str(j.get("error")) for j in res["jobs"])  # still started: no answer, no count
    fake.spec(fail=["harness-test-author"])
    for _ in range(2):
        run(orch(toy).run(skip=["harvest"], only=["json-writer"]))
    calls = len(fake.calls())
    run(orch(toy).run(skip=["harvest"], only=["json-writer"]))
    assert len(fake.calls()) == calls  # two answered failures on this input: not paid for again
    o3 = orch(toy)
    o3.cfg.data["models"] = {"test_author": "another"}
    run(o3.run(skip=["harvest"], only=["json-writer"]))
    assert len(fake.calls()) == calls + 1  # another model is another input


def test_a_trace_to_a_ruling_passes_and_a_stray_trace_names_every_valid_target():
    """Traceability (ISO/IEC/IEEE 29148): an owner's ruling (bh-answer, D-n) joins the packet as a requirement,
    so a criterion may trace to its id; a criterion tracing elsewhere is told every valid target (P5), the
    rulings included, so the author is never left to guess (fr8x gh-179 traced to the ruling's source file)."""
    packet = {"constraints": {"decisions": [{"id": "docs/spec.md:3-5", "text": "a\nb\nc"}, {"id": "D-1", "text": "the owner's answer"}]},
              "acceptance": [{"id": "x-AC1", "traces_to": ["D-1"]}, {"id": "x-AC2", "traces_to": ["docs/spec.md:4"]}, {"id": "x-AC3", "traces_to": ["docs/decisions/0050.md:53"]}]}
    out = bhorch.Orchestrator.untraced(packet)
    assert len(out) == 1 and "x-AC3" in out[0], out
    assert "docs/spec.md:3-5" in out[0] and "D-1" in out[0], out[0]


def test_judging_an_outcome_found_as_it_is_never_takes_a_round_from_its_author():
    """A retry budget counts the author's own attempts (SRE): criteria found in the packet (an older run's,
    judged again after a ruling joined) are validated first, and their author still gets every round
    (fr8x gh-179 stopped after one author round, its first spent judging criteria it had not written)."""
    import asyncio

    calls: list[int] = []

    async def author(rnd, feedback):
        calls.append(rnd)
        return {"w": rnd}

    async def validate(work):
        return [] if work == {"w": 2} else [{"id": "x", "error": "bad"}]

    st, work = asyncio.run(bhorch.Orchestrator.rounds(None, "x", 2, author, validate, [], [], {"w": "found"}))
    assert (st, work, calls) == ("admitted", {"w": 2}, [1, 2])
