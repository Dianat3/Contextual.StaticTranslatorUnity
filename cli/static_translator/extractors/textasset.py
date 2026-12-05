"""extractors/textasset.py — TextAsset (tipo nativo, siempre tiene typetree)"""
from __future__ import annotations
import csv as csv_module
import json
import re
import sys
import xml.etree.ElementTree as ET
from typing import Iterator
from .base import ExtractorBase, TextEntry, is_translatable

_EXT_JSON = {".json"}
_EXT_XML  = {".xml", ".xaml", ".uxml"}
_EXT_CSV  = {".csv", ".tsv"}
_KV_LINE_RE = re.compile(r"^([A-Za-z0-9_.\-]+)\s*:\s+(.+)$")
_IGNORED_ASSET_NAMES = {"PerformanceTestRunInfo", "PerformanceTestRunSettings"}
_LANG_CODE_RE = re.compile(r"^[a-z]{2}(?:-[A-Za-z]{2,8})?$")


class TextAssetExtractor(ExtractorBase):
    @property
    def tipo(self) -> str: return "textasset"
    @property
    def handled_unity_types(self) -> frozenset[str]: return frozenset({"TextAsset"})
    @property
    def handled_script_classes(self) -> frozenset[str]: return frozenset()

    def extract_from_data(self, data: dict, asset_path: str) -> Iterator[TextEntry]:
        # TextAsset no es MonoBehaviour, no debería llegar aquí; pero por si acaso:
        yield from self.extract_native(None, asset_path)

    def extract_native(self, obj, asset_path: str) -> Iterator[TextEntry]:
        if obj is None:
            return
        try:
            data = obj.read()
        except Exception as e:
            print(f"  [textasset] read() falló: {e}", file=sys.stderr)
            return

        raw = getattr(data, 'm_Script', None) or getattr(data, 'script', None) or b""
        if isinstance(raw, (bytes, bytearray)):
            if b"\x00" in raw:
                return
            try:
                content = raw.decode("utf-8", errors="replace")
            except Exception:
                return
        elif isinstance(raw, str):
            if "\x00" in raw:
                return
            content = raw
        else:
            return

        if not content.strip():
            return

        asset_name = getattr(data, 'm_Name', '') or ''
        if asset_name in _IGNORED_ASSET_NAMES:
            return
        ext = ("." + asset_name.rsplit(".", 1)[-1].lower()) if "." in asset_name else ""
        origin = f"{asset_path}::{asset_name}"

        stripped = content.lstrip()
        if ext in _EXT_JSON or (not ext and stripped.startswith(("{", "["))):
            yield from self._extract_json(content, origin)
        elif ext in _EXT_XML:
            yield from self._extract_xml(content, origin)
        elif ext in _EXT_CSV:
            delimiter = "\t" if ext == ".tsv" else ","
            yield from self._extract_csv_content(content, origin, delimiter=delimiter)
        elif not ext and self._looks_like_tsv(content):
            yield from self._extract_csv_content(content, origin, delimiter="\t")
        else:
            yield from self._extract_plain(content, origin)

    def _extract_plain(self, content, origin):
        lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
        if not lines:
            return

        kv_matches = sum(1 for ln in lines if _KV_LINE_RE.match(ln))
        is_kv_file = origin.lower().endswith((".yaml", ".yml", ".ini", ".lang")) or (
            len(lines) >= 3 and kv_matches / len(lines) >= 0.4
        )

        for line in lines:
            if is_kv_file:
                if line.startswith("#"):
                    continue
                m = _KV_LINE_RE.match(line)
                if m:
                    val = m.group(2).strip()
                    if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
                        val = val[1:-1]
                    if is_translatable(val):
                        yield TextEntry(original=val, tipo=self.tipo, origen=origin)
                    continue

            if is_translatable(line):
                yield TextEntry(original=line, tipo=self.tipo, origen=origin)

    def _extract_json(self, content, origin):
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            yield from self._extract_plain(content, origin)
            return
        yield from self._walk_json(data, origin)

    def _walk_json(self, node, origin):
        if isinstance(node, str):
            if is_translatable(node):
                yield TextEntry(original=node, tipo=self.tipo, origen=origin)
        elif isinstance(node, list):
            for item in node:
                yield from self._walk_json(item, origin)
        elif isinstance(node, dict):
            for v in node.values():
                yield from self._walk_json(v, origin)

    def _extract_xml(self, content, origin):
        try:
            root = ET.fromstring(content)
        except ET.ParseError:
            yield from self._extract_plain(content, origin)
            return
        for elem in root.iter():
            if elem.text and is_translatable(elem.text.strip()):
                yield TextEntry(original=elem.text.strip(), tipo=self.tipo, origen=origin)
            if elem.tail and is_translatable(elem.tail.strip()):
                yield TextEntry(original=elem.tail.strip(), tipo=self.tipo, origen=origin)

    @staticmethod
    def _looks_like_tsv(content: str) -> bool:
        lines = [ln for ln in content.splitlines()[:50] if ln.strip() and not ln.lstrip().startswith("#")]
        if len(lines) < 3:
            return False
        tab_lines = sum(1 for ln in lines if "\t" in ln)
        return tab_lines / len(lines) >= 0.5

    def _extract_csv_content(self, content, origin, delimiter: str = ","):
        try:
            lines = [ln for ln in content.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
            for idx, row in enumerate(csv_module.reader(lines, delimiter=delimiter)):
                # Omitir fila de cabecera si todas las celdas son códigos de idioma (ej. ja, en, zh-Hans)
                if idx == 0 and row and all(_LANG_CODE_RE.match(c.strip()) for c in row if c.strip()):
                    continue
                for cell in row:
                    val = cell.strip()
                    if is_translatable(val):
                        yield TextEntry(original=val, tipo=self.tipo, origen=origin)
        except Exception:
            yield from self._extract_plain(content, origin)
