#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Sebastien Rousseau <sebastienrousseau@users.noreply.github.com>
# SPDX-License-Identifier: Apache-2.0 OR MIT
"""Generate the manual page of every installed program.

The commands, the options and their help come from the parser the program
itself uses (argparse or Click), so a page cannot name an option that the
program does not have. What a parser does not know (exit status,
environment, examples) is in ``scripts/man_pages.py``.

Usage: python3 scripts/gen_cli_docs.py [--out-dir build]
"""

from __future__ import annotations

import argparse
import importlib
import inspect
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
VALUE_WIDTH = 50
for _entry in (ROOT, ROOT / "scripts"):
    if str(_entry) not in sys.path:
        sys.path.insert(0, str(_entry))

from man_pages import PAGES, REPOSITORY, Page  # noqa: E402


@dataclass
class Option:
    """One option or argument: its spellings, its value and its help."""

    flags: list[str]
    value: str
    text: str


@dataclass
class Command:
    """A program or one of its commands, as its parser defines it."""

    name: str
    text: str
    options: list[Option]
    commands: list[Command] = field(default_factory=list)


def _argparse_value(action: argparse.Action) -> str:
    """The placeholder for the value of an argparse option."""
    if action.nargs == 0:
        return ""
    if action.choices is not None:
        return "{" + "|".join(str(c) for c in action.choices) + "}"
    if isinstance(action.metavar, str):
        return action.metavar
    return action.dest.upper()


def _argparse_command(parser: argparse.ArgumentParser) -> Command:
    """Read an argparse parser."""
    formatter = parser._get_formatter()
    options = [
        Option(
            flags=list(action.option_strings),
            value=_argparse_value(action),
            text=formatter._expand_help(action) if action.help else "",
        )
        for action in parser._actions
    ]
    return Command(parser.prog, parser.description or "", options)


def _click_option(param: Any, ctx: Any) -> Option:
    """Read one Click option, with the default and "required" it shows."""
    flags = [*param.opts, *param.secondary_opts]
    text = param.get_help_record(ctx)[1]
    plain = param.is_flag or param.count
    return Option(flags, "" if plain else param.make_metavar(ctx), text)


def _click_command(command: Any, name: str, parent: Any = None) -> Command:
    """Read a Click command and the commands below it."""
    import click

    settings = command.context_settings
    ctx = click.Context(command, parent=parent, info_name=name, **settings)
    options = [
        _click_option(param, ctx)
        for param in command.get_params(ctx)
        if isinstance(param, click.Option) and not param.hidden
    ]
    children = [
        _click_command(child, child_name, ctx)
        for child_name, child in sorted(
            getattr(command, "commands", {}).items()
        )
    ]
    return Command(name, command.help or "", options, children)


def read_command(page: Page) -> Command:
    """Load the parser that ``page`` names and read it."""
    module, _, attribute = page.parser.partition(":")
    target = getattr(importlib.import_module(module), attribute)
    if hasattr(target, "get_params"):
        return _click_command(target, page.program)
    parser = target()
    parser.prog = page.program
    return _argparse_command(parser)


def version() -> str:
    """The version in ``pyproject.toml``."""
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    if match is None:
        raise SystemExit("pyproject.toml has no version field")
    return match.group(1)


