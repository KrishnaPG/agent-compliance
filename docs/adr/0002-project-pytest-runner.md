---
status: proposed
date: 2026-12-05
deciders: KrishnaPG (owner)
---

# 0002. How the measurer starts a project's pytest

## Context and Problem Statement

On main (`cc9c645`), the measurer starts pytest for a project in four places: the test entry when the project's entry is plain pytest (`harness/lib/bhcore.py:1575`, `_test_cmd`), a single test run alone (`harness/lib/bhcore.py:1635`, `run_alone`), the canary (`harness/lib/bhcore.py:1402`, `_canary_into`) and the inferred config command (`harness/lib/bhinfer.py:174`, `test_run`). On main they disagree: the first two start `sys.executable -m pytest` (the harness's own interpreter), the last two `python -m pytest` (whatever `python` the host has on PATH). Neither carries pytest in production: `bin/bh:4` and `bin/bh-measure:4` declare no pytest, and the jail (`bhcore._jail`) hides `/tmp` and passes the host PATH, so `python` is a host accident (on the development host, mise's 3.14 without pytest, or no `python` at all). They pass only inside the plugin's own runner (`harness/run_tests.py:5` adds `pytest==9.2.0`). Defects: #18 (canary never runs in a uv project), #19 (26 suite tests red on main, same cause). A canary that produced no JUnit case is reported `tampered: the canary test passed`; how that is reported is a separate question (it does not depend on the runner) and is out of scope here. The fix branch for #18 (`fix-17-jail-runtime-dir`, round 1 of this record) already routes all four through `bhinfer.pytest_run`, with a non-uv fallback to `sys.executable` whose docstring claims the harness interpreter carries pytest; that claim is false (`bin/bh:4`) and is what this record settles.

Governing clauses: `docs/spec/quality-by-construction.md:37` (R4: the measurer checks a canary and records tampering), `:112` (QBC-16: one test entry used by humans and agents alike), `:17` (G6: works in any project on day one), `:28` (P9: convention over configuration, inference from standard files).

Question: for a project, which pytest does the measurer start for the test entry, a test run alone and the canary, and what happens when the project has none?

## Decision Drivers

- QBC-16 and G2: the measured run starts the same pytest a human's `just test` / `pytest` would, the project's own.
- R4: the canary runs in every measured run, under the same pytest as the project's tests.
- G6, P9: works in any project on day one, from its standard files, with no plugin-specific setup.
- NO-20: the runner is decided in exactly one place.
- LC-25: exact pins; the plugin's pins stay in one place (`harness/run_tests.py` header is the suite's one pin source).
- The seal: no network inside the jail; whatever runs sealed is installed by the open `prepare` step (`bhcore.py:1522`).

## Considered Options

- **O1. Keep the current design.** `_test_cmd`/`run_alone` use `sys.executable -m pytest`; the canary and `test_run` use `python -m pytest`.
  - Producer: the host's PATH and the harness's script env. Carrier: the command line. Reader: the jail's shell.
  - Retry: same result. Crash: n/a. Delete: n/a. In production neither command has pytest unless the host happens to provide it; the canary is reported as tampering.

- **O2. Native to the current owner (uv): one function `bhinfer.pytest_run`.** A project whose install comes from `uv.lock` runs `uv run pytest` (its own `.venv`, synced by `prepare`). Any other project runs `uv run --no-project --with pytest==<pin> pytest`, the pin read from the plugin's one pin source; `prepare` (open) runs the same command with `--version` first so uv's cache holds it, and the sealed run finds it offline (`UV_OFFLINE=1`).
  - Producer: the project's `uv.lock` or the plugin's pin. Carrier: uv's cache (filled open) and the command line. Reader: `uv run` in the jail.
  - Retry: idempotent (cached). Crash mid-fill: the next `prepare` refills. Delete of the cache: the next `prepare` refills; a sealed run without it fails as `canary did not run` with uv's offline error.

