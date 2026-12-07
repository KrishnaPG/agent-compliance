---
status: accepted
date: 2026-12-07
deciders: owner (KrishnaPG); judged by bh decide
---

# 0006 Four validated stages: spec, criteria, tests, code; each defect back to its author

## Context and Problem Statement

The owner's cycle (2026-12-07):

1. the spec is reviewed for gaps and broken standards;
2. the acceptance criteria are reviewed and stress-tested against the spec;
3. the tests are validated against the criteria;
4. the code is tested against the tests.

An outcome moves forward only when it passes its stage's validation. A defective outcome goes back to the author who made it, to fix before the next stage.

Today the harness does not have these stages.

- **Stages 2 and 3 are one job and one gate.** One test author writes the criteria and their tests together (`agents/harness-test-author.md:16`). One fresh reviewer judges spec, criteria and tests at once (gate loop `harness/lib/bhorch.py:1418`, rule text `tests_review_rules` `:1253`). fr8x gh-179 shows the result:
  - a spec defect (spec 23 AC-12 asks to check a make that hosted terms do not hold);
  - a criteria defect (AC1 asserts a column decision 0036 removes);
  - test defects (source-text greps).

  All three came back as one refusal to one author. That author could not fix the spec, so the gate never converged: about $4.50 over three runs, with no build.
- **Stage 1 has a validator, but no item waits on it.** The gaps reader (`phase_gaps`, `bhorch.py:759`) reports spec gaps to the owner, and items are built regardless.
- **The validator is too broad to be repeatable.** A review of everything at once finds a different subset each run.

Stage 4 already follows the cycle: the measurer validates mechanically, and the builder claims a test defect upstream, to the test author.

## Decision Drivers

- The owner's four-stage cycle, quoted above.
- **The V-model:** IEEE 1012, where each phase's outputs are verified against its inputs before the next phase.
- **ETVX** (entry, task, validation, exit) for each stage.
- **Maker-checker / four-eyes:** nobody grades themselves (spec §0 P6).
- **ISO/IEC/IEEE 29148:** requirement quality (necessary, unambiguous, complete, consistent, verifiable, traceable).
- **ATDD:** criteria settled before tests and code.
- **Spec §0:**
  - G1: quality is caught before and during writing.
  - G4: decisions first.
  - G5: low cost.
  - P3: no agent in the mechanical path.
  - P5: every rejection teaches.
  - P10: no excess.
  - R3: red means a failed assertion.
- **YAGNI.**

## Considered Options

### O1 Keep one combined criteria-and-tests gate (3.0.4)

It mixes three authors' defects in one refusal.

### O2 Admit tests at the round limit with open findings (the earlier draft of this record)

It moves a defective outcome forward, against the owner's cycle.

### O3 Four stages, one small loop, each validator narrow

**One loop for every stage.** The author writes, then the validator checks: mechanical checks first, then a fresh reviewer that judges this artifact against its upstream artifact only. The outcome goes back to the same author with teaching findings, within `limits.gate_rounds`, or forward. A spent budget stops the item for its owner. A downstream author who finds an upstream defect claims it upstream, and the upstream author decides, as builders already claim test defects today.

| Stage | Author | Validator | Upstream claim goes to |
|---|---|---|---|
| 1 spec | owner | gaps reader; an item waits while an open `owner-decides` gap cites a line of its passages | — |
| 2 criteria | criteria author (`harness-test-author`, job `criteria`) | traceability, by the program: every cited passage has a criterion and every criterion traces to one; then a review against the passages only | `spec_gaps`, to the owner (stage 1) |
| 3 tests | test writer (`harness-test-author`, job `test author`) | red by assertion with one test per criterion, by the program; then a review against the admitted criteria only | `criteria_defects`, to the criteria author (stage 2) |
| 4 code | builder | measurer | `test_defects`, to the test writer (stage 3), as today |

**Hop by hop:**

