"""extractors/ugui_text.py — UnityEngine.UI.Text"""
from __future__ import annotations
from typing import Iterator
from .base import ExtractorBase, TextEntry, is_translatable


class UguiTextExtractor(ExtractorBase):
    @property
    def tipo(self) -> str: return "ugui"
    @property
    def handled_unity_types(self) -> frozenset[str]: return frozenset()
    @property
    def handled_script_classes(self) -> frozenset[str]:
        return frozenset({"Text"})

    def extract_from_data(self, data: dict, asset_path: str) -> Iterator[TextEntry]:
        text = data.get("m_Text") or data.get("m_text") or ""
        if isinstance(text, str) and is_translatable(text):
            yield TextEntry(original=text, tipo=self.tipo, origen=asset_path)