- **O3. The harness's environment carries pytest.** Add `pytest==<pin>` to the script dependencies of `bin/bh` and `bin/bh-measure`; every non-uv project runs `sys.executable -m pytest`; a uv project runs `uv run pytest`.
  - Producer: the plugin's script headers. Carrier: uv's script environment (outside `/tmp`, read-only in the jail). Reader: the jail's shell.
  - Retry: idempotent. Crash: n/a. Delete of the script env: rebuilt by `uv run --script` on the next `bh` start (needs network then, as today).
  - The pin then lives in three headers and `run_tests.py` unless they are generated from one source.

- **O4. Delete the fallback.** The measurer starts only the project's own pytest: `uv run pytest` in a uv project, the project's test entry otherwise; the canary runs only where the project has a pytest (a uv project or a test entry that names one). A project with neither gets a setup gap in teach form ("declare your test environment"), never a fallback runner.
  - Producer: the project's own files. Carrier: the command line. Reader: the jail's shell.
  - Retry: same result until the project declares one. Crash: n/a. Delete: n/a.

- **O5. The project's own pytest first; a checkout-local pinned one only where the project declares none.** One function decides it (`bhinfer.pytest_run`, the four call sites):
  1. A uv project whose `uv.lock` contains `pytest` runs `uv run --frozen pytest` (its own `.venv`, filled by `env_setup` or the inferred `uv sync`). Whether `uv.lock` contains pytest is read from the lockfile (`tomllib`), so a uv project that does not declare pytest never falls through to a host pytest.
  2. Any other project: `prepare` always (after `env_setup` or the inferred install, not replaced by either) creates `<checkout>/.bh-pytest` with `uv venv` and `uv pip install pytest==<pin>`, open, before the seal; the sealed command is `<checkout>/.bh-pytest/bin/python -m pytest`. The environment is inside the checkout, the one writable path of the jail (`bhcore.py:457`), so no cache needs to cross the seal. The pin has one source: the PEP 723 header of `harness/run_tests.py`, read by one function that the suite's `suite_pin` fixture and `prepare` both call (NO-20, LC-25). Such a project's own imports beyond pytest are absent, so its tests that need them fail red with their import error, taught as "declare a test environment (a uv.lock with pytest, or a test entry)"; the canary imports nothing and runs.
  - Producer: the project's `uv.lock`, else the plugin's one pin. Carrier: the checkout's `.venv` or `.bh-pytest` (made open by `prepare`). Reader: the jail's shell.
  - Retry: `prepare` is idempotent (`uv venv` over an existing one is replaced; install is pinned). Crash mid-`prepare`: the measurement stops with `prepare`'s error (`bhcore.py:1545`), nothing sealed runs. Delete: the checkout is thrown away after each measurement, so the next one recreates it; no state outside the checkout.

## Decision Outcome

Judge (`bh decide`, job key `9a0e2fcb24ec93b3`; round 1 before O5 was added: `7a918536c3ded936`): **no option qualifies**; the result names **O1** only as the rule's fallback, not as a working end state (#18 and #19 stay open under it). Status stays `proposed`: every option fails QBC-16 or G6 for a Python project that declares no uv-locked pytest, so what the plugin promises such a project (run it with a plugin-supplied pytest as a stated limit, or require the project to declare its test environment) is the owner's scope decision.

| Option | Verdicts |
|---|---|
| O1 | QBC-16 fail, G2 fail, R4 fail, G6 fail, P9 unknown, NO-20 fail, LC-25 pass |
| O2 | QBC-16 fail, G2 fail, R4 fail, G6 fail, P9 unknown, NO-20 pass, LC-25 unknown, NO-05 pass, NO-15 unknown, PF-09 pass, LC-26 pass |
| O3 | QBC-16 fail, G2 fail, R4 unknown, G6 unknown, P9 unknown, NO-20 fail, LC-25 unknown, NO-05 pass, NO-15 pass |
| O4 | QBC-16 unknown, G2 unknown, R4 fail, G6 fail, P9 unknown, NO-20 pass, LC-25 pass, NO-15 pass |
| O5 | QBC-16 fail, G2 fail, R4 unknown, G6 fail, P9 unknown, NO-20 pass, LC-25 unknown, NO-05 pass, NO-15 unknown, NO-30 unknown, PF-09 pass, LC-26 pass, CF-01 pass |

