---
status: accepted
date: 2026-12-07
deciders: owner (KrishnaPG); judged by bh decide
---

# 0005 Who may change which path in an item's cycle, and the one gate a test change passes

## Context and Problem Statement

An item's cycle has three writers: the builder (code), the test author (the item's acceptance tests, and corrections to tests on a builder's claim) and nobody (gate tests, harness state, packets). Today the answer to "who may write this path" is given in six places, each by its own rule:

- the SG-01 hook refuses a builder's file-tool edit of a protected or acceptance path (`hooks/sg01.py:7-8`);
- the measurer reports changes under `protected` (`harness/lib/bhcore.py:1300`) and, separately, changes to existing tests (`bhcore.py:1316`, patterns `bhcore.py:166`), skipping acceptance files on the assumption that `protected` covers them, which fr8x's narrowed `protected` (gate tests and engine SQL only) does not;
- the claim router in `test_defects` routes any `.py` file present at the build to the item's author (`harness/lib/bhorch.py:1547`), with no ownership check, so a "correction" to a gate test or to production code could reach main;
- the item branch's commits (`bhorch.py:1203`) and the merge's restore of guarded paths (`bhcore.py:2992`, `bhcore.py:3003`) trust the plan commit for whatever it changes.

A test change is gated in three places: `reviewed_tests` before the first build (`bhorch.py:1247`), `reviewed_correction` after a claim (`bhorch.py:1300`), and a call in `met_at_plan` (`bhorch.py:1168`). Rounds are budgeted by two formulas, before the loop and inside it (`bhorch.py:1457`, and the `limit = rnd - 1 + ...` line in the loop), plus a legacy rule. A test's identity (a JUnit case, a claimed `<file>::<name>`, an owner's module) is resolved by three suffix rules (`bhcore.py:1532`, `bhorch.py:357`, the `owners` match in `test_defects`), which twice failed on fr8x's Bazel names (pytest writes the bare module). The default `existing_tests` patterns (`bhcore.py:166`) match non-tests (`*test_*.py` matches `src/latest_report.py`, as fnmatch's `*` crosses `/`) and lock Go and TypeScript tests no claim can name (`bhorch.py:357` parses only `.py::`).

Every defect of the last day came from a real fr8x run, none from the plugin's toy tests. Governing clauses: `docs/spec/quality-by-construction.md:22` (P3, no agent in the mechanical path), `:23` (P4), `:25` (P6, nobody grades themselves), `:36` (R3, acceptance tests by someone other than the builder), `:37` (R4, integrity).

How does the harness decide who may change which path, and through what one gate does every test change pass?

## Decision Drivers

