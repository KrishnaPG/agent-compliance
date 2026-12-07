"""The one path matcher of the harness (decision 0005): standard library only, so the builder's hooks
import it as bhcore does. Glob semantics (``pathlib.PurePath.full_match``): ``*`` never crosses ``/``,
``**`` spans folders; a pattern ending in ``/`` covers everything under that folder; a pattern with no
``/`` matches a file name at any depth, as gitignore does."""

from __future__ import annotations

from pathlib import PurePosixPath


def matches(path: str, patterns: list[str]) -> bool:
    p = PurePosixPath(path)
    for pat in patterns:
        if pat in (".", "", "./"):
            return True
        if pat.endswith("/"):  # a folder: everything under it
            pat = pat + "**"
        elif not any(c in pat for c in "*?[") and path.startswith(pat + "/"):  # a plain folder name
            return True
        if path == pat or p.full_match(pat if "/" in pat else f"**/{pat}"):
            return True
    return False


# Test files whose existing content only the test author changes (decision 0004): the common test
# folders and file names of pytest, go test, Jest and Vitest. A project names its own in `existing_tests`.
DEFAULT_EXISTING_TESTS = ["**/tests/", "**/test/", "test_*.py", "*_test.py", "*_test.go", "*.test.*", "*.spec.*"]
# What nobody in an item's cycle changes (a project names its own in `protected`, its gate tests among
# them). Tests are not listed: an existing test is its author's (`existing_tests`, decision 0004) and a
# test a build adds is the builder's, so one list answers for tests, never two that disagree.
DEFAULT_PROTECTED = [
    "conftest.py",
    "pytest.ini",
    "tox.ini",
    "mypy.ini",
    "ruff.toml",
    ".ruff.toml",
    "pyproject.toml",
    "tsconfig*.json",
    ".sqlfluff",
    ".eslintrc*",
    "eslint.config.*",
    ".oxlintrc*",
    "justfile",
    "Makefile",
    ".brick-harness/ratchet.json",
    ".brick-harness/baselines/",
    ".brick-harness/packets/",
    ".brick-harness/result.json",
    ".brick-harness/out/",
    "out/*/*/result.json",
    "holdout_files/",
    "sitecustomize.py",
    "usercustomize.py",
]
STATE = ".brick-harness/"  # the harness's own state in a project: nobody's in a build


def owner_of(path: str, status: str, protected: list[str], acceptance: list[str], existing: list[str]) -> str:
    """Who may change ``path`` in an item's build (decision 0005), the harness's one answer, in this order:
    ``test-author`` for the item's acceptance files wherever they sit; ``nobody`` for the project's
    protected paths and the harness's state; ``test-author`` for an existing test changed or deleted
    (``status`` M, D or T); else ``builder`` (code, and a test it adds: TDD)."""
    if matches(path, acceptance):  # the item's own tests: their author writes them, wherever they sit
        return "test-author"
    if matches(path, [*protected, STATE]):
        return "nobody"
    if status[:1] in ("M", "D", "T") and matches(path, existing):
        return "test-author"
    return "builder"
