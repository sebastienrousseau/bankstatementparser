# Copyright (C) 2023-2026 Bank Statement Parser. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or
# implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""The command line of ``bankstatementparser``.

The command parses with ``build_parser``; the shell completions and the
manual page are generated from it, so neither can differ from the program.
"""

import argparse

from bankstatementparser import __version__


def build_parser() -> argparse.ArgumentParser:
    """Return the ``bankstatementparser`` command-line parser."""
    parser = argparse.ArgumentParser(
        prog="bankstatementparser",
        description="Parse bank statement files.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--type",
        type=str,
        required=True,
        choices=["camt", "pain001", "ingest", "review"],
        help=(
            'Type of operation: "camt"/"pain001" for direct '
            'parsing, "ingest" for the hybrid pipeline, or '
            '"review" to walk through a saved IngestResult JSON '
            "and resolve discrepancies."
        ),
    )
    parser.add_argument(
        "--input",
        type=str,
        required=True,
        help="Path to the bank statement file.",
    )
    parser.add_argument(
        "--output",
        type=str,
        required=False,
        help="Path to save parsed data; if not provided, data is printed.",
    )
    _add_reading_options(parser)
    return parser


def _add_reading_options(parser: argparse.ArgumentParser) -> None:
    """Add the options that change how a file is read and shown."""
    parser.add_argument(
        "--max-size",
        type=int,
        required=False,
        default=100,
        help="Maximum file size in MB (default: 100MB).",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable verbose debug logging.",
    )
    parser.add_argument(
        "--show-pii",
        action="store_true",
        help="Display unredacted PII data in console output (default: False).",
    )
    parser.add_argument(
        "--streaming",
        action="store_true",
        help="Stream XML from disk with memory bounded by individual records and parser buffers.",
    )
    parser.add_argument(
        "--review-below",
        type=float,
        required=False,
        default=None,
        metavar="THRESHOLD",
        help=(
            "With --type review: also walk through rows whose "
            "extraction confidence is below THRESHOLD (0.0-1.0), "
            "even when statement-level verification passed."
        ),
    )
