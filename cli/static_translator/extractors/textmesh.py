"""extractors/textmesh.py — TextMesh 3D legacy (tipo nativo, siempre tiene typetree)"""
from __future__ import annotations
import sys
from typing import Iterator
from .base import ExtractorBase, TextEntry, is_translatable


class TextMeshExtractor(ExtractorBase):
    @property
    def tipo(self) -> str: return "textmesh"
    @property
    def handled_unity_types(self) -> frozenset[str]: return frozenset({"TextMesh"})
    @property
    def handled_script_classes(self) -> frozenset[str]: return frozenset()

    def extract_from_data(self, data: dict, asset_path: str) -> Iterator[TextEntry]:
        text = data.get("m_Text") or data.get("m_text") or ""
        if isinstance(text, str) and is_translatable(text):
            yield TextEntry(original=text, tipo=self.tipo, origen=asset_path)

    def extract_native(self, obj, asset_path: str) -> Iterator[TextEntry]:
        try:
            data = obj.read_typetree()
            yield from self.extract_from_data(data, asset_path)
        except Exception as e:
            print(f"  [textmesh] {asset_path}: {e}", file=sys.stderr)
