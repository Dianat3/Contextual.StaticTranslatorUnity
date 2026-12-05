"""
validate.py — Script de validación (Paso 1 del plan de trabajo).

Recorre todos los assets y bundles de un juego Unity y cuenta cuántos
textos hay por tipo, sin extraer ni guardar nada.  Sirve para saber qué
módulos hacen falta antes de implementarlos.

Uso:
    python validate.py <carpeta_del_juego>
    python validate.py <carpeta_del_juego> --verbose
    python validate.py <carpeta_del_juego> --out report.txt

Requisitos:
    pip install unitypy rich
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

try:
    import UnityPy
except ImportError:
    sys.exit("Falta UnityPy. Instálalo con:  pip install unitypy")

try:
    from rich.console import Console
    from rich.table import Table
    from rich.progress import track
    RICH = True
except ImportError:
    RICH = False


# ---------------------------------------------------------------------------
# Clases de texto que se quieren detectar (nombre de clase Unity tal cual)
# ---------------------------------------------------------------------------

# MonoBehaviour: se detectan resolviendo m_Script → MonoScript → nombre de clase
MONOBEHAVIOUR_CLASSES = {
    "TextMeshProUGUI",
    "TextMeshPro",
    "Text",           # UnityEngine.UI.Text
    "Dropdown",       # UnityEngine.UI.Dropdown
    "TMP_Dropdown",
    "InputField",     # UnityEngine.UI.InputField
    "TMP_InputField",
    # Prioridad 2 (descomentarlos cuando se quieran buscar)
    # "UILabel",          # NGUI
    # "LanguageSourceAsset",  # I2 Localization
    # "StringTable",      # Unity Localization
}

# Tipos nativos de Unity (obj.type.name)
NATIVE_TYPES = {
    "TextMesh",
    "TextAsset",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _resolve_script_name(obj) -> str | None:
    """
    Dado un objeto MonoBehaviour, devuelve el nombre de clase del script
    (p.ej. 'TextMeshProUGUI') o None si no se puede resolver.
    """
    try:
        data = obj.read()
        script_ref = getattr(data, "m_Script", None)
        if script_ref is None:
            return None
        script_obj = script_ref.read()
        return getattr(script_obj, "m_ClassName", None) or getattr(script_obj, "m_Name", None)
    except Exception:
        return None


def _has_text_content(obj) -> bool:
    """Comprueba rápido si un TextAsset tiene contenido legible."""
    try:
        data = obj.read()
        content = getattr(data, "m_Script", None) or getattr(data, "script", None)
        if isinstance(content, (bytes, bytearray)):
            try:
                text = content.decode("utf-8", errors="replace")
            except Exception:
                return False
        elif isinstance(content, str):
            text = content
        else:
            return False
        # Consideramos que "tiene texto" si tiene al menos una letra
        return any(c.isalpha() for c in text[:500])
    except Exception:
        return False


def _iter_asset_files(game_root: Path):
    """
    Genera todas las rutas de archivos que UnityPy puede intentar abrir.
    Busca en <Juego>_Data/ y en StreamingAssets/.
    """
    data_dirs = list(game_root.glob("*_Data"))
    if not data_dirs:
        # Fallback: usar la carpeta raíz directamente
        data_dirs = [game_root]

    for data_dir in data_dirs:
        for path in data_dir.rglob("*"):
            if path.is_file() and path.suffix.lower() not in {
                ".dll", ".exe", ".pdb", ".png", ".jpg", ".jpeg",
                ".wav", ".ogg", ".mp3", ".mp4", ".webm",
                ".shader", ".cso", ".hlsl",
                ".py", ".txt",
            }:
                yield path


# ---------------------------------------------------------------------------
# Contador principal
# ---------------------------------------------------------------------------

def count_texts(game_root: Path, verbose: bool = False) -> dict[str, int]:
    """
    Recorre todos los assets del juego y devuelve un dict {tipo: count}.
    """
    counts: dict[str, int] = defaultdict(int)
    errors: list[str] = []
    files_scanned = 0

    asset_files = list(_iter_asset_files(game_root))

    if RICH:
        console = Console(stderr=True)
        iterator = track(asset_files, description="Escaneando assets…", console=console)
    else:
        print(f"Escaneando {len(asset_files)} archivos…", file=sys.stderr)
        iterator = asset_files

    for filepath in iterator:
        try:
            env = UnityPy.load(str(filepath))
        except Exception as e:
            errors.append(f"{filepath}: {e}")
            continue

        files_scanned += 1

        for obj in env.objects:
            type_name = obj.type.name

            # --- Tipos nativos ---
            if type_name in NATIVE_TYPES:
                if type_name == "TextAsset":
                    if _has_text_content(obj):
                        counts["textasset"] += 1
                        if verbose:
                            print(f"  [textasset] {filepath.name}")
                else:
                    counts[type_name.lower()] += 1
                    if verbose:
                        print(f"  [{type_name.lower()}] {filepath.name}")
                continue

            # --- MonoBehaviour: hay que resolver la clase ---
            if type_name == "MonoBehaviour":
                class_name = _resolve_script_name(obj)
                if class_name is None:
                    counts["monobehaviour_unknown"] += 1
                    continue

                if class_name in MONOBEHAVIOUR_CLASSES:
                    # Mapear a nombre corto
                    key = {
                        "TextMeshProUGUI": "tmp",
                        "TextMeshPro":     "tmp",
                        "Text":            "ugui_text",
                        "Dropdown":        "dropdown",
                        "TMP_Dropdown":    "dropdown",
                        "InputField":      "inputfield",
                        "TMP_InputField":  "inputfield",
                    }.get(class_name, class_name.lower())

                    counts[key] += 1
                    if verbose:
                        print(f"  [{key}] {class_name} en {filepath.name}")

    if errors and verbose:
        print(f"\n⚠ {len(errors)} archivos con error al abrir:", file=sys.stderr)
        for e in errors[:20]:
            print(f"  {e}", file=sys.stderr)

    counts["_files_scanned"] = files_scanned
    counts["_files_total"] = len(asset_files)
    counts["_errors"] = len(errors)
    return dict(counts)


# ---------------------------------------------------------------------------
# Presentación de resultados
# ---------------------------------------------------------------------------

TIPO_DESCRIPCION = {
    "tmp":                  "TextMeshPro / TextMeshProUGUI",
    "ugui_text":            "UnityEngine.UI.Text",
    "textmesh":             "TextMesh (3D legacy)",
    "textasset":            "TextAsset (txt/json/csv/xml…)",
    "dropdown":             "Dropdown / TMP_Dropdown",
    "inputfield":           "InputField / TMP_InputField (placeholder)",
    "monobehaviour_unknown":"MonoBehaviour sin typetree resuelto",
}

MODULO_REQUERIDO = {
    "tmp":        "extractors/tmp.py",
    "ugui_text":  "extractors/ugui_text.py",
    "textmesh":   "extractors/textmesh.py",
    "textasset":  "extractors/textasset.py",
    "dropdown":   "extractors/dropdown.py",
    "inputfield": "(cubierto por tmp.py y ugui_text.py)",
}


def print_report(counts: dict[str, int], out_path: Path | None = None):
    files_scanned = counts.pop("_files_scanned", 0)
    files_total   = counts.pop("_files_total", 0)
    n_errors      = counts.pop("_errors", 0)

    # Separar metadatos de los conteos reales
    text_counts = {k: v for k, v in counts.items() if not k.startswith("_")}

    lines = []
    lines.append(f"\n{'='*60}")
    lines.append(f"  INFORME DE VALIDACIÓN — StaticTranslatorUnity")
    lines.append(f"{'='*60}")
    lines.append(f"  Archivos escaneados : {files_scanned} / {files_total}")
    lines.append(f"  Errores al abrir    : {n_errors}")
    lines.append("")
    lines.append(f"  {'TIPO':<35} {'OBJETOS':>8}  MÓDULO NECESARIO")
    lines.append(f"  {'-'*35} {'-'*8}  {'-'*30}")

    total = 0
    for key, count in sorted(text_counts.items(), key=lambda x: -x[1]):
        desc   = TIPO_DESCRIPCION.get(key, key)
        modulo = MODULO_REQUERIDO.get(key, "—")
        lines.append(f"  {desc:<35} {count:>8}  {modulo}")
        total += count

    lines.append(f"  {'─'*75}")
    lines.append(f"  {'TOTAL':<35} {total:>8}")
    lines.append("")

    # Recomendación
    if text_counts:
        priority = [k for k in ("tmp", "ugui_text", "textmesh", "textasset", "dropdown") if text_counts.get(k, 0) > 0]
        lines.append(f"  ✅ Módulos prioritarios para este juego: {', '.join(priority) or 'ninguno detectado'}")
    if text_counts.get("monobehaviour_unknown", 0) > 0:
        lines.append(f"  ⚠ Hay MonoBehaviours sin typetree resuelto. Puede indicar IL2CPP sin DLL dummy.")
    lines.append(f"{'='*60}\n")

    report = "\n".join(lines)
    print(report)

    if out_path:
        out_path.write_text(report, encoding="utf-8")
        print(f"Informe guardado en: {out_path}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Valida cuántos textos hay por tipo en un juego Unity (sin extraer nada).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("game_root", metavar="CARPETA_JUEGO",
                        help="Carpeta raíz del juego (donde está el .exe)")
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="Mostrar cada objeto encontrado")
    parser.add_argument("--out", metavar="ARCHIVO",
                        help="Guardar el informe en un archivo de texto")

    args = parser.parse_args()
    game_root = Path(args.game_root).resolve()

    if not game_root.exists():
        sys.exit(f"Error: la carpeta '{game_root}' no existe.")

    print(f"Juego: {game_root}", file=sys.stderr)

    counts = count_texts(game_root, verbose=args.verbose)
    out_path = Path(args.out) if args.out else None
    print_report(counts, out_path)


if __name__ == "__main__":
    main()
