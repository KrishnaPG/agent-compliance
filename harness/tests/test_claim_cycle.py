"""Decision 0005: one answer to who may change which path, one test identity, admission read from git.
The paths are shaped like fr8x's (bare-module JUnit
names under a Bazel suite, a narrowed ``protected``, Go and TypeScript tests)."""

import json
import subprocess
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "lib"
PLUGIN = LIB.parents[1]
sys.path.insert(0, str(LIB))

import bhcore  # noqa: E402
import bhpaths  # noqa: E402
from junitparser import TestCase  # noqa: E402
from test_toy import commit_all, git, toy  # noqa: E402, F401

PROTECTED = ["tests/layout/test_gate_*", "db/auction/tests/test_gate_*", "tests/e2e/s1/gates/*"]  # fr8x's narrowed list
ACCEPT = ["tests/acceptance/test_gh_179.py"]


def owner(path, status="M"):
    return bhpaths.owner_of(path, status, PROTECTED, ACCEPT, bhpaths.DEFAULT_EXISTING_TESTS)


def test_one_owner_for_every_path_of_an_fr8x_shaped_project():
    assert owner("src/latest_report.py") == "builder"  # a name with test_ inside is no test
    assert owner("db/auction/deploy/placement.sql") == "builder"
    assert owner("db/auction/tests/test_hosted_agent.py") == "test-author"  # an existing test, changed
    assert owner("db/auction/tests/test_hosted_agent.py", "D") == "test-author"
    assert owner("db/auction/tests/test_new_unit.py", "A") == "builder"  # a test the build adds (TDD)
    assert owner("tests/acceptance/test_gh_179.py", "A") == "test-author"  # the item's acceptance file, always
    assert owner("apps/live-callout/tests/authorizer_test.go") == "test-author"
    assert owner("apps/web/src/core/shapes.test.ts") == "test-author"
    assert owner("db/auction/tests/test_gate_roles.py") == "nobody"
    assert owner(".brick-harness/packets/gh-179.json") == "nobody"