**Objections (acceptance targets of whichever option is adopted):**

1. No option is free of a fail, so O1 (keep main's design) is named only by the job's rule. It is not a fix: #18 and #19 stay open -> amend O5 as below and judge it again.
2. "Current design" means main (record line 11). This worktree already routes the calls through pytest_run with a sys.executable fallback and a false docstring (harness/lib/bhinfer.py:169-176; bin/bh:4 has no pytest) -> keeping O1 must not be read as approving that branch.
3. O5 rule 2 breaks poetry, requirements.txt or env_setup projects that have their own pytest and dependencies: they run in .bh-pytest and fail on imports (record line 47; bhinfer.py:29, bhcore.py:1540-1541) -> use the pinned fallback for the project's tests only where the project declares no environment at all. O2 and O3 share this fault.
4. O5 with a `just test` or `make test` entry: the recipe runs one pytest and the canary another (bhcore.py:1576-1582, 1403), so driver R4 'same pytest' is not met -> state this limit in the record, or run the canary through the same environment the recipe uses.
5. O5 rule 1: a package listed in uv.lock may be only in an extra or a non-default group, so it is not installed and `uv run pytest` can fall back to a host pytest on PATH -> run `uv run --frozen python -m pytest`, which cannot fall back and needs no lockfile parsing.
6. O5 rule 2 says 'any other project', which includes node projects: each prepare would create a Python environment and need the network (record line 47; bhinfer.py:32-35) -> limit it to language python.
7. O5 `uv pip install` names no link mode. The harness requires copy so a sealed test cannot rewrite the host cache through a hardlink (bhinfer.py:39-46) -> pass --link-mode=copy.
8. O5 `<checkout>/.bh-pytest/bin/python` is not available to pytest_run(facts): test_run is built at config load with no checkout (bhcore.py:278), and the canary's cwd is tests/ (bhcore.py:1401, 2080), so a relative path breaks -> use an absolute path through the {workdir} template (bhcore.py:91) or an env variable set by prepare.
9. O5 adds a prepare step for non-uv projects. If it is recorded as an env_setup run, test_one_prepare.py:30 (runs[:2] == ['env_setup','test']) changes for its non-uv toy -> decide how the step is recorded without editing that assertion.
10. O2 as written cannot work sealed: the jail sets XDG_CACHE_HOME=/tmp/.cache over a tmpfs /tmp (bhcore.py:460-461), so `uv run --with` does not see the cache prepare filled unless UV_CACHE_DIR is set -> do not choose O2 without carrying the cache across the seal.
11. O2 and O5 pin only pytest itself. Its dependencies (pluggy, iniconfig, packaging and others) resolve unpinned at install time (LC-25) -> install from a hashed or locked requirement set derived from the one source.
12. O4 leaves no canary in a project that declares no pytest, against R4 'every measured run' and G6 (record lines 41-42). Its `uv run pytest` can also reach a host pytest when the project has none.
13. The record's claim that `uv venv` replaces an existing environment was not verified; newer uv versions may require --clear -> check it where measure_item reuses a workdir (bhcore.py:597).

**Falsifying calls:**

- O1 (keep current): on main, run `env PATH=<dir with sh, git, uv, bwrap and a python without pytest>:/usr/bin:/bin bin/bh-measure --config <stdlib-only non-uv python project>/.brick-harness/config.json`. If junit.xml holds a failed test_bh_canary and no 'No module named pytest' appears, the claim that O1 is broken is false. The expected result is 'No module named pytest' with no canary case.
- O5 rule 1, before re-judging: in a uv project with pytest only in an optional extra, after `uv sync --locked`, run `PATH=<dir with a foreign pytest>:$PATH uv run --frozen pytest --version`. If the foreign pytest answers, rule 1 as written falls through to the host.
- O5 rule 2, before re-judging: in a requirements.txt project whose env_setup installs requests and pytest into .venv, with a test that imports requests, run the O5 sealed command `<checkout>/.bh-pytest/bin/python -m pytest -q`. A pass would disprove the QBC-16 fail; ModuleNotFoundError confirms it.
