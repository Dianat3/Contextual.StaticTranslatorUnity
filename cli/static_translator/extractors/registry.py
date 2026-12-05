"""
extractors/registry.py — Registro central de extractores.

Para añadir un nuevo tipo de texto:
  1. Importa tu extractor aquí.
  2. Añade una instancia a ACTIVE_EXTRACTORS.
  No hace falta tocar ningún otro módulo.
"""

from __future__ import annotations

from .base import ExtractorBase
from .tmp import TmpExtractor
from .ugui_text import UguiTextExtractor
from .textmesh import TextMeshExtractor
from .textasset import TextAssetExtractor
from .dropdown import DropdownExtractor

# ---------------------------------------------------------------------------
# Lista de extractores activos (orden: de mayor a menor prioridad)
# ---------------------------------------------------------------------------
ACTIVE_EXTRACTORS: list[ExtractorBase] = [
    TmpExtractor(),
    UguiTextExtractor(),
    TextMeshExtractor(),
    TextAssetExtractor(),
    DropdownExtractor(),
]

# ---------------------------------------------------------------------------
# Índices precalculados para el despacho rápido
# ---------------------------------------------------------------------------

# tipo Unity nativo → extractor
_NATIVE_INDEX: dict[str, ExtractorBase] = {}
# nombre de clase MonoScript → extractor
_SCRIPT_INDEX: dict[str, ExtractorBase] = {}

for _ext in ACTIVE_EXTRACTORS:
    for _t in _ext.handled_unity_types:
        _NATIVE_INDEX[_t] = _ext
    for _c in _ext.handled_script_classes:
        _SCRIPT_INDEX[_c] = _ext


def get_extractor_for_native(unity_type_name: str) -> ExtractorBase | None:
    """Devuelve el extractor para un tipo Unity nativo (p.ej. 'TextMesh')."""
    return _NATIVE_INDEX.get(unity_type_name)


def get_extractor_for_script(class_name: str) -> ExtractorBase | None:
    """Devuelve el extractor para un nombre de clase MonoScript."""
    return _SCRIPT_INDEX.get(class_name)
