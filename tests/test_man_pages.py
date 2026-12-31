# SPDX-FileCopyrightText: 2026 Sebastien Rousseau <sebastienrousseau@users.noreply.github.com>
# SPDX-License-Identifier: Apache-2.0 OR MIT
"""Every installed program has a manual page that says what it does.

The page is compared with what the program prints for ``--help``, in both
directions: an option or a command in one of the two only is a failure.
"""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = [
    "NAME",
    "SYNOPSIS",
    "DESCRIPTION",
    "OPTIONS",
    "EXIT STATUS",
    "EXAMPLES",
    "REPORTING BUGS",
    "SEE ALSO",
]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "gen_cli_docs", ROOT / "scripts" / "gen_cli_docs.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["gen_cli_docs"] = module
    spec.loader.exec_module(module)
    return module


gen = _load()
PAGES = {page.program: page for page in gen.PAGES}


def _entries() -> dict[str, str]:
    """The programs in ``[tool.poetry.scripts]`` of ``pyproject.toml``."""
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    block = text.split("[tool.poetry.scripts]\n")[1].split("\n\n")[0]
    return dict(re.findall(r'^([\w-]+) = "(.+)"$', block, re.MULTILINE))


ENTRIES = _entries()


def _run(program: str, *args: str) -> str:
    """Run the entry point as its launcher does; it must end with 0."""
    module, _, function = ENTRIES[program].partition(":")
    code = (
        f"import sys; from {module} import {function}; "
        f"sys.argv[0] = {program!r}; sys.exit({function}())"
    )
    result = subprocess.run(
        [sys.executable, "-c", code, *args],
        cwd=ROOT,
        env={**os.environ, "COLUMNS": "200", "PYTHONIOENCODING": "utf-8"},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def _help_options(text: str) -> set[str]:
    """The options a ``--help`` text lists."""
    found: set[str] = set()
    for line in text.splitlines():
        if re.match(r"\s+-", line):
            head = re.split(r"\s{2,}", line.strip())[0]
            found.update(re.findall(r"(?<![\w-])--?[A-Za-z][\w-]*", head))
    return found


def _help_commands(text: str) -> set[str]:
    """The commands a ``--help`` text lists."""
    _, _, block = text.partition("\nCommands:\n")
    return set(re.findall(r"^  ([a-z][\w-]*)", block, re.MULTILINE))


def _page(program: str) -> str:
    page = PAGES[program]
    return str(gen.render_manpage(page, gen.read_command(page)))


def _page_options(text: str) -> set[str]:
    """The options a part of the page lists: bold, on the line after .TP."""
    heads = re.findall(r"^\.TP\n(.*)$", text.replace("\\-", "-"), re.M)
    return set(re.findall(r"\\fB(--?[A-Za-z][\w-]*)\\fR", "\n".join(heads)))


def _page_parts(text: str) -> dict[str, str]:
    """The options section and each command's, under the command's name."""
    options = text.split(".SH OPTIONS\n")[1].split(".SH ")[0]
    parts = {"": options}
    if ".SH COMMANDS\n" in text:
        block = text.split(".SH COMMANDS\n")[1].split(".SH ")[0]
        for part in block.split(".SS ")[1:]:
            name, _, body = part.partition("\n")
            parts[name.replace("\\-", "-")] = body
    return parts


def test_every_installed_program_has_a_page() -> None:
    assert set(PAGES) == set(ENTRIES)


@pytest.mark.parametrize("program", sorted(ENTRIES))
def test_page_and_help_list_the_same_options(program: str) -> None:
    parts = _page_parts(_page(program))
    overview = _run(program, "--help")
    options = parts.pop("")
    assert _help_options(overview) == _page_options(options)
    assert _help_commands(overview) == set(parts)
    for command, part in parts.items():
        assert _help_options(_run(program, command, "--help")) == (
            _page_options(part)
        ), command


@pytest.mark.parametrize("program", sorted(ENTRIES))
def test_version_option_prints_the_version_on_the_page(program: str) -> None:
    release = gen.version()
    assert release in _run(program, "--version")
    assert f"{program} {release}" in _page(program).replace("\\-", "-")


@pytest.mark.parametrize("program", sorted(ENTRIES))
def test_page_has_every_section_in_order(program: str) -> None:
    found = re.findall(r"^\.SH (.+)$", _page(program), re.MULTILINE)
    assert [title for title in found if title in SECTIONS] == SECTIONS


@pytest.mark.skipif(
    sys.platform == "win32"
    or shutil.which("make") is None
    or shutil.which("man") is None,
    reason="needs GNU make and man",
)
def test_make_installs_and_removes_every_page(tmp_path: Path) -> None:
    if sys.platform == "darwin":
        pytest.skip("the man of macOS has no --warnings; CI checks on Linux")

    def make(*args: str) -> None:
        subprocess.run(
            [
                "make",
                f"MAN_PYTHON={sys.executable}",
                f"BUILD={tmp_path / 'build'}",
                *args,
            ],
            cwd=ROOT,
            check=True,
            capture_output=True,
        )

    make("man-check")
    stage = tmp_path / "build" / "stage"
    names = {path.name for path in stage.rglob("*") if path.is_file()}
    assert names == set(ENTRIES) | {f"{program}.1" for program in ENTRIES}
    make(f"DESTDIR={stage}", "uninstall")
    assert not [path for path in stage.rglob("*") if path.is_file()]


def test_escape_keeps_roff_requests_and_other_letters_out() -> None:
    assert gen.escape(".TH") == "\\&.TH"
    assert gen.escape("a\\b --x \u2265") == "a\\eb \\-\\-x \\[u2265]"
