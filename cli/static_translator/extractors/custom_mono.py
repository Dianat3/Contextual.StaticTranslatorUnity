"""
extractors/custom_mono.py — Extractor genérico para MonoBehaviours y ScriptableObjects
personalizados del juego (diálogos, capítulos, datos, etc.).

Tiene dos modos:
  1. extract_custom_monobehaviour(classname, data, asset_path)
     Recorre recursivamente el dict ya parseado por StrippedTypetreeReader.
  2. extract_raw_monobehaviour_strings(classname, raw, asset_path)
     Fallback cuando TypeTreeGenerator falla al leer el layout binario:
     escanea strings UTF-8 con prefijo de longitud alineados a 4 bytes.
"""

from __future__ import annotations

import re
import struct
from typing import Iterator

from .base import TextEntry, is_translatable

# Campos técnicos de Unity que nunca contienen texto traducible
_SKIP_KEYS = frozenset({
    "m_Name",
    "m_Script",
    "m_GameObject",
    "m_Enabled",
    "m_EditorHideFlags",
    "m_PrefabAsset",
    "m_PrefabInstance",
    "m_CorrespondingSourceObject",
    "blendShapes",
    "outfitVisibleParts",
})

_NON_ASCII = re.compile(r"[^\x00-\x7F]")
_ASCII_IDENT = re.compile(r"^[A-Za-z0-9_.\-/]+$")
_MULTI_WORD_ASCII = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)?[,!?;:\-]*\s+[A-Za-z]{2,}")
_SINGLE_WORD_PUNCT = re.compile(r'^["“]?[A-Za-z]{2,}(?:\.\.\.|[!?])["”]?$')
_LOCALE_CODE = re.compile(r"^[a-z]{2}(?:-[A-Za-z0-9]{2,4})?$")
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _is_human_string(s: str) -> bool:
    """Filtro estricto para distinguir texto humano de identificadores internos."""
    if not is_translatable(s):
        return False
    t = s.strip()
    if _CONTROL_CHARS.search(t):
        return False
    # Si tiene caracteres no-ASCII (japonés, chino, acentos, cirílico, etc.), casi seguro es texto
    if _NON_ASCII.search(t):
        # Descartar logs de debug tipo "[Tag] mensaje"
        if t.startswith("[") and "]" in t[:32]:
            return False
        return True
    # Si es ASCII puro, exigir al menos dos palabras con espacio (evita nombres de nodos/animaciones)
    # o una palabra con puntuación expresiva ("Nothing...", Wait!, What?).
    if _SINGLE_WORD_PUNCT.match(t):
        return True
    if _ASCII_IDENT.match(t):
        return False
    return bool(_MULTI_WORD_ASCII.search(t))


def extract_custom_monobehaviour(
    classname: str,
    data: dict,
    asset_path: str,
) -> Iterator[TextEntry]:
    """Extrae strings humanos de cualquier MonoBehaviour/ScriptableObject parseado."""
    if classname == "StringTable" and isinstance(data.get("m_TableData"), list):
        for entry in data["m_TableData"]:
            if isinstance(entry, dict):
                loc = entry.get("m_Localized")
                if isinstance(loc, str) and is_translatable(loc):
                    yield TextEntry(original=loc, tipo="mono:StringTable", origen=asset_path)
        return

    is_loc_class = any(tok in classname.lower() for tok in ("localiz", "stringtable", "language", "translation"))

    def walk(val) -> Iterator[str]:
        if isinstance(val, str):
            if is_loc_class:
                if is_translatable(val) and not _LOCALE_CODE.match(val.strip()) and not _CONTROL_CHARS.search(val):
                    yield val
            elif _is_human_string(val):
                yield val
        elif isinstance(val, dict):
            for k, v in val.items():
                if k in _SKIP_KEYS:
                    continue
                yield from walk(v)
        elif isinstance(val, list):
            for item in val:
                yield from walk(item)

    for text in walk(data):
        yield TextEntry(original=text, tipo=f"mono:{classname}", origen=asset_path)


def extract_raw_monobehaviour_strings(
    classname: str,
    raw: bytes,
    asset_path: str,
) -> Iterator[TextEntry]:
    """
    Fallback binario cuando read_typetree falla sobre un MonoBehaviour.
    Escanea strings UTF-8 alineados a 4 bytes (<uint32 len><utf8><pad>) desde offset 28,
    saltando el primer string (m_Name).
    """
    n = len(raw)
    if n < 36:
        return

    pos = 28
    # Saltar m_Name si es un string válido en offset 28
    name_len = struct.unpack_from("<I", raw, pos)[0]
    if 0 <= name_len <= 256 and pos + 4 + name_len <= n:
        pos += 4 + ((name_len + 3) & ~3)

    is_loc_class = any(tok in classname.lower() for tok in ("localiz", "stringtable", "language", "translation"))

    while pos + 4 <= n:
        slen = struct.unpack_from("<I", raw, pos)[0]
        if 2 <= slen <= 2048 and pos + 4 + slen <= n:
            chunk = raw[pos + 4 : pos + 4 + slen]
            try:
                text = chunk.decode("utf-8")
            except UnicodeDecodeError:
                pos += 4
                continue

            if is_loc_class:
                if is_translatable(text) and not _LOCALE_CODE.match(text.strip()) and not _CONTROL_CHARS.search(text):
                    yield TextEntry(original=text, tipo=f"mono:{classname}", origen=asset_path)
                    pos += 4 + ((slen + 3) & ~3)
                    continue
            elif _is_human_string(text):
                yield TextEntry(original=text, tipo=f"mono:{classname}", origen=asset_path)
                pos += 4 + ((slen + 3) & ~3)
                continue

        pos += 4
