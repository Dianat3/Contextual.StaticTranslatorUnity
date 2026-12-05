"""
extractors/il2cpp_metadata.py — Extrae strings literales desde global-metadata.dat
(equivalente IL2CPP al stream #US de Assembly-CSharp.dll en Mono).

Como global-metadata.dat agrupa literales de Assembly-CSharp junto con librerías
de .NET/Unity, aplica filtros estrictos para conservar solo frases de diálogo/UI
y descartar mensajes de error internos del runtime.
"""

from __future__ import annotations

import re
import struct
from pathlib import Path
from typing import Iterator

from .base import TextEntry
from .custom_mono import _is_human_string

_CODE_OR_RUNTIME_NOISE = re.compile(
    r"(public |private |protected |override |return |=>|::|0x[0-9a-fA-F]+|\(\)|=\{|"
    r"\{0\}|\{1\}|DataTable|DataSet|DataColumn|WaitHandle|Xml|Serialization|"
    r"Argument|Parameter|Invalid |Cannot |Failed to |Unable to |must be |is not allowed|"
    r"already belongs|Zip64|UnityEngine|Unity Runtime|Copyright|Microsoft)"
)
_SENTENCE_END = re.compile(r"[.!?…。！？♪♡)”’]$")


def extract_il2cpp_string_literals(global_metadata_path: Path) -> Iterator[TextEntry]:
    """Lee la tabla stringLiteral de global-metadata.dat."""
    if not global_metadata_path.is_file():
        return

    data = global_metadata_path.read_bytes()
    if len(data) < 24:
        return

    magic, _ver, lit_off, lit_sz, data_off, data_sz = struct.unpack_from("<IIIIII", data, 0)
    if magic != 0xFAB11BAF:
        return
    if lit_off + lit_sz > len(data) or data_off + data_sz > len(data):
        return

    count = lit_sz // 8
    for i in range(count):
        slen, sidx = struct.unpack_from("<II", data, lit_off + i * 8)
        if not (4 <= slen <= 1024):
            continue
        start = data_off + sidx
        if start + slen > len(data):
            continue
        try:
            text = data[start : start + slen].decode("utf-8")
        except UnicodeDecodeError:
            continue

        if text != text.strip():
            continue
        if _CODE_OR_RUNTIME_NOISE.search(text):
            continue
        if not _is_human_string(text):
            continue

        # Para literales ASCII en IL2CPP, exigir forma de frase (mayúscula inicial y puntuación final)
        # para no arrastrar miles de nombres internos de propiedades/clases.
        if text.isascii():
            if not (text[0].isupper() and _SENTENCE_END.search(text)):
                continue

        yield TextEntry(
            original=text,
            tipo="il2cpp:literal",
            origen=str(global_metadata_path),
        )
