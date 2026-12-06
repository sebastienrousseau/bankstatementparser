# SPDX-FileCopyrightText: 2026 Sebastien Rousseau <sebastienrousseau@users.noreply.github.com>
# SPDX-License-Identifier: Apache-2.0 OR MIT
"""Suite conformance: the invariants every repository in the family holds.

These files are vendored unchanged into each repository in the suite, so
every one asserts the same things. The canonical copies live in
sebastienrousseau/code-portfolio-compliance under `suite_conformance/`:
change them there, restamp them and roll them out with
`tools/suite_rollout.py`, never here. They are split by theme to keep each
within the suite's 500-line ceiling: this holds versioning, the coverage
gate and the Python floor, and `test_suite_conformance_tooling.py` holds
what every repository ships, its toolchain and its CI. Each file's
`test_this_file_is_the_canonical_copy` fails if a local edit drifts from
its canonical copy.

Each assertion here exists because the suite has already shipped the failure it
describes:

* `iso20022-mcp` 0.0.7 published with `__version__` reading 0.0.6, so a client
  asking the server what it was talking to got the wrong answer.
* `iso20022-mcp[all]` 0.0.6 was unsatisfiable — a floor raised past a sibling's
  cap. Nothing in that repository failed; only the user's `pip install` did.
* `acmt001-mcp` 0.0.7 was bumped in the tree, never tagged, and never
  published, so an advisory fix sat unreleased for ten days.
* `acmt001-lsp` sat at 73% coverage because it had no gate to notice.
* `bankstatementparser` had 43 test files and no CI workflow to run them.

None of these were visible from inside the repository that carried them. That
is the point of a conformance file: it makes the invisible failures loud, in
the pull request, before they reach anybody.
"""

from __future__ import annotations

import hashlib
import os
import re
import sys
from pathlib import Path

import pytest

if sys.version_info >= (3, 11):  # pragma: no cover - version dependent
    import tomllib
else:  # pragma: no cover - version dependent
    # `tomllib` is stdlib only from 3.11, and the suite floor is 3.10.
    import tomli as tomllib

# Normally the repository this file sits in. The environment override runs
# the canonical copy against another repository, from code-portfolio-
# compliance: `SUITE_CONFORMANCE_ROOT=<repo> pytest suite_conformance/`.
# Nothing in CI sets it.
ROOT = Path(
    os.environ.get("SUITE_CONFORMANCE_ROOT")
    or Path(__file__).resolve().parent.parent
).resolve()
PYPROJECT = ROOT / "pyproject.toml"
CHANGELOG = ROOT / "CHANGELOG.md"

SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
HEADING = re.compile(r"^## \[?(\d+\.\d+\.\d+)\]?", re.MULTILINE)

#: The floor every repository in the suite gates at. Raised deliberately and
#: together; a single repository lowering it is the drift this catches.
MINIMUM_COVERAGE = 98

#: Every file the shared invariants are split across. Each one checks its
#: own bytes; this checks that none of them has gone missing, which no
#: check inside a deleted file could make.
SHARED_FILES = (
    "test_suite_conformance.py",
    "test_suite_conformance_tooling.py",
)


def _pyproject() -> dict:
    with PYPROJECT.open("rb") as handle:
        return tomllib.load(handle)


def _poetry() -> dict:
    return dict(_pyproject().get("tool", {}).get("poetry", {}))


def _package_dir() -> Path:
    """The one importable package directory in the repository root."""
    candidates = [
        p
        for p in ROOT.iterdir()
        if p.is_dir()
        and (p / "__init__.py").exists()
        and not p.name.startswith((".", "test"))
        and p.name not in {"docs", "examples", "benches"}
    ]
    assert len(candidates) == 1, (
        f"expected exactly one importable package directory, found "
        f"{[p.name for p in candidates]}"
    )
    return candidates[0]


def _declared_version() -> str:
    poetry_version = _poetry().get("version")
    project_version = _pyproject().get("project", {}).get("version")
    version = poetry_version or project_version
    assert version, "neither [tool.poetry] nor [project] declares a version"
    return str(version)


def _restated_versions() -> dict[str, str]:
    """Every place in the tree that repeats the version number."""
    found = {"pyproject.toml": _declared_version()}
    package = _package_dir()
    for name in ("__init__.py", "constants.py", "_version.py"):
        path = package / name
        if not path.exists():
            continue
        for pattern in (
            r"__version__\s*=\s*[\"']([^\"']+)",
            r"^VERSION\s*=\s*[\"']([^\"']+)",
        ):
            match = re.search(
                pattern, path.read_text(encoding="utf-8"), re.MULTILINE
            )
            if match:
                found[f"{package.name}/{name}"] = match.group(1)
                break
    return found


