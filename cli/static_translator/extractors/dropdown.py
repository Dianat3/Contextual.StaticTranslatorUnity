"""
extractors/dropdown.py — Extractor para Dropdown y TMP_Dropdown.

Los dropdowns almacenan una lista de opciones, cada una con un campo 'm_Text'
(UGUI Dropdown) o 'm_text' (TMP_Dropdown).

Campo habitual en UGUI Dropdown:
  m_Options → list of { m_Text: str, m_Image: {...} }

Campo habitual en TMP_Dropdown:
  m_Options → list of { m_Text: str, ... }

NOTA: verificar los nombres exactos contra el typetree real del juego,
ya que pueden variar entre versiones de Unity y del paquete TMP.
"""

from __future__ import annotations

from typing import Iterator

from .base import ExtractorBase, TextEntry, is_translatable


class DropdownExtractor(ExtractorBase):

    @property
    def tipo(self) -> str:
        return "dropdown"

    @property
    def handled_unity_types(self) -> frozenset[str]:
        return frozenset()

    @property
    def handled_script_classes(self) -> frozenset[str]:
        return frozenset({"Dropdown", "TMP_Dropdown"})

    def extract_from_data(self, data: dict, asset_path: str) -> Iterator[TextEntry]:
        options = data.get("m_Options", [])
        if not isinstance(options, list):
            return

        for option in options:
            if not isinstance(option, dict):
                continue

            # UGUI Dropdown usa m_Text; TMP_Dropdown también (verificar en typetree real)
            text = option.get("m_Text") or option.get("m_text") or option.get("text") or ""
            if not isinstance(text, str):
                continue

            if is_translatable(text):
                yield TextEntry(original=text, tipo=self.tipo, origen=asset_path)