- **The admitted criteria** go into the packet on main, with their review's verdict in the commit (`Reviewed-by`).
- **The admitted tests** go on `bh/<item>`, with their verdict, as today.
- **A stage-1 question** goes from `gaps.json` to `owner_questions`. `bh-answer`'s answer joins the packet's cited passages, so the criteria author's input and its cache key change.
- **Retry:** cached jobs replay.
- **Crash:** each stage resumes from its last published outcome (the packet commit, or the branch's plan or draft).
- **Delete:** an answer deleted brings its question back.

### O4 Validate only stage 4, and review everything at main's entry

This is cheapest, but defects reach the build.

## Notes

- Kept from today's work, as upstream claims and §0 fixes:
  - the program never refuses a builder's claim for its author;
  - an item waiting on its owner lets the run go on;
  - the owner's answer reaches the author.
- The standalone defect fixes landed on their own (commit `a25dcc2`).

## Decision Outcome

Chosen: **O3**, as the judge recommended (`bh decide`, job `1f19760b5092165a`).

- **Rule results:**
  - O2 fails NO-22, PRJ-0005-1 and PR-08 (a defective outcome moves forward).
  - O4 fails NO-22 and PRJ-0005-1.
  - O1 passes its rules but misses the owner's cycle.
- **Owner:** the owner set the cycle (2026-12-07).

The judge's objections, each adopted:

1. **Citations corrected** above.
2. **One writer** (decision 0005). One gate function, given its stage, writes both admitted outcomes: the criteria commit on main and the tests commit on `bh/<item>`. This amends 0005's "the one gate every change to an item's tests passes" to "the one gate every outcome of stages 2 and 3 passes".
3. **One source per rule** (NO-20). The criteria rules are stated once, in the `criteria` job's section; the tests rules once, in the `test author` job's section. The program's traceability check reads the criteria's own `traces_to` and the packet's `constraints.decisions`, never a copy.
4. **Cost:** measured on a gh-179-shaped fixture. The falsifying call below is that test.
5. **OSS considered:** requirement-trace tools (StrictDoc, Doorstop) manage requirement documents and their links. Here the links already exist as two fields of one packet, so the check is a set comparison and nothing is adopted (spec §0 P10). The criteria and tests reviews stay fresh-agent judgements, the only stages no program can judge.
6. **No poll:** a waiting item resumes on the next `bh run` after `bh-answer`.

**Falsifying call (acceptance test):** on a gh-179-shaped fixture, O3 is wrong if any of these happens:

- the spec gap is reported anywhere but `owner_questions`;
- the criteria defect does not come back to the criteria job alone;
- a tests job starts before the criteria have a `Reviewed-by` commit on main;
- the run costs more agent jobs than today's combined gate did.

## Build notes (2026-12-07)

- **Traceability, one direction by the program.**
  - The program checks that every criterion traces to a passage the packet cites. Nothing is invented: a criterion asks only what a passage requires.
  - Coverage, that every requirement of the passages has a criterion, is the criteria reviewer's to judge. A packet also cites context passages, such as a decision record's "standard library only", which no criterion should restate.
  - A packet that cites no passage has its goal as its one requirement, so only its reviewer can trace to it.
- **An upstream decision goes back downstream.** When the criteria author answers a test writer's claim, keeping the criterion or correcting it, the test writer is told which. Without that, its next input is the one it already answered, and the job cache rightly replays the same claim.
- **Criteria written before this decision.** A packet's criteria that were never validated (a 2.4.0 plan's) go through their gate as they are before their author is asked to write. Criteria a combined gate admitted before 3.1.0 (an admitted plan commit) hold.
- **A defect is one more item** (ISO/IEC/IEEE 29119-3, IEEE 1044). Its finder's report (observed, expected, evidence) is in its packet, the criteria author's input. Its expected behaviour goes through stage 2, which also catches a finding that is no defect or is a spec gap. Its regression test goes through stage 3 and must fail on the code it was found in (TDD red first). Its fix goes through stage 4. The finder writes nothing of it (P6). The reviewer's combined `regression_row` job is gone.
- **One loop.** `Orchestrator.rounds` is the one author loop of stages 2 to 4 and of a claim's answer:
  - author, then validate, then back to the same author or forward;
  - a status ends a stage: `waiting` on an upstream claim, `unmet` when a job did not finish;
  - a spent budget is reported by its caller;
  - the budget counts the author's own attempts (an SRE retry budget counts retries): an outcome found as it is, judged again after its upstream changed, is validated first without taking a round from its author *(added, 3.1.2: fr8x gh-179 stopped after one author round)*.
  - a claim past `limits.test_corrections` stops its item with an owner question (a dead letter with an owner), and the corrections are counted per packet, so the owner's ruling, which joins the packet, starts a new budget *(added, 3.1.3: fr8x gh-179 stopped silently, and a ruling could not have lifted the stop)*.
