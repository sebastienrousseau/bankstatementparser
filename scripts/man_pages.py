# SPDX-FileCopyrightText: 2026 Sebastien Rousseau <sebastienrousseau@users.noreply.github.com>
# SPDX-License-Identifier: Apache-2.0 OR MIT
"""What the manual pages say that the parsers do not know.

``scripts/gen_cli_docs.py`` puts this beside the options and commands it
reads from each program's own parser. Every example here has been run.
"""

from __future__ import annotations

from dataclasses import dataclass

Terms = tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Page:
    """The hand-written part of one program's manual page."""

    program: str
    summary: str
    parser: str
    description: tuple[str, ...]
    exit_status: Terms
    examples: Terms
    see_also: tuple[str, ...]
    environment: Terms = ()
    files: Terms = ()


REPOSITORY = "https://github.com/sebastienrousseau/bankstatementparser"

PAGES = (
    Page(
        program="bankstatementparser",
        summary="turn bank statement files into tables",
        parser="bankstatementparser._cli_args:build_parser",
        description=(
            "bankstatementparser reads one bank statement or payment file "
            "and prints its content as a table, or writes it to the file "
            "of --output. What --type says decides what it does.",
            "camt reads an ISO 20022 camt.053 statement, and pain001 a "
            "pain.001 payment file. ingest finds the format itself and "
            "also reads CSV, OFX, QFX, MT940, MT942, BAI2 and PDF files. "
            "review asks what to do with each doubtful row of a result "
            "that was saved as JSON, and without --output saves the "
            "answers in the same file.",
            "Names, account numbers and other personal data are hidden "
            "unless --show-pii is given.",
            "Only ingest of a PDF may use the network: it asks the "
            "language model of BSP_HYBRID_MODEL, which by default runs "
            "on this computer with Ollama.",
        ),
        exit_status=(
            ("0", "The work is done, or the help or version was printed."),
            (
                "1",
                "An option is wrong or missing, or the file cannot be read "
                "or written.",
            ),
        ),
        environment=(
            (
                "BSP_HYBRID_MODEL",
                "The language model that reads the text of a PDF. "
                "Default: ollama/llama3.",
            ),
            (
                "BSP_HYBRID_VISION_MODEL",
                "The model that reads scanned pages. Default: none, and "
                "scanned pages are not read.",
            ),
            (
                "BSP_HYBRID_API_BASE",
                "The address of the model server.",
            ),
        ),
        examples=(
            (
                "Print a summary of a camt.053 statement:",
                "bankstatementparser --type camt --input statement.xml",
            ),
            (
                "Save it as CSV:",
                "bankstatementparser --type camt --input statement.xml \\\n"
                "    --output transactions.csv",
            ),
            (
                "Print the transactions of an MT940 file, with the "
                "personal data:",
                "bankstatementparser --type ingest --input statement.mt940 "
                "\\\n    --show-pii",
            ),
        ),
        see_also=(
            "bankstatementparser-api(1)",
            "The manual: https://docs.bankstatementparser.com/",
        ),
    ),
    Page(
        program="bankstatementparser-api",
        summary="serve bankstatementparser over HTTP",
        parser="bankstatementparser.api:build_arg_parser",
        description=(
            "bankstatementparser-api starts a web server that reads "
            "statements for other programs. POST /ingest takes a file and "
            "answers with its transactions as JSON; GET /health says that "
            "the server works; /docs shows every call.",
            "The server has no sign-in, and its answers hold personal "
            "data. It listens on this computer only, unless --host says "
            "otherwise.",
            "It needs the api extra of the Python package: "
            "pip install 'bankstatementparser[api]'",
        ),
        exit_status=(
            ("0", "The server was stopped, or printed its help or version."),
            ("1", "The api extra is not installed."),
            ("2", "The options are wrong."),
            ("3", "The server could not start: the port is in use."),
        ),
        environment=(
            (
                "BSP_API_MAX_UPLOAD_BYTES",
                "The largest file that it takes, in bytes. Default: 25 MB.",
            ),
        ),
        examples=(
            (
                "Start the server on port 9000:",
                "bankstatementparser-api --port 9000",
            ),
            (
                "Send it a statement, from another terminal:",
                "curl -F file=@statement.xml http://127.0.0.1:9000/ingest",
            ),
        ),
        see_also=(
            "bankstatementparser(1), curl(1)",
            "The manual: https://docs.bankstatementparser.com/",
        ),
    ),
)
