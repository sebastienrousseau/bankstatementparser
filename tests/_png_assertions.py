# Copyright (C) 2023-2026 Bank Statement Parser. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# http://www.apache.org/licenses/LICENSE-2.0

"""Assertion helpers for the pure-stdlib PNG encoder in ``hybrid._png``."""

from __future__ import annotations

import struct
import zlib

import pytest

from bankstatementparser.hybrid._png import (
    PNG_SIGNATURE,
    bitmap_size,
    bitmap_to_png,
    encode_bitmap_png,
)


class RawBitmapStub:
    def __init__(
        self,
        width: int,
        height: int,
        *,
        n_channels: int = 4,
        rev_byteorder: bool = True,
    ) -> None:
        self.width = width
        self.height = height
        self.n_channels = n_channels
        self.rev_byteorder = rev_byteorder
        self.stride = width * n_channels
        self.buffer = bytearray(
            (i * 19) & 0xFF for i in range(height * self.stride)
        )

    def close(self) -> None:
        pass


def verify_raw_png_encoder() -> None:
    for channels in (3, 4):
        for rev in (True, False):
            bmp = RawBitmapStub(4, 6, n_channels=channels, rev_byteorder=rev)
            assert bitmap_size(bmp) == (4, 6)
            full_png = bitmap_to_png(bmp)
            assert full_png.startswith(PNG_SIGNATURE)
            w, h = struct.unpack(">II", full_png[16:24])
            assert (w, h) == (4, 6)

            strip_png = bitmap_to_png(bmp, top=1, bottom=4)
            sw, sh = struct.unpack(">II", strip_png[16:24])
            assert (sw, sh) == (4, 3)

            idat_len = struct.unpack(">I", strip_png[33:37])[0]
            raw_scan = zlib.decompress(strip_png[41 : 41 + idat_len])
            assert len(raw_scan) == 3 * (1 + 4 * channels)

    with pytest.raises(ValueError, match="dimensions"):
        encode_bitmap_png(b"\x00" * 16, 0, 2, stride=4)
    with pytest.raises(ValueError, match="channel"):
        encode_bitmap_png(b"\x00" * 16, 2, 2, stride=4, n_channels=2)
    with pytest.raises(ValueError, match="smaller"):
        encode_bitmap_png(b"\x00" * 4, 2, 2, stride=8, n_channels=4)


def verify_pypdfium2_engine(pdf_path, monkeypatch) -> None:
    import sys
    import types

    from bankstatementparser.hybrid import pdf_text

    class _TextPage:
        def close(self) -> None:
            pass

        def get_text_bounded(self) -> str:
            return "pdfium   table   text"

    class _PdfiumPage:
        def close(self) -> None:
            pass

        def get_textpage(self) -> _TextPage:
            return _TextPage()

    class _PdfiumDoc:
        def __init__(self, _path: str) -> None:
            self._pages = [_PdfiumPage()]

        def close(self) -> None:
            pass

        def __len__(self) -> int:
            return len(self._pages)

        def __getitem__(self, idx: int) -> _PdfiumPage:
            return self._pages[idx]

    fake_pdfium = types.ModuleType("pypdfium2")
    fake_pdfium.PdfDocument = _PdfiumDoc  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pypdfium2", fake_pdfium)
    assert pdf_text.extract_text_pages(pdf_path, engine="pypdfium2") == [
        "pdfium table text"
    ]