- **Claims chain upstream, stage by stage.** A builder's test defect goes to the test writer (4 → 3), whose criteria defect goes to the criteria author (3 → 2), whose spec gap goes to the owner (2 → 1). Each decision comes back to its claimant.
- **Stage 1 holds.** An unanswered owner question holds an item when it cites a line of a passage the item's packet cites, whoever raised it (the gaps reader, a criteria author). No agent job runs on the item before the answer.
- **A downstream outcome holds only for its upstream.** Admitted tests hold only for the packet they were judged with (their plan commit's `Packet` digest), and admitted criteria only while the packet's last commit is their gate's. An answer that joins the packet sends both through their gates again, as they are, before any author is asked.
- **Token cost.**
  - A candidate commit is content-addressed (its parent's date), so the same work is the same commit and its review a cache hit: a rerun of unchanged work costs no tokens.
  - The program's checks (contract, traceability, red run) run before each review.
  - Each author gets its validator's rules up front.
  - A normal item runs two more agent jobs than in 3.0.4: the criteria author and its review.

## Run properties (audit, 2026-12-07)

Each property is met by a program, never an agent, so none costs a token.

| Property | Standard | How it is met |
|---|---|---|
| Idempotency | idempotency keys; content addressing | an agent job is keyed by everything that shapes its answer: its agent file, schema, input, instruction, and the project's model and effort for its phase (`job_key`; hermetic, as Bazel keys an action by its tool and flags *(added)*); a candidate commit by its content (its parent's date); gaps by stable ids; an answer to the same gap is recorded once; pushes are leased |
| Durability, resume | write-ahead state; Git as the record | every stage outcome is a commit (criteria on main, tests on `bh/<item>`, refused drafts too), pushed; job records are written atomically; a rerun resumes from them |
| Caching (no re-validation of unchanged inputs) | Bazel's action cache | a finished job replays for the same input; a measurement is keyed by ref and plan; an admitted outcome holds while its upstream is unchanged (`Reviewed-by`, `Packet` digest) |
| Retry limits | SRE retry budgets | `limits.gate_rounds` per stage; `max_rounds` per plan commit for the builder; `limits.test_corrections` per item; `limits.job_attempts` per agent-job input, counting only failures where the agent answered (one with no answer is infrastructure's, and runs again), so a job failing on one input is not paid for again *(added)* |
| Progress for stuck or stale items | andon; dead-letter queue with an owner | a stage that spends its budget stops its item with an owner question that holds it and names the last findings (`stop_for_owner`). The owner's ruling, recorded with bh-answer, joins the packet, so its author and validator act on it and the changed input is a new attempt. An unchanged input is never sampled again for another verdict (no rerun-until-green) *(added)*; stale items are measured again; a waiting item resumes on the next run after its answer |
| No head-of-line blocking | Kanban flow; independent work proceeds | an item that is not met reached nothing on main, so the run goes on with the items that do not depend on it; the queue holds its dependents *(added; it used to stop the run)* |
| Bounded cost and time | budgets; timeouts | `budgets.run_tokens`, a USD cap per job, `budgets.job_timeout_s` |
| Observability | structured events | the run report (one fact per event), the run result JSON (statuses, jobs with cost, tokens and durations), SARIF per review |
| Lineage | provenance trailers | each plan commit names its packet (`Packet`, a custody copy) and its verdict (`Reviewed-by`, `Refused-by`); criteria commits name their review; job records name their packet digest |
| Single accountable owner | one writer per artifact | spec: owner; criteria: criteria author through their gate; tests: test writer through theirs; code: builder; packets, branches and state: the program (decision 0005) |
| Concurrency | locks | one harness lock per project; workspace slots by `flock` |
