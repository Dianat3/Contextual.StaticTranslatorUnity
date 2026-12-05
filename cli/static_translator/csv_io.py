"""
csv_io.py — Contrato de lectura/escritura del CSV.

IMPORTANTE: la función `compute_id()` y la función `normalize_text()` deben
producir resultados idénticos a sus equivalentes en C# (IdHash.cs).
Si cambias la lógica aquí, cámbiala también allí y regenera el CSV completo.
"""

from __future__ import annotations

import csv
import hashlib
import re
from pathlib import Path
from typing import Iterator

# Evitar "_csv.Error: field larger than field limit (131072)" en textos/assets largos
try:
    csv.field_size_limit(10 * 1024 * 1024)
except OverflowError:
    csv.field_size_limit(2**31 - 1)

# ---------------------------------------------------------------------------
# Columnas (orden fijo, no cambiar sin actualizar el cargador C#)
# ---------------------------------------------------------------------------
CSV_COLUMNS = ["id", "original", "traduccion", "tipo", "origen"]
ENCODING = "utf-8-sig"


# ---------------------------------------------------------------------------
# Normalización e ID  (¡mismo algoritmo en IdHash.cs!)
# ---------------------------------------------------------------------------

_MULTI_SPACE = re.compile(r"[ \t]+")


def sanitize_utf8(text: str) -> str:
    """Elimina surrogates UTF-16 inválidos para evitar errores al codificar UTF-8."""
    try:
        text.encode("utf-8")
        return text
    except UnicodeEncodeError:
        return text.encode("utf-8", errors="replace").decode("utf-8")


def normalize_text(text: str) -> str:
    """
    Normalización canónica del texto para calcular el id.

    1. Limpiar surrogates inválidos.
    2. strip() — quitar espacios/newlines del extremo.
    3. Unificar saltos de línea a \\n.
    4. Colapsar runs de espacios/tabs inline a un único espacio.

    NO modifica mayúsculas ni puntuación: el id debe reflejar el texto real.
    """
    text = sanitize_utf8(text).strip()
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _MULTI_SPACE.sub(" ", text)
    return text


def compute_id(original: str) -> str:
    """
    Calcula el id estable de un texto: sha1(normalized)[:16].

    Los primeros 16 caracteres hex de SHA-1 dan 2^64 combinaciones,
    suficiente para evitar colisiones en un juego.
    """
    normalized = normalize_text(original)
    return hashlib.sha1(normalized.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------

def read_csv(path: Path) -> list[dict]:
    """
    Lee el CSV de traducciones y devuelve una lista de dicts con las columnas.
    Tolera columnas extra (las ignora) y CSV vacíos.
    """
    if not path.exists():
        return []
    rows = []
    with path.open(encoding=ENCODING, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)
    return rows


def iter_pending(path: Path) -> Iterator[dict]:
    """Genera solo las filas que tienen 'traduccion' vacía."""
    for row in read_csv(path):
        if not row.get("traduccion", "").strip():
            yield row


# ---------------------------------------------------------------------------
# Escritura
# ---------------------------------------------------------------------------

def write_csv(path: Path, rows: list[dict], *, append: bool = False) -> None:
    """
    Escribe (o añade) filas al CSV.

    - Siempre con utf-8-sig y newline=''.
    - Usa el módulo csv para manejar comas, comillas y saltos dentro del texto.
    - En modo append=True escribe sin cabecera si el archivo ya existe.
    """
    mode = "a" if (append and path.exists()) else "w"
    write_header = not (append and path.exists())

    with path.open(mode=mode, encoding=ENCODING, newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=CSV_COLUMNS,
            extrasaction="ignore",   # ignorar columnas extra en el dict
            lineterminator="\n",
        )
        if write_header:
            writer.writeheader()
        writer.writerows(rows)


def merge_rows(existing: list[dict], new_rows: list[dict]) -> list[dict]:
    """
    Combina filas existentes con las nuevas, deduplicando por 'original'.

    - Mantiene las traducciones ya existentes.
    - Agrega filas nuevas al final.
    - Si el mismo texto aparece en varios tipos, se queda con la primera aparición.
    """
    seen: dict[str, dict] = {}
    for row in existing:
        key = row.get("original", "")
        if key not in seen:
            seen[key] = row

    added = 0
    for row in new_rows:
        key = row.get("original", "")
        if key not in seen:
            seen[key] = row
            added += 1

    return list(seen.values()), added
