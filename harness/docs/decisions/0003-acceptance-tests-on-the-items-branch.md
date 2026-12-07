---
status: accepted
date: 2026-12-07
deciders: owner (KrishnaPG)
---

# 0003 Acceptance tests live on the item's branch until the build that passes them merges

## Context and Problem Statement

The program committed each item's acceptance tests to main before the item was built, red by design (the red run, L3). Main's entry check requires every test to pass, so while one item's tests sat red on main, no other change could land (found on fr8x, 2026-12-06: gh-179's tests blocked every merge).

## Decision Drivers

- Continuous integration and trunk-based development (Fowler, "Continuous Integration"; trunkbaseddevelopment.com): main is always green; a change reaches it whole, with its tests.
- GitHub flow / the Git feature-branch workflow: one branch per change, pushed early so the work is on the remote, merged once, then deleted.
- Acceptance test-driven development (Adzic, *Specification by Example*): the tests are written first and fail first, before the code.
- QBC R3/R4: the builder never writes its acceptance tests; the measurer takes them from the plan commit.

## Considered Options

1. Tests on the item's branch `bh/<item>`: the plan commit is its first commit; the builder is handed the branch; one merge brings tests and build to main.
2. Tests on main, marked as expected failures (pytest `xfail(strict=True)`, Cucumber `@wip`): main stays green, but every framework needs its own marker and the program must remove it at merge.

## Decision Outcome

Chosen: **option 1**. It needs no per-framework marker and keeps main's history to whole changes.

- The plan commit is made off the working tree (`bhcore.commit_on_ref`) on the branch `bh/<item>` (`bhpacket.PLAN_REF`) and pushed to `origin` at once, so the test author's work is never only on one machine; a failed push is an error of the run. Only the packet is committed on main.
- The plan commit is read by its subject, `brick-harness: acceptance <item>`, newest first on the branch and off main (`bhcore.plan_commit`), never as the branch tip: a commit a person adds on the branch is never taken as the tests (R4). The build ref is `refs/bh-build/<item>`, so no short name is ambiguous (gitrevisions(7)).
- Once the build merges, the branch is deleted, locally and on `origin`.
- The red run, the builder's clone, the measurer's base (`measure_ref`), the scope and tier diff and the review diff start at the unmerged plan commit (`bhcore.plan_base`).
- A corrected test (a confirmed test defect) is a new commit on the same branch.
- A defect fix's plan commit starts from main with its parent's awaiting build merged in (`on_awaiting`), since the parent's tests are on that build, not on main.
- Every overlay, diff and alone-run of a build reads one answer for its base (`bhcore.plan_base`); a candidate measured outside the orchestrator gets main's guarded paths with its item's plan merged in, as its merge would.
- The merge restores protected paths from main with the plan commit merged in (`bhcore._guard_source`), so the tests the build was measured against reach main with it. An item already green at its plan commit merges that commit as it is.