def _changelog_versions() -> list[str]:
    return HEADING.findall(CHANGELOG.read_text(encoding="utf-8"))


def _addopts() -> str:
    """pytest accepts ``addopts`` as a list or a single string.

    Both forms are in use across the suite. Joining a *string* with
    ``" ".join`` spaces out its characters, so a gate configured the string
    way reads as absent — which is exactly the false positive this helper
    exists to stop.
    """
    ini = _pyproject().get("tool", {}).get("pytest", {}).get("ini_options", {})
    addopts = ini.get("addopts", [])
    if isinstance(addopts, str):
        return addopts
    return " ".join(addopts)


# ---------------------------------------------------------------------------
# Versioning
# ---------------------------------------------------------------------------
def test_the_version_is_semver() -> None:
    version = _declared_version()
    assert SEMVER.match(version), f"version is {version!r}, which is not X.Y.Z"


def test_every_restatement_of_the_version_agrees() -> None:
    """`iso20022-mcp` 0.0.7 shipped with `__version__` reading 0.0.6."""
    found = _restated_versions()
    assert len(set(found.values())) == 1, (
        "the version is restated in several places and they disagree: "
        + ", ".join(f"{where}={what}" for where, what in sorted(found.items()))
    )


def test_the_package_restates_the_version_at_least_once() -> None:
    """A package with no `__version__` cannot report itself to a client."""
    found = _restated_versions()
    assert len(found) > 1, (
        f"{_package_dir().name} declares no __version__; a client asking this "
        f"package what it is has nothing to read"
    )


def test_the_changelog_documents_the_current_version() -> None:
    versions = _changelog_versions()
    assert versions, "CHANGELOG.md has no '## [X.Y.Z]' headings"
    assert _declared_version() in versions, (
        f"CHANGELOG.md has no entry for {_declared_version()}; newest "
        f"documented is {versions[0]} — a release was cut without one"
    )


def test_the_newest_changelog_entry_is_the_current_version() -> None:
    versions = _changelog_versions()
    assert versions[0] == _declared_version(), (
        f"newest CHANGELOG entry is {versions[0]} but the package is "
        f"{_declared_version()}"
    )


def test_changelog_entries_are_ordered_newest_first() -> None:
    versions = _changelog_versions()
    keyed = [tuple(int(part) for part in v.split(".")) for v in versions]
    assert keyed == sorted(keyed, reverse=True), (
        f"CHANGELOG.md entries are out of order: {versions}"
    )


def test_the_changelog_documents_each_version_once() -> None:
    versions = _changelog_versions()
    duplicates = {v for v in versions if versions.count(v) > 1}
    assert not duplicates, (
        f"CHANGELOG.md documents {duplicates} more than once"
    )


# ---------------------------------------------------------------------------
# The coverage gate
# ---------------------------------------------------------------------------
def test_a_coverage_gate_is_configured_and_meets_the_suite_floor() -> None:
    """The floor must hold for a plain local ``pytest``, not only in CI.

    Two things are needed, and most of the suite has only the second:

    * ``--cov`` in ``addopts``, so coverage runs at all. Without it a local
      ``pytest`` measures nothing, the developer sees green, and CI tells
      them otherwise.
    * A floor. Either ``--cov-fail-under`` in ``addopts`` or ``fail_under``
      under ``[tool.coverage.report]`` — pytest-cov honours the latter, so
      the number belongs there and nowhere else. Stating it twice is how
      two values meant to be equal drift apart.

    Most of the suite does enforce a floor from the CI workflow, so this is
    not a hole through which coverage silently falls. `acmt001-lsp` is the
    case that had neither, and sat at 73%.
    """
    addopts = _addopts()
    assert "--cov" in addopts, (
        "no --cov in [tool.pytest.ini_options] addopts, so a local pytest "
        "measures no coverage at all and only CI ever checks"
    )

    inline = re.search(r"--cov-fail-under=([\d.]+)", addopts)
    configured = (
        _pyproject()
        .get("tool", {})
        .get("coverage", {})
        .get("report", {})
        .get("fail_under")
    )
    assert inline or configured is not None, (
        "coverage runs but has no floor: neither --cov-fail-under in "
        "addopts nor fail_under under [tool.coverage.report]"
    )
    gate = float(inline.group(1)) if inline else float(configured)
    assert gate >= MINIMUM_COVERAGE, (
        f"the coverage gate is {gate}%, below the suite floor of "
        f"{MINIMUM_COVERAGE}%"
    )


