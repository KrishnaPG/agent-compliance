---
status: accepted
date: 2026-12-07
deciders: owner (KrishnaPG)
---

# 0004 A build may add tests but never change or delete an existing one

## Context and Problem Statement

The measurer guarded only a project's `protected` paths and the item's acceptance tests. A project that narrows `protected` so builders can add tests in its test folders (fr8x: gate tests only) left every other existing test editable by the builder: fr8x gh-179's builder rewrote an assertion in `db/auction/tests/test_hosted_agent.py` to fit its code, and nothing flagged it. The measurer caught only dropped tests and more skips, never a weakened assertion.

## Decision Drivers

- Separation of duties (four-eyes; NIST SP 800-53 AC-5): who writes the code does not also change the checks that judge it.
- Test independence (ISO/IEC/IEEE 29119, ISTQB): tests are written and changed independently of the code under test.
- TDD (Beck): a builder adds the tests its own code needs; an existing test changes only when the requirement changes.
- ATDD: the tests are the test author's; a builder that finds one wrong says so (decision 0003's claim route).

## Decision Outcome

- `existing_tests` (config; default the common test folders and test-file names of pytest, go test, Jest and Vitest) names the test files whose existing content only the test author changes. For a build (a commit with the program's Packet trailer) and for the builder's own `bh check`, a change or deletion of one is `tampered`, with its teaching sent back to the builder; an added test is allowed. A person's branch is unaffected: its review decides.
- When the item's goal contradicts an existing test, the builder claims it in `test_defects` as `<file>::<name>`; the item's own test author gets that file and corrects only what the goal changes, on the item's branch, or keeps it (the claim is refused).
- `protected` keeps its meaning: paths no build may change or add to.
