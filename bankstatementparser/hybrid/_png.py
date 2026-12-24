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

"""Pure-stdlib PNG encoder for ``pypdfium2`` raster bitmaps.

Encodes raw ``PdfBitmap`` buffers directly via ``struct`` and ``zlib``
so multimodal vision rendering requires zero ``Pillow`` dependency.
"""

from __future__ import annotations

import struct
import zlib
from contextlib import closing
from io import BytesIO
from typing import Any

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _png_chunk(chunk_type: bytes, payload: bytes) -> bytes:
    """Serialize one PNG chunk with big-endian length and CRC-32."""
    crc = zlib.crc32(chunk_type + payload) & 0xFFFFFFFF
    return (
        struct.pack(">I4s", len(payload), chunk_type)
        + payload
        + struct.pack(">I", crc)
    )


def _validate_geometry(
    view_len: int,
    width: int,
    height: int,
    *,
    stride: int,
    n_channels: int,
    top: int,
    end_row: int,
) -> int:
    """Validate bitmap dimensions and buffer bounds; return ``crop_height``."""
    crop_height = end_row - top
    valid_dims = (
        min(width, height, crop_height) > 0 and top >= 0 and end_row <= height
    )
    if not valid_dims:
        raise ValueError("Invalid bitmap or strip dimensions")
    if n_channels not in (3, 4):
        raise ValueError(f"Unsupported channel count: {n_channels}")
    row_bytes = width * n_channels
    if stride < row_bytes or view_len < (end_row - 1) * stride + row_bytes:
        raise ValueError("Bitmap buffer smaller than declared geometry")
    return crop_height


def _pack_scanlines(
    view: memoryview,
    width: int,
    *,
    stride: int,
    n_channels: int,
    rev_byteorder: bool,
    top: int,
    end_row: int,
) -> bytes:
    """Convert raw bitmap rows ``[top:end_row]`` into PNG scanlines."""
    row_bytes = width * n_channels
    out = bytearray((end_row - top) * (1 + row_bytes))
    dst = 0
    for row_idx in range(top, end_row):
        out[dst] = 0
        dst += 1
        src = row_idx * stride
        row = view[src : src + row_bytes]
        if not rev_byteorder:
            out[dst : dst + row_bytes] = row
        elif n_channels == 4:
            out[dst : dst + row_bytes : 4] = row[2::4]
            out[dst + 1 : dst + row_bytes : 4] = row[1::4]
            out[dst + 2 : dst + row_bytes : 4] = row[0::4]
            out[dst + 3 : dst + row_bytes : 4] = row[3::4]
        else:
            out[dst : dst + row_bytes : 3] = row[2::3]
            out[dst + 1 : dst + row_bytes : 3] = row[1::3]
            out[dst + 2 : dst + row_bytes : 3] = row[0::3]
        dst += row_bytes
    return bytes(out)


def encode_bitmap_png(
    raw: bytes | bytearray | memoryview,
    width: int,
    height: int,
    *,
    stride: int,
    n_channels: int = 4,
    rev_byteorder: bool = True,
    top: int = 0,
    bottom: int | None = None,
) -> bytes:
    """Encode a raw 3- or 4-channel bitmap buffer (or vertical strip) as PNG."""
    end_row = height if bottom is None else bottom
    view = memoryview(raw).cast("B")
    crop_height = _validate_geometry(
        len(view),
        width,
        height,
        stride=stride,
        n_channels=n_channels,
        top=top,
        end_row=end_row,
    )
    scanlines = _pack_scanlines(
        view,
        width,
        stride=stride,
        n_channels=n_channels,
        rev_byteorder=rev_byteorder,
        top=top,
        end_row=end_row,
    )
    color_type = 6 if n_channels == 4 else 2
    ihdr = struct.pack(">IIBBBBB", width, crop_height, 8, color_type, 0, 0, 0)
    return (
        PNG_SIGNATURE
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(scanlines))
        + _png_chunk(b"IEND", b"")
    )


def bitmap_size(bitmap: Any) -> tuple[int, int]:
    """Return ``(width, height)`` for a ``PdfBitmap`` or test double."""
    if hasattr(bitmap, "buffer"):
        return int(bitmap.width), int(bitmap.height)
    with closing(bitmap.to_pil()) as pil_image:
        return int(pil_image.size[0]), int(pil_image.size[1])


def bitmap_to_png(
    bitmap: Any,
    *,
    top: int = 0,
    bottom: int | None = None,
) -> bytes:
    """Encode *bitmap* (or vertical slice ``[top:bottom]``) to PNG bytes."""
    if hasattr(bitmap, "buffer"):
        return encode_bitmap_png(
            memoryview(bitmap.buffer),
            int(bitmap.width),
            int(bitmap.height),
            stride=int(bitmap.stride),
            n_channels=int(getattr(bitmap, "n_channels", 4)),
            rev_byteorder=bool(getattr(bitmap, "rev_byteorder", True)),
            top=top,
            bottom=bottom,
        )
    with closing(bitmap.to_pil()) as pil_image:
        if top == 0 and bottom is None:
            buffer = BytesIO()
            pil_image.save(buffer, format="PNG")
            return buffer.getvalue()
        width = int(pil_image.size[0])
        with closing(pil_image.crop((0, top, width, bottom))) as strip_image:
            buffer = BytesIO()
            strip_image.save(buffer, format="PNG")
            return buffer.getvalue()
