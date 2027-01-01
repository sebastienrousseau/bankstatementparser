"""The CSV parser refuses very wide input before pandas builds it."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from bankstatementparser import create_parser
from bankstatementparser.input_validator import ValidationError
from bankstatementparser.parsers import csv_parser

HEADER = "Date,Description,Amount,Currency,Balance,Account,Reference"
ROW = "2026-03-20,Coffee,-3.50,GBP,96.50,123,abc"


def _refused(path: Path, text: str, message: str) -> None:
    path.write_text(text, encoding="utf-8")
    with patch.object(csv_parser.pd, "read_csv") as read_csv:
        with pytest.raises(ValidationError, match=message):
            create_parser(str(path), "csv").parse()
    read_csv.assert_not_called()


@pytest.mark.parametrize(
    "text",
    [
        f"{HEADER}\n2026-03-20" + "," * 100_000 + "\n",
        f"{HEADER}\n{ROW}\n2026-03-20" + "," * 1000 + "\n",
        HEADER + "," * 1000 + f"\n{ROW}\n",
        (HEADER + "\n2026-03-20" + "," * 1000 + "\n").replace(",", ";"),
    ],
    ids=["reported", "later row", "header", "semicolon"],
)
def test_too_many_columns_never_reach_pandas(
    tmp_path: Path, text: str
) -> None:
    _refused(tmp_path / "wide.csv", text, "columns; at most 1000")


def test_overlong_line_is_refused(tmp_path: Path) -> None:
    line = "x" * (csv_parser.MAX_CSV_LINE_CHARS + 1)
    _refused(tmp_path / "long.csv", f"{HEADER}\n{line}\n", "CSV line 2 is")


@pytest.mark.parametrize("newline", [b"\n", b"\r\n"], ids=["lf", "crlf"])
def test_blank_file_is_left_to_pandas(tmp_path: Path, newline: bytes) -> None:
    path = tmp_path / "blank.csv"
    # pandas words this error differently for LF and CRLF line ends.
    path.write_bytes(newline * 2)
    with pytest.raises(ValidationError):
        create_parser(str(path), "csv").parse()


def test_unreadable_record_is_refused(tmp_path: Path) -> None:
    text = f'{HEADER}\n"' + "x\n" * 100_000
    _refused(tmp_path / "quote.csv", text, "CSV could not be read")


def test_widest_allowed_and_quoted_delimiters_parse(tmp_path: Path) -> None:
    path = tmp_path / "ok.csv"
    extra = ",".join(f"x{i}" for i in range(csv_parser.MAX_CSV_COLUMNS - 7))
    values = "," * (csv_parser.MAX_CSV_COLUMNS - 7)
    note = '"' + "a," * 2000 + '"'
    path.write_text(
        f"{HEADER},{extra}\n{ROW.replace('Coffee', note)}{values}\n",
        encoding="utf-8",
    )
    frame = create_parser(str(path), "csv").parse()
    assert str(frame["amount"].iloc[0]) == "-3.50"
