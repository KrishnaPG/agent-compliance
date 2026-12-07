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
- Acceptance test-driven development (Adzic, *Specification by Example*): the tests are written first and fail first, before the code.
- QBC R3/R4: the builder never writes its acceptance tests; the measurer takes them from the plan commit.

## Considered Options

1. Tests on the item's branch: the plan commit is the first commit of the item's line of history, `refs/bh-plan/<item>`; the build is made on it; one merge brings both to main.
2. Tests on main, marked as expected failures (pytest `xfail(strict=True)`, Cucumber `@wip`): main stays green, but every framework needs its own marker and the program must remove it at merge.

## Decision Outcome

Chosen: **option 1**. It needs no per-framework marker and keeps main's history to whole changes.

- The plan commit is made off the working tree (`bhcore.commit_on_ref`) on `bhpacket.PLAN_REF` (`refs/bh-plan/<item>`); only the packet is committed on main. It is a program-only ref, like `refs/bh-build/` and `refs/bh-awaiting/` (tool-managed hidden refs, as Gerrit's `refs/changes/`): `bh/<item>` is the branch a builder or person pushes, and a merge must never trust it as the plan. The build ref moved to `refs/bh-build/<item>` so no short name is ambiguous (gitrevisions(7)).
- The red run, the builder's clone, the measurer's base (`measure_ref`), the scope and tier diff and the review diff start at the unmerged plan commit (`bhpacket.plan_base`).
- A corrected test (a confirmed test defect) is a new commit on the same branch.
- A defect fix's plan commit starts from main with its parent's awaiting build merged in (`on_awaiting`), since the parent's tests are on that build, not on main.
- Every overlay, diff and alone-run of a build reads one answer for its base (`bhcore.plan_base`); a candidate measured outside the orchestrator gets main's guarded paths with its item's plan merged in, as its merge would.
- The merge restores protected paths from main with the plan commit merged in (`bhcore._guard_source`), so the tests the build was measured against reach main with it. An item already green at its plan commit merges its branch as it is. The branch is deleted once merged.