- P3, P4, P6, R3, R4 (above); decisions 0003 (tests on the item branch, main stays green) and 0004 (existing tests are their author's).
- House rule NO-20 (`catalog/rules.toml` `[house.NO-20]`): no fact declared in two places — one definition of path ownership, one gate, one round count, one test identity.
- House rule ID-11 (`[house.ID-11]`): each duty its own identity holding the least it needs.
- NIST SP 800-53 AC-5 (separation of duties) and CM-3 (every change to the baseline is reviewed) (`[standards.NIST-SP-800-53]`); code review of every change (`[standards.SWE-at-Google]`).
- ISO/IEC/IEEE 29119-3 (defect reports carry reproducible evidence) and static testing before execution; ATDD (the tests are their author's, disputes settled against the specification).
- Retry budgets bounded per attempt identity (`[standards.SRE]`); Single-Writer principle (`[standards.Single-Writer]`).
- Measured: fewer code paths and fewer lines than the 2.5.0 work in progress (commit 5a817c9); the cycle proven on a fixture shaped like fr8x (bare-module JUnit names, narrowed `protected`, a non-Python test).

## Considered Options

### O1. Keep the current design (2.5.0 work in progress)

Producer: six ownership rules and three review gates as listed. Carrier: the item branch, the build ref, the measurer's overlay. Reader: the measurer, the merge, the claim router. Retry: each gate and formula re-derives its own state from the job records. Crash: a correction committed before its review (the pre-build loop) sits unreviewed on the pushed branch until the next run's gate. Delete: removing a gate leaves the others inconsistent. Known holes: claims reach non-test paths; acceptance files unguarded under a narrowed `protected`; pattern defaults wrong; two round formulas.

### O2. One ownership function, one test-change gate, one round budget, one test resolver (native to bhcore/bhorch)

- **Ownership.** `bhcore.owner_of(cfg, packet, path, status) -> "builder" | "test-author" | "nobody"`, the only definition: `protected` and harness state are nobody's; the item's acceptance files, and existing test files the project names (`existing_tests`, anchored globs `**/` semantics via pathspec, gitignore syntax, so `*` does not cross `/`), are the test author's for changes and deletions; additions of new test files and everything else are the builder's. Readers: the SG-01 hook (a builder's edit of a non-builder path is refused at once), the measurer (a build commit that changes a non-builder path is `tampered`), the claim router (a claim may only name a test-author path; anything else goes back to the builder with that teaching), and the gate (a test author's commit may only change test-author paths).
- **Gate.** `commit_tests(item, files, message) -> (feedback, met)`, the only writer of test-author paths: (1) refuse any file the ownership function does not give the test author; (2) make the candidate commit off the branch tip; (3) red run at the candidate, measured against the candidate itself (the measurer is told the candidate is the plan, so its overlay is the candidate's tests, never the old plan's); (4) a fresh reviewer judges the candidate's diff against the criteria's spec passages (forced domain, P6); (5) only then the branch moves to the candidate, is pushed, and the job record marks that plan commit reviewed. Callers: the first authoring, a correction on the review's findings, a correction on a builder's claim. `met_at_plan` merges only a plan commit the gate admitted; no separate gate.
- **Rounds.** `rounds_left(item, plan)` over builder job records keyed by the plan commit they ran on; called once per iteration; no legacy rule (a record without a plan commit belongs to a plan that no longer exists and counts against none).
- **Test identity.** `bhcore.resolve_test(name, cases, files)`: one resolver from a JUnit case or a claimed `<file>::<name>` (any language the project's test runner reports) to (file, case), used by the acceptance check, the claim router and the owner match.
- **Next round's base.** The new plan commit with the last build merged in (Git's "update the branch from its base"), always; the plan alone when they conflict.
- Hops: author job → gate → branch (pushed) → builder clone → build ref → measurer (ownership check, overlay from the admitted plan) → review → merge. Retry: every step re-reads the branch and the records keyed by plan commit. Crash: nothing is published before the gate's review, so a crash leaves the branch at the last admitted plan. Delete: removing the claim route leaves the gate and ownership intact.

### O3. Forge-native ownership: CODEOWNERS and required reviews on protected branches

Producer: a CODEOWNERS file naming the test author's paths and required reviews per path on the item branch (GitHub branch protection or rulesets). Carrier: the forge. Reader: the forge at push or pull-request merge. The harness's builds and merges are local (the measurer and main's entry check run on the host), so the forge sees them only at push; and the owner's private repository on its plan cannot enable branch protection (GitHub answers HTTP 403, upgrade required). Retry and crash: the forge's. Delete: remove the file.

### O4. Delete the test-change machinery

The builder may change any test; claims, the gate and the existing-test lock go; the build's review is the only check. Producer: the builder. Reader: the reviewer, once, at the build's review. Fails R3 and P6 by construction.

### O5. Ownership by commit provenance

Each commit on the item branch carries its writer's identity (the program commits for both duties, with a `Duty: builder|test-author` trailer); the measurer checks every commit of the branch: a builder commit may touch only builder paths, a test-author commit only test-author paths. Still needs the one ownership function of O2 to say which paths each duty may touch; adds a per-commit walk to the measurer.

## More Information

Evidence: fr8x gh-179 runs of 2026-12-06 and 2026-12-07 (`.brick-harness-s23/out/jobs/gh-179-*`): the builder's round-3 claim refused for a Bazel bare-module name; its rewrite of `db/auction/tests/test_hosted_agent.py` unflagged; AC1's missing completion step found only after full build rounds.

## Decision Outcome

Chosen: **O2**. The judge (`bh decide`, 2026-12-07, job key `305c129c889f206a`, $0.12) recommends O2; O1 fails NO-20, PR-08 and 0004; O3 is not viable (local merges, HTTP 403 on the owner's plan); O4 fails R3/P6; O5 makes a self-asserted trailer the writer's truth and still needs O2's function. The owner approved the redesign the same day.

The judge's objections, each an acceptance target:

1. **One matcher the hook can import.** The SG-01 hook runs on the standard library only. The path matcher is a stdlib-only module (`harness/lib/bhpaths.py`, glob semantics by `pathlib.PurePath.full_match`, so `*` never crosses `/`; a pattern without `/` matches a file name at any depth, as gitignore does) that bhcore, the measurer, the claim router and the hook all import.
2. **No seventh matcher.** The `test-change` trigger in `bhreview.triggers` is removed; the harness's own reviews of tests are asked for explicitly (`forced`), and a person's branch keeps its review triggers unchanged.
3. **0004's matching updated.** `existing_tests` and `protected` are read with the one matcher; decision 0004 and the config schema say so.
4. **Admission lives in git.** The gate writes the review's verdict into the plan commit it publishes (`Reviewed-by: bh-review <digest>` trailer); "this plan commit was reviewed" is read from the commit, never from a job record, and the gate is the only writer of such a commit.
5. **ID-11, recorded gap.** Both duties' commits are the program's (`bh`), and the builder runs as the operator (decision 0002, O4); a per-duty credential is not provided. The owner accepted that boundary in 0002.
6. **Measured.** The redesign is met only with fewer production lines than the 2.5.0 work in progress (commit 5a817c9) and with the cycle passing on a fixture shaped like fr8x (bare-module JUnit names, narrowed `protected`, a non-Python test).

Falsifying call (an acceptance test): on the fr8x-shaped fixture, the SG-01 hook refuses a builder's edit of an existing test (as `db/auction/tests/test_hosted_agent.py`) with no import error, and `owner_of` answers `builder` for `src/latest_report.py` and `test-author` for the bare-module test file. O2 is wrong if either fails.

## Follow-ups (owner, 2026-12-07)

Found by the critical review of O2 as built, each fixed in the design it belongs to:

- **Criteria and tests are one specification** (ATDD: the examples are the specification). The gate's reviewer judges the criteria against their spec passages (each states a requirement the passages make, together they cover the item's goal, none asks for more) with the tests; the packet reaches main only once the gate admits its tests.
- **The item's branch has one writer, the gate** (Single-Writer principle). The gate refuses to build on a branch whose commits since main are not its own admitted plan commits or the program's merges of an awaiting build (`bhcore.foreign_commits`).
- **What a round carries is decided by the ownership rule.** The next round's base is the plan commit plus only the builder's own changes from its last build (`carry_build`); the test author's and protected paths stay as the plan has them.
- **The author's decision travels back.** On a claim the author returns `decision` (verdict, the spec passage it rests on, the reason); the builder reads it, so a refused claim answers rather than repeats.
- **One correction budget per item** (`limits.test_corrections`, a retry budget per item, SRE), whatever test is claimed; past it the item stops for its owner.
- **Measurements reuse their workspace** (a CI runner's persistent workspace, cleaned per job): a slot claimed by flock, reset by `git checkout --force` and `git clean -ffdx`, keeping only the dependency folders the install step reconciles with the lockfiles. Measured on fr8x gh-179 before the change: 286 s per measurement (install 50 s, `just test` 164 s with every unchanged suite a Bazel cache hit, the base comparison about 70 s), the cost being a cold workspace per measurement. Each measurement now records its phase timings.
- **Models by task**: each agent names a model tier alias in its frontmatter (the most capable tier for the reviewer, judge and planner; the middle tier for the builder, test author and gaps reader; the fastest tier for the harvester), so a new model release needs no change; a project may override per phase (`models.<phase>`).
- **Second review of the cycle as built** (owner, 2026-12-07), each a named practice:
  - *Red first* (TDD): a correction on a builder's claim must leave the item's tests failing with no build; one that lets them pass is refused before it is published, and the met-at-plan verdict is recorded only by the caller that acts on it.
  - *A test is judged by its own specification* (ATDD): a claim on another packet's acceptance test goes to that packet's criteria and spec passages (`governing`), never the claiming item's; the correction still lands on the claiming item's branch, the suite that runs it.
  - *One answer per fact* (NO-20): `tests/` left the default `protected` list, which contradicted the default `existing_tests` (0004); a project protects its own gate tests by name.
  - *YAGNI*: removed the run-time check of the 3.0.0 pattern change (a SemVer major and its release note carry it; fr8x's lists were checked once, nothing narrowed), the syntax-tree comparison of a correction (the author's `decision` is the one answer; unchanged bytes are no correction), and the temporary review and carry refs (a candidate commit's id is enough).
  - *Verified cache restore* (owner's choice over an ephemeral workspace per measurement, SLSA Build L3): a reused workspace keeps `.venv` and `node_modules` only while they match the SHA-256 seal the install step wrote beside the workspace; any change since, by the measured code or anyone, costs a cold install, and bytecode caches are removed at every claim. Bazel's own cache is digest-checked and needs none. The seal is outside the measured tree but under the same operator account (the ID-11 gap above).
  - *Single-Writer, with supersession* (3.0.1): the gate builds a candidate on the branch's last admitted point (`bhcore.gate_base`); the program's own unadmitted plan commits above it (an older release's) are superseded and their whole change is reviewed, never an empty diff; any other commit is refused. A superseding push is `--force-with-lease` over the tip the gate read.
  - *One writer, one reader* (3.0.3, NO-20; contract testing): a plan commit's message is written only by `bhcore.plan_message` and read only by `is_plan` and `refusal`; tests make plan commits through the writer, and an upgrade test starts from a branch exactly as 2.4.0 left it.
  - *Draft pull request* (3.0.3): a version the gate refuses is published on the item's branch with its findings (`Refused-by`), durable and never built on (`plan_commit` reads the newest admitted plan first); the next run's author resumes from it and its findings. The gate's authoring rounds are their own retry budget, `limits.gate_rounds` (default 2), apart from the builder's `max_rounds` (SRE: one budget per attempt kind).
  - *Defect reports carry their evidence* (3.0.4, ISO/IEC/IEEE 29119-3): the review log keeps each finding whole beside its capped teaching line (QBC-55's cap is for prompt lines); the gate gives the test author, and a refused version's commit, the findings whole. A refused version's `Refused-by` names what refused it (the review's digest, or the red run).
