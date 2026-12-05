"""
extractors/base.py — Interfaz común de todos los extractores de texto.

Cada extractor:
  - Declara qué clases de MonoScript o tipos nativos maneja.
  - Implementa extract_from_data(data, asset_path) que recibe el dict
    ya parseado (ya sea por read_typetree() normal o por TypeTreeGenerator)
    y devuelve cero o más TextEntry.
  - Opcionalmente implementa extract_native(obj, asset_path) para tipos
    nativos (TextMesh, TextAsset) que sí tienen typetree siempre.

Esto desacopla la resolución del typetree (responsabilidad de extract_cmd)
de la extracción de campos (responsabilidad de cada extractor).
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterator


# ---------------------------------------------------------------------------
# Resultado de un extractor
# ---------------------------------------------------------------------------

@dataclass
class TextEntry:
    original: str
    tipo: str
    origen: str


# ---------------------------------------------------------------------------
# Interfaz base
# ---------------------------------------------------------------------------

class ExtractorBase(ABC):

    @property
    @abstractmethod
    def tipo(self) -> str:
        """Identificador corto del tipo ('tmp', 'ugui', 'textmesh', …)."""

    @property
    @abstractmethod
    def handled_unity_types(self) -> frozenset[str]:
        """Tipos Unity nativos que maneja (ej. {'TextMesh', 'TextAsset'})."""

    @property
    @abstractmethod
    def handled_script_classes(self) -> frozenset[str]:
        """Clases MonoScript que maneja (ej. {'TextMeshProUGUI'})."""

    # --- Modo 1: MonoBehaviour con data ya resuelto (stripped o normal) ---
    def extract_from_data(self, data: dict, asset_path: str) -> Iterator[TextEntry]:
        """
        Extrae textos desde el dict de campos ya parseado.
        Implementar en extractores de MonoBehaviour.
        """
        return iter([])

    # --- Modo 2: Tipo nativo (TextMesh, TextAsset) — siempre tiene typetree ---
    def extract_native(self, obj, asset_path: str) -> Iterator[TextEntry]:
        """
        Extrae textos de un objeto nativo de Unity (siempre tiene typetree).
        Implementar en extractores de tipos nativos.
        """
        return iter([])


# ---------------------------------------------------------------------------
# Filtro de texto
# ---------------------------------------------------------------------------

_MULTI_SPACE = re.compile(r'[ \t]+')
_GUID_FULL   = re.compile(r'^[0-9a-fA-F]{32}$')
_GUID_DASH   = re.compile(r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$')
_PATH_LIKE   = re.compile(r'^[^\s]+[/\\][^\s]+$')
_SNAKE_CASE  = re.compile(r'^[a-zA-Z_][a-zA-Z0-9_]*$')
_CTRL_CHARS  = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffd]')


def is_translatable(text: str, min_length: int = 2) -> bool:
    if not text or len(text) > 20000 or len(text.strip()) < min_length:
        return False
    if _CTRL_CHARS.search(text):
        return False
    t = text.strip()
    if not any(c.isalpha() for c in t):
        return False
    if _GUID_FULL.match(t) or _GUID_DASH.match(t):
        return False
    if _PATH_LIKE.match(t):
        return False
    # snake_case puro sin espacios
    if _SNAKE_CASE.match(t) and '_' in t and ' ' not in t:
        return False
    return True