def release_date(release: str) -> str:
    """The date ``CHANGELOG.md`` gives ``release``, so a build repeats."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    match = re.search(
        rf"^## \[{re.escape(release)}\] - (\d{{4}}-\d\d-\d\d)",
        text,
        re.MULTILINE,
    )
    return match.group(1) if match else ""


def escape(text: str) -> str:
    """Make ``text`` safe as roff input, in ASCII."""
    text = text.replace("\\", "\\e").replace("-", "\\-")
    text = "".join(c if ord(c) < 128 else f"\\[u{ord(c):04X}]" for c in text)
    return "\\&" + text if text[:1] in (".", "'") else text


def _paragraphs(text: str) -> Iterator[str]:
    """Split help text into paragraphs, each on one line."""
    plain = inspect.cleandoc(text).replace("``", "").replace("\b", "")
    for block in re.split(r"\n\s*\n", plain):
        if block.strip():
            yield " ".join(block.split())


def _prose(paragraphs: Iterator[str] | tuple[str, ...]) -> list[str]:
    """Paragraphs as roff."""
    lines: list[str] = []
    for paragraph in paragraphs:
        lines += [".PP", escape(paragraph)]
    return lines


def _terms(terms: tuple[tuple[str, str], ...]) -> list[str]:
    """A list of terms, each with what it means."""
    lines: list[str] = []
    for term, meaning in terms:
        lines += [".TP", f"\\fB{escape(term)}\\fR", escape(meaning)]
    return lines


def _options(options: list[Option]) -> list[str]:
    """The options of one command as roff."""
    lines: list[str] = []
    for option in options:
        value, text = option.value, " ".join(option.text.split())
        if len(value) > VALUE_WIDTH:
            # A long list of choices has no place to break a line.
            choices = ", ".join(value.strip("[]{}").split("|"))
            value, text = "VALUE", f"{text} One of: {choices}."
        head = ", ".join(f"\\fB{escape(flag)}\\fR" for flag in option.flags)
        if value:
            head = f"{head} \\fI{escape(value)}\\fR".strip()
        lines += [".TP", head, escape(text)]
    return lines


def _synopsis(command: Command) -> list[str]:
    """How the program is called, one line for each command."""
    names = [f" {child.name}" for child in command.commands] or [""]
    lines: list[str] = []
    for name in names:
        call = escape(f"{command.name}{name}")
        lines += [f"\\fB{call}\\fR [\\fIOPTIONS\\fR]", ".br"]
    if command.commands:
        call = escape(command.name)
        lines += [f"\\fB{call}\\fR \\fB\\-\\-help\\fR | \\fB\\-\\-version\\fR"]
    return lines


def _commands(command: Command) -> list[str]:
    """Every command below ``command`` with its own options."""
    if not command.commands:
        return []
    lines = [".SH COMMANDS"]
    for child in command.commands:
        lines.append(f".SS {escape(child.name)}")
        lines += _prose(_paragraphs(child.text))
        lines += _options(child.options)
    return lines


def _examples(examples: tuple[tuple[str, str], ...]) -> list[str]:
    """Each example: what it does, then the command."""
    lines = [".SH EXAMPLES"]
    for text, call in examples:
        lines += [".PP", escape(text), ".PP", ".RS 4", ".nf"]
        lines += [escape(line) for line in call.splitlines()]
        lines += [".fi", ".RE"]
    return lines


def _section(title: str, terms: tuple[tuple[str, str], ...]) -> list[str]:
    """A section of terms, or nothing when there are none."""
    return [f".SH {title}", *_terms(terms)] if terms else []


def render_manpage(page: Page, command: Command) -> str:
    """The whole page as roff."""
    release = version()
    lines = [
        '.\\" Generated by scripts/gen_cli_docs.py. Do not edit.',
        ".ds AD l",
        ".nr HY 0",
        f'.TH "{escape(page.program.upper())}" "1" "{release_date(release)}"'
        f' "{escape(page.program)} {release}" "User Commands"',
        ".SH NAME",
        f"{escape(page.program)} \\- {escape(page.summary)}",
        ".SH SYNOPSIS",
        *_synopsis(command),
        ".SH DESCRIPTION",
        *_prose(page.description),
        ".SH OPTIONS",
        *_options(command.options),
        *_commands(command),
        *_section("EXIT STATUS", page.exit_status),
        *_section("ENVIRONMENT", page.environment),
        *_section("FILES", page.files),
        *_examples(page.examples),
        ".SH REPORTING BUGS",
        escape(f"{REPOSITORY}/issues"),
        ".SH SEE ALSO",
        *_prose(page.see_also),
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Write one page for each program to ``<out-dir>/man``."""
    cli = argparse.ArgumentParser(description="Generate the manual pages.")
    cli.add_argument(
        "--out-dir",
        type=Path,
        default=ROOT / "build",
        help="Build directory (default: build).",
    )
    man_dir = cli.parse_args(argv).out_dir / "man"
    man_dir.mkdir(parents=True, exist_ok=True)
    for page in PAGES:
        target = man_dir / f"{page.program}.1"
        text = render_manpage(page, read_command(page))
        target.write_text(text, encoding="utf-8")
        print(target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
