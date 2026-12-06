# SPDX-FileCopyrightText: 2026 Sebastien Rousseau <sebastienrousseau@users.noreply.github.com>
# SPDX-License-Identifier: Apache-2.0 OR MIT
"""Suite conformance: what every repository ships, its toolchain and its CI.

Vendored unchanged into each repository in the suite, alongside
`test_suite_conformance.py`, whose docstring carries the history behind
these checks. The canonical copy lives in
sebastienrousseau/code-portfolio-compliance under `suite_conformance/`:
change it there, restamp it and roll it out with `tools/suite_rollout.py`,
never here. `test_this_file_is_the_canonical_copy` fails if a local edit
drifts from the canonical copy.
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

#: Files every repository ships. A user landing on any one of these
#: repositories should find the same things in the same places.
REQUIRED_FILES = (
    "README.md",
    "CHANGELOG.md",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "LICENSE",
)

#: Directories every repository ships. `benches/` is here because a
#: performance regression is the one kind that passes every test.
REQUIRED_DIRS = ("docs", "examples", "benches", "tests")


def _pyproject() -> dict:
    with PYPROJECT.open("rb") as handle:
        return tomllib.load(handle)


def _poetry() -> dict:
    return dict(_pyproject().get("tool", {}).get("poetry", {}))


def _is_poetry() -> bool:
    """26 of the 32 repositories build with poetry-core, six with hatchling.

    The two put the same facts in different places, so everything below reads
    through these helpers rather than assuming a layout. Unifying the backends
    would be a larger change than this file is entitled to make.
    """
    backend = _pyproject().get("build-system", {}).get("build-backend", "")
    return "poetry" in backend


def _declared_dependencies() -> dict[str, object]:
    """Runtime dependencies, keyed by name, in whichever layout is in use."""
    if _is_poetry():
        deps = dict(_poetry().get("dependencies", {}))
        deps.pop("python", None)
        return deps
    from packaging.requirements import Requirement

    out: dict[str, object] = {}
    for raw in _pyproject().get("project", {}).get("dependencies", []):
        requirement = Requirement(raw)
        out[requirement.name] = str(requirement.specifier)
    return out


def _dev_tools() -> set[str]:
    """Names of the declared development tools, in whichever layout."""
    if _is_poetry():
        groups = _poetry().get("group", {})
        names: set[str] = set()
        for group in groups.values():
            names |= set(group.get("dependencies", {}))
        return names
    from packaging.requirements import Requirement

    optional = _pyproject().get("project", {}).get("optional-dependencies", {})
    names = set()
    for entries in optional.values():
        for raw in entries:
            names.add(Requirement(raw).name)
    for group in _pyproject().get("dependency-groups", {}).values():
        for raw in group:
            if isinstance(raw, str):
                names.add(Requirement(raw).name)
    return names


def _dev_spec(tool: str) -> str:
    """The version constraint declared for a development tool."""
    if _is_poetry():
        return _poetry_dev_spec(tool)
    from packaging.requirements import Requirement

    for raw in _pep621_dev_requirements():
        requirement = Requirement(raw)
        if requirement.name == tool:
            return str(requirement.specifier)
    return ""


def _poetry_dev_spec(tool: str) -> str:
    """`_dev_spec` for poetry: the first dependency group declaring it."""
    for group in _poetry().get("group", {}).values():
        dependencies = group.get("dependencies", {})
        if tool in dependencies:
            raw = dependencies[tool]
            spec = raw if isinstance(raw, str) else raw.get("version", "")
            return ",".join(str(spec).split())
    return ""


def _pep621_dev_requirements() -> list[str]:
    """Development requirement strings: optional extras, then groups."""
    pyproject = _pyproject()
    optional = pyproject.get("project", {}).get("optional-dependencies", {})
    found = [raw for entries in optional.values() for raw in entries]
    for group in pyproject.get("dependency-groups", {}).values():
        found.extend(raw for raw in group if isinstance(raw, str))
    return found


# ---------------------------------------------------------------------------
# What every repository ships
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("name", REQUIRED_FILES)
def test_the_repository_ships_the_expected_file(name: str) -> None:
    assert (ROOT / name).is_file(), (
        f"{name} is missing; every repository in the suite carries one so a "
        f"reader finds the same things in the same places"
    )


@pytest.mark.parametrize("name", REQUIRED_DIRS)
def test_the_repository_ships_the_expected_directory(name: str) -> None:
    path = ROOT / name
    assert path.is_dir(), f"{name}/ is missing"
    assert any(path.rglob("*")), f"{name}/ exists but is empty"


def test_benches_are_runnable_python() -> None:
    """A benchmark nobody can run is documentation with a misleading name."""
    scripts = sorted((ROOT / "benches").rglob("*.py"))
    assert scripts, "benches/ contains no Python"
    for script in scripts:
        source = script.read_text(encoding="utf-8")
        compile(source, str(script), "exec")


def test_examples_are_runnable_python() -> None:
    scripts = sorted((ROOT / "examples").rglob("*.py"))
    assert scripts, "examples/ contains no Python"
    for script in scripts:
        compile(script.read_text(encoding="utf-8"), str(script), "exec")


# ---------------------------------------------------------------------------
# Toolchain
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("tool", ["ruff", "mypy", "pytest", "pytest-cov"])
def test_the_toolchain_is_declared(tool: str) -> None:
    """CI installing a tool the tree does not declare is how versions drift.

    `black` is deliberately not in this list. The suite formats with two
    tools — black in most repositories, `ruff format` in the rest — and
    requiring one would force a formatter change on repositories that chose
    the other. `test_a_formatter_is_configured` checks that *some* formatter
    is set up; this checks the tools every repository genuinely shares.
    """
    assert tool in _dev_tools(), (
        f"{tool} is not declared as a development dependency, so CI installs "
        f"a version the tree says nothing about"
    )


def test_a_formatter_runs_somewhere() -> None:
    """Either formatter is fine; none is not.

    Configuration in `pyproject.toml` is one signal, but `ruff format` with
    its defaults needs no section and is a perfectly good choice — so the
    workflows count too. What this rules out is a repository where nothing
    formats and diffs carry reformatting noise that hides the change under
    review.
    """
    tool = _pyproject().get("tool", {})
    configured = (
        "black" in tool
        or "black" in _dev_tools()
        or "format" in tool.get("ruff", {})
    )
    workflows = ROOT / ".github" / "workflows"
    text = (
        "\n".join(
            p.read_text(encoding="utf-8") for p in workflows.glob("*.yml")
        )
        if workflows.is_dir()
        else ""
    )
    enforced = "ruff format" in text or "black --check" in text
    assert configured or enforced, (
        "no formatter is configured in pyproject.toml and none runs in CI"
    )


def test_black_is_above_the_advisory_floor() -> None:
    """Only applies where black is used. `acmt001-lsp` pinned `^24.0.0`.

    Versions in >=24.3.0, <26.3.1 allow arbitrary file writes through an
    unsanitised cache filename. A caret constraint below 26 does not merely
    resolve to a vulnerable version — it makes the fix unreachable, so the
    constraint itself is the defect.
    """
    from packaging.requirements import Requirement
    from packaging.version import Version

    spec = _dev_spec("black")
    if not spec:
        pytest.skip("this repository does not use black")
    if spec.startswith("^"):
        major = int(spec[1:].split(".")[0])
        assert major >= 26, (
            f"black {spec} cannot reach 26.3.1, the release that patches the "
            f"cache-filename advisory"
        )
        return
    assert Requirement(f"black{spec}").specifier.contains(Version("26.3.1")), (
        f"black{spec} excludes 26.3.1, the release that patches the "
        f"cache-filename advisory"
    )


def test_no_sibling_dependency_is_capped_inside_its_own_major() -> None:
    """`<0.0.61` on a sibling is what made `iso20022-mcp[all]` fail.

    A major cap (`<1` on a 0.x package) is conventional and is not what this
    catches — every repository in the suite carries those deliberately. What
    broke was a cap *inside* the series, which excludes the sibling's own
    later releases. Nothing failed in the repository that added it; only the
    user's `pip install` did.
    """
    from packaging.requirements import Requirement
    from packaging.version import Version

    prefixes = (
        "pain001",
        "pacs008",
        "camt053",
        "acmt001",
        "bankstatementparser",
        "iso20022",
        "structured-address-fix",
        "camt-exceptions",
    )
    capped = []
    for name, raw in _declared_dependencies().items():
        if not name.startswith(prefixes):
            continue
        spec = raw if isinstance(raw, str) else raw.get("version", "")  # type: ignore[union-attr]
        spec = ",".join(str(spec).split())
        if not spec or spec.startswith("^"):
            continue
        # The whole 0.x series must stay reachable. `<1` admits 0.999.999 and
        # passes; `<0.0.61` does not and fails, which is exactly the
        # distinction that matters.
        if not Requirement(f"{name}{spec}").specifier.contains(
            Version("0.999.999")
        ):
            capped.append(f"{name}{spec}")
    assert not capped, (
        "these sibling constraints are capped inside their own release "
        "series, which is how iso20022-mcp[all] became "
        f"unsatisfiable: {capped}"
    )


# ---------------------------------------------------------------------------
# CI
# ---------------------------------------------------------------------------
def test_a_ci_workflow_runs_the_tests() -> None:
    """`bankstatementparser` had 43 test files and no workflow to run them."""
    workflows = ROOT / ".github" / "workflows"
    assert workflows.is_dir(), ".github/workflows/ is missing"
    text = "\n".join(
        p.read_text(encoding="utf-8") for p in workflows.glob("*.yml")
    )
    assert "pytest" in text, (
        "no workflow runs pytest; the tests in this repository are never "
        "executed by CI"
    )


def test_ci_runs_on_pull_requests() -> None:
    """A gate that only runs after merge is not a gate."""
    workflows = ROOT / ".github" / "workflows"
    text = "\n".join(
        p.read_text(encoding="utf-8") for p in workflows.glob("*.yml")
    )
    assert "pull_request" in text, (
        "no workflow triggers on pull_request, so nothing checks a change "
        "before it lands on main"
    )


def test_a_scheduled_check_compares_the_tree_to_what_is_published() -> None:
    """Catch the release that was bumped in the tree and never shipped.

    This has now happened three times in the suite -- `acmt001-mcp` 0.0.7,
    `ap2-iso20022` 0.0.3, `camt-exceptions` 0.0.16 -- and each time the
    version carried a `cryptography` advisory floor that therefore reached
    nobody. Nothing fails when it happens: the tree is consistent, the
    tests pass, the changelog is written. Only PyPI disagrees, and only if
    somebody goes and looks.

    A test inside the repository cannot look, because at commit time the
    tag legitimately does not exist yet. A shallow CI checkout cannot look
    either -- `actions/checkout` fetches no tags by default, so a
    git-based assertion would fail spuriously rather than catch anything.

    What does work is a *scheduled* job that compares the tree against the
    index, which is what `camt053` already does in
    `scripts/check_suite_consistency.py`. This asserts the mechanism
    exists rather than trying to replace it.
    """
    workflows = ROOT / ".github" / "workflows"
    assert workflows.is_dir(), ".github/workflows/ is missing"
    for path in workflows.glob("*.yml"):
        text = path.read_text(encoding="utf-8")
        # Matched on the bare word rather than the hostname. It catches
        # strictly more -- "pypi.org", "PyPI", a pypi-json helper -- and
        # it stops CodeQL reading a containment test against a
        # dotted host as an incomplete URL sanitisation, which it did:
        # py/incomplete-url-substring-sanitization, high severity, on a
        # line that never validates a URL in the first place.
        lowered = text.lower()
        if "schedule:" in text and (
            "pypi" in lowered or "consistency" in lowered
        ):
            return
    raise AssertionError(
        "no scheduled workflow compares this package's version against "
        "what is published. A version bumped in the tree and never "
        "released breaks nothing and is invisible until somebody looks; "
        "see camt053's suite-consistency workflow for the pattern"
    )


def test_a_release_is_published_by_a_workflow_not_by_hand() -> None:
    """`pain001` had none: 96 tests, and releases cut by hand.

    What this is really asserting is that publishing is *automated*, so
    the tree and the index cannot drift apart through somebody forgetting
    a step. There is more than one honest way to wire that up: a tag push
    can trigger the upload directly, or the tag can create a GitHub
    release which triggers it. `bankstatementparser` uses the second and
    was failing this check purely on wording -- the earlier version
    matched the literal `tags:` and nothing else, which made a correctly
    automated repository look manual.
    """
    workflows = ROOT / ".github" / "workflows"
    texts = [p.read_text(encoding="utf-8") for p in workflows.glob("*.yml")]
    triggered_by_tag_or_release = [
        t for t in texts if "tags:" in t or "release:" in t
    ]
    assert any(
        "pypi" in t.lower() for t in triggered_by_tag_or_release
    ), (
        "no workflow publishes to PyPI on a tag or a published release; "
        "releases are manual and so the tree and the index can disagree"
    )


# ---------------------------------------------------------------------------
# This file
# ---------------------------------------------------------------------------
CANONICAL_SHA256 = "f9355fa58201639802fd4d963dc965b5cf34bb92b28e22514cdb7683e02f2d54"  # fmt: skip # noqa: E501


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
