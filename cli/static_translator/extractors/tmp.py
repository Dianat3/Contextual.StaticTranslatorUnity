"""extractors/tmp.py — TextMeshPro / TextMeshProUGUI"""
from __future__ import annotations
from typing import Iterator
from .base import ExtractorBase, TextEntry, is_translatable


class TmpExtractor(ExtractorBase):
    @property
    def tipo(self) -> str: return "tmp"
    @property
    def handled_unity_types(self) -> frozenset[str]: return frozenset()
    @property
    def handled_script_classes(self) -> frozenset[str]:
        return frozenset({"TextMeshProUGUI", "TextMeshPro"})

    def extract_from_data(self, data: dict, asset_path: str) -> Iterator[TextEntry]:
        text = data.get("m_text") or data.get("m_Text") or ""
        if isinstance(text, str) and is_translatable(text):
            yield TextEntry(original=text, tipo=self.tipo, origen=asset_path)
