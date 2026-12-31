# SPDX-License-Identifier: Apache-2.0 OR MIT
# Copyright (C) 2023-2026 Bank Statement Parser. All rights reserved.

"""No supported Python may resolve a pyarrow with a critical advisory."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from packaging.specifiers import SpecifierSet
from packaging.version import Version

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[1]
# GHSA-9v8h-qqgm-4m35
FIRST_PATCHED_PYARROW = Version("26.0.1")


def _toml(name: str) -> dict[str, Any]:
    return tomllib.loads((ROOT / name).read_text(encoding="utf-8"))


def test_every_locked_pyarrow_has_the_patch() -> None:
    locked = [
        Version(package["version"])
        for package in _toml("poetry.lock")["package"]
        if package["name"] == "pyarrow"
    ]
    assert locked
    assert min(locked) >= FIRST_PATCHED_PYARROW


def test_the_manifest_refuses_an_affected_pyarrow() -> None:
    wanted = _toml("pyproject.toml")["tool"]["poetry"]["dependencies"]
    allowed = SpecifierSet(wanted["pyarrow"]["version"])
    assert "26.0.1" in allowed
    assert "26.0.0" not in allowed
    # The package supports 3.10; only this extra leaves it out.
    assert "3.10" in SpecifierSet(wanted["python"])
    assert "3.10" not in SpecifierSet(wanted["pyarrow"]["python"])
