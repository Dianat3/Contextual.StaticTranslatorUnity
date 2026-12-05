"""
extractors/dotnet_us.py — Extrae strings literales del stream #US (User Strings)
de ensamblados .NET del juego (ej. Managed/Assembly-CSharp.dll).

Cubre textos hardcodeados en código C# (como botones dinámicos, mensajes de error
para el usuario, diálogos generados por código, etc.).
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Iterator

from .base import TextEntry
from .custom_mono import _is_human_string

# Solo extraer de los ensamblados propios del juego, nunca de UnityEngine/System/TMPro
_GAME_DLL_NAMES = frozenset({
    "Assembly-CSharp.dll",
    "Assembly-CSharp-firstpass.dll",
})


def extract_dotnet_user_strings(managed_dir: Path) -> Iterator[TextEntry]:
    """Lee el stream #US de los DLLs del juego en Managed/."""
    if not managed_dir.is_dir():
        return

    for dll_name in sorted(_GAME_DLL_NAMES):
        dll_path = managed_dir / dll_name
        if not dll_path.is_file():
            continue

        data = dll_path.read_bytes()
        idx = data.find(b"#US\x00")
        if idx < 8:
            continue

        bsjb = data.rfind(b"BSJB", 0, idx)
        if bsjb == -1:
            continue

        us_off, us_size = struct.unpack_from("<II", data, idx - 8)
        start = bsjb + us_off
        end = min(len(data), start + us_size)
        if start >= end:
            continue

        us = data[start:end]
        pos = 1  # el primer byte del heap #US siempre es 0x00

        while pos < len(us):
            b0 = us[pos]
            if (b0 & 0x80) == 0:
                length = b0
                pos += 1
            elif (b0 & 0xC0) == 0x80:
                if pos + 1 >= len(us):
                    break
                length = ((b0 & 0x3F) << 8) | us[pos + 1]
                pos += 2
            else:
                if pos + 3 >= len(us):
                    break
                length = (
                    ((b0 & 0x1F) << 24)
                    | (us[pos + 1] << 16)
                    | (us[pos + 2] << 8)
                    | us[pos + 3]
                )
                pos += 4

            if length == 0:
                continue

            raw = us[pos : pos + length - 1]  # el último byte es el flag terminal
            pos += length

            try:
                text = raw.decode("utf-16-le")
            except UnicodeDecodeError:
                continue

            if _is_human_string(text):
                yield TextEntry(original=text, tipo="dll:us", origen=str(dll_path))