def test_the_coverage_floor_is_stated_once() -> None:
    """Two copies of the same number is how they stop being the same."""
    inline = re.search(r"--cov-fail-under=([\d.]+)", _addopts())
    configured = (
        _pyproject()
        .get("tool", {})
        .get("coverage", {})
        .get("report", {})
        .get("fail_under")
    )
    if inline and configured is not None:
        assert float(inline.group(1)) == float(configured), (
            f"addopts says --cov-fail-under={inline.group(1)} but "
            f"[tool.coverage.report] says fail_under={configured}"
        )


def test_coverage_measures_branches_not_just_lines() -> None:
    """Line coverage calls a half-tested `if` fully covered."""
    addopts = _addopts()
    branch = (
        _pyproject()
        .get("tool", {})
        .get("coverage", {})
        .get("run", {})
        .get("branch")
    )
    assert "--cov-branch" in addopts or branch is True, (
        "branch coverage is off, so a partly-tested conditional counts as "
        "covered"
    )


# ---------------------------------------------------------------------------
# This file
# ---------------------------------------------------------------------------
CANONICAL_SHA256 = "b742e7fb9757381a5577f9225f28ce0ce3f41ce3a2392932e9ce328913d6a128"  # fmt: skip # noqa: E501


def test_this_file_is_the_canonical_copy() -> None:
    """Vendored, so it can drift. This is what stops it.

    Edit the canonical copy in code-portfolio-compliance (`suite_conformance/`)
    and roll it out. A repository that needs an exemption should say so in its
    own test file, not by quietly weakening the shared one.
    """
    if CANONICAL_SHA256 == "PLACEHOLDER":  # pragma: no cover - pre-rollout
        pytest.skip("canonical hash not yet stamped")
    # Every occurrence of the constant is blanked, not just the assignment:
    # the name also appears in the line below, and normalising one but not
    # the other makes the round-trip asymmetric and the check always fail.
    source = Path(__file__).read_text(encoding="utf-8")
    body = re.sub(
        r"^CANONICAL_SHA256 = .*$",
        "CANONICAL_SHA256 = BLANK",
        source,
        flags=re.MULTILINE,
    )
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    assert digest == CANONICAL_SHA256, (
        "this file has been edited away from the canonical suite copy; "
        "change the canonical one in code-portfolio-compliance "
        "(suite_conformance/) and roll it out"
    )


@pytest.mark.parametrize("name", SHARED_FILES)
def test_every_shared_conformance_file_is_present(name: str) -> None:
    assert (Path(__file__).parent / name).is_file(), (
        f"tests/{name} is missing, so the shared invariants it holds are "
        f"no longer checked in this repository"
    )


def test_the_python_floor_is_at_least_the_suite_floor() -> None:
    """A package supporting *less* than the suite cannot ship with it.

    The floor is 3.10, which 30 of the 32 repositories declare. This
    asserts nothing below that, rather than exactly that: a *higher* floor
    is a compatibility decision somebody made, not a conformance failure,
    and this test is not the place to overrule it.

    One ecosystem does sit higher. `structured-address-fix` and
    `structured-address-fix-mcp` both require >=3.12 — consistently, so it
    reads as deliberate. The consequence is worth knowing rather than
    silently passing: **those two cannot be installed alongside the rest
    of the suite on 3.10 or 3.11.** Whether that is intended is a decision
    for the maintainer; what would be a defect is a floor *below* 3.10, or
    two members of one ecosystem disagreeing.
    """
    from packaging.specifiers import SpecifierSet
    from packaging.version import Version

    raw = str(
        _poetry().get("dependencies", {}).get("python")
        or _pyproject().get("project", {}).get("requires-python", "")
    )
    assert raw, "no Python requirement declared"

    # Poetry's caret form is not PEP 440. `^3.10` means >=3.10,<4.
    spec = raw
    if spec.startswith("^"):
        spec = f">={spec[1:]},<{int(spec[1:].split('.')[0]) + 1}"
    spec = ",".join(spec.split())

    specifier = SpecifierSet(spec)
    assert not specifier.contains(Version("3.9")), (
        f"python {raw} admits 3.9, below the suite floor of 3.10"
    )


def test_the_running_interpreter_is_supported() -> None:
    """Guards against a CI matrix drifting below what the tree claims."""
    assert sys.version_info >= (3, 10)