def test_the_hook_refuses_a_builders_edit_of_an_existing_test_with_the_standard_library_only(tmp_path):
    root = tmp_path / "clone"
    (root / ".brick-harness" / "packets").mkdir(parents=True)
    (root / ".brick-harness" / "config.json").write_text(json.dumps({"protected": PROTECTED}))
    (root / ".brick-harness" / "packets" / "gh-179.json").write_text(json.dumps({"id": "gh-179", "verifier": {"acceptance_paths": ACCEPT}}))
    existing = root / "db/auction/tests/test_hosted_agent.py"
    existing.parent.mkdir(parents=True)
    existing.write_text("def test_a():\n    assert 1\n")

    def hook(path):
        ev = {"agent_type": "builder", "tool_name": "Edit", "tool_input": {"file_path": str(root / path)}, "cwd": str(root)}
        p = subprocess.run([sys.executable, "-I", str(PLUGIN / "hooks" / "sg01.py")], input=json.dumps(ev), capture_output=True, text=True, cwd=root)
        assert p.returncode == 0 and "ModuleNotFoundError" not in p.stderr, p.stderr
        return json.loads(p.stdout)

    assert hook("db/auction/tests/test_hosted_agent.py")["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "hookSpecificOutput" not in hook("db/auction/tests/test_new_unit.py")  # a new test is the builder's
    assert "hookSpecificOutput" not in hook("src/latest_report.py")


def test_one_resolver_names_a_claimed_file_and_its_bare_module_case():
    files = ["tests/acceptance/test_gh_179.py", "db/auction/tests/test_hosted_agent.py", "tests/other/test_hosted_agent.py"]
    case = TestCase("test_gh_179_AC1_x", classname="test_gh_179")  # pytest rooted at the test's folder
    assert bhcore.resolve_test("tests/acceptance/test_gh_179.py::test_gh_179_AC1_x", [case], files) == ("tests/acceptance/test_gh_179.py", ("test_gh_179", "test_gh_179_AC1_x"))
    assert bhcore.resolve_test("test_gh_179::test_gh_179_AC1_x", [case], files)[0] == "tests/acceptance/test_gh_179.py"
    assert bhcore.resolve_test("test_hosted_agent::test_a", [], files) == ("", None)  # two files: named by none
    assert bhcore._in_acceptance_files(case, ACCEPT)


def test_admission_is_read_from_the_plan_commit_itself(toy):  # noqa: F811
    head = git(toy, "rev-parse", "HEAD")
    plain = bhcore.commit_on_ref(toy, "refs/heads/bh/x", head, {"tests/acceptance/test_x.py": "def test_x():\n    assert 0\n"}, bhcore.plan_message("x", "x@d"))
    assert not bhcore.admitted(toy, plain)
    reviewed = bhcore.commit_on_ref(toy, "refs/heads/bh/x", head, {"tests/acceptance/test_x.py": "def test_x():\n    assert 0\n"}, bhcore.plan_message("x", "x@d", reviewed="abc"))
    assert bhcore.admitted(toy, reviewed) and bhcore.plan_commit(toy, "x") == reviewed


def test_a_reused_workspace_keeps_its_dependencies_only_while_they_match_their_seal(toy):  # noqa: F811
    def claim():
        return bhcore.workspace(toy, "HEAD")

    with claim() as (_, co):
        lib = co / ".venv" / "lib" / "dep.py"
        lib.parent.mkdir(parents=True)
        lib.write_text("X = 1\n")
        (lib.parent / "__pycache__").mkdir()
        bhcore.seal_kept(co)  # what the install step does once it has run
    with claim() as (_, co):
        assert (co / ".venv/lib/dep.py").read_text() == "X = 1\n"  # sealed and unchanged: reused warm
        assert not (co / ".venv/lib/__pycache__").exists()  # no compiled file outlives its measurement
        bhcore.seal_kept(co)
        (co / ".venv/lib/dep.py").write_text("X = 2\n")  # the measured code changes a dependency
    with claim() as (_, co):
        assert not (co / ".venv").exists()  # changed since its seal: a cold install, never a wrong verdict


def test_the_gate_supersedes_its_own_unadmitted_plan_and_refuses_anything_else(toy):  # noqa: F811
    """A plan commit an older release wrote without a review is superseded (its whole change reviewed
    from the last admitted point); a commit the program did not write is refused (Single-Writer)."""
    head, ref, f = git(toy, "rev-parse", "HEAD"), "refs/heads/bh/x", "tests/acceptance/test_x.py"
    old = bhcore.commit_on_ref(toy, ref, head, {f: "def test_x():\n    assert 0\n"}, bhcore.plan_message("x", "x@d"))  # not yet admitted (as 2.4.0 left one)
    assert bhcore.gate_base(toy, "x", old) == ("", [])  # nothing admitted: the candidate starts from main
    ok = bhcore.commit_on_ref(toy, ref, old, {f: "def test_x():\n    assert 1 == 0\n"}, bhcore.plan_message("x", "x@d", reviewed="d"))
    assert bhcore.gate_base(toy, "x", ok) == (ok, [])
    hand = bhcore.commit_on_ref(toy, ref, ok, {"src/a.py": "A = 1\n"}, "wip by hand")
    assert bhcore.gate_base(toy, "x", hand) == (ok, [hand])


def test_the_plan_message_reader_reads_exactly_what_its_writer_writes():
    """Round trip (one writer, one reader): every message plan_message writes is a plan of its item only."""
    for msg in (bhcore.plan_message("gh-1", "gh-1@d"), bhcore.plan_message("gh-1", "gh-1@d", "the tests of gh-2 corrected"), bhcore.plan_message("gh-1", "gh-1@d", reviewed="r")):
        assert bhcore.is_plan("gh-1", msg) and not bhcore.is_plan("gh-10", msg) and not bhcore.is_plan("gh", msg)
    assert not bhcore.is_plan("gh-1", "wip by hand\n\nbrick-harness: acceptance gh-1\n")  # never read from the body
    refused = bhcore.plan_message("gh-1", "gh-1@d", refused=["AC4 greps the source -> assert the behaviour", "two\nlines"])
    assert bhcore.is_plan("gh-1", refused) and bhcore.refusal(refused) == ["AC4 greps the source -> assert the behaviour", "two lines"]
    assert bhcore.refusal(bhcore.plan_message("gh-1", "gh-1@d", reviewed="r")) is None and bhcore.REVIEWED not in refused


def test_a_finding_that_quotes_a_trailer_never_admits_a_refused_version(toy):  # noqa: F811
    """Trailers are read line-anchored (git-interpret-trailers): a refused version whose finding quotes
    ``Reviewed-by`` is still refused."""
    head, f = git(toy, "rev-parse", "HEAD"), "tests/acceptance/test_x.py"
    msg = bhcore.plan_message("x", "x@d", refused=[f"the test parses {bhcore.REVIEWED}abc from a message"], by="d" * 64)
    sha = bhcore.commit_on_ref(toy, "refs/heads/bh/x", head, {f: "def test_x():\n    assert 0\n"}, msg)
    assert not bhcore.admitted(toy, sha) and bhcore.refusal(msg) and bhcore.plan_commit(toy, "x") == sha


def test_the_program_reads_git_as_it_parses_it_whatever_the_users_config(toy):  # noqa: F811
    """Hermetic tool output: a user's diff.noprefix or color settings never change what the program parses."""
    (toy / "a.py").write_text("x = 1\n")
    commit_all(toy, "a")
    (toy / "a.py").write_text("x = 2\n")
    commit_all(toy, "b")
    git(toy, "config", "diff.noprefix", "true")
    git(toy, "config", "color.ui", "always")
    out = bhcore._git(toy, "diff", "HEAD~1", "HEAD")
    assert "--- a/a.py" in out and "+++ b/a.py" in out and "\x1b[" not in out


def test_every_job_of_the_reviewer_agent_is_read_only(toy):  # noqa: F811
    """Least privilege: whatever job the reviewer agent runs, it gets git's read-only commands, never Bash."""
    import bhorch
    from test_bhorch import orch

    o, checked = orch(toy), 0
    for job, (agent, _) in bhorch.JOBS.items():
        if agent == "harness-reviewer":
            args = o.argv(job, {}, "login")
            tools = args[args.index("--allowedTools") + 1].split(",")
            assert "Bash" not in tools and "Bash(git diff:*)" in tools, (job, tools)
            checked += 1
    assert checked >= 2  # review and regression_row at least
