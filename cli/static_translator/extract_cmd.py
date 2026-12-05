"""
extract_cmd.py — Lógica del subcomando `extract`.

Recorre todos los assets y bundles del juego, resuelve m_Script para los
MonoBehaviour usando TypeTreeGenerator (necesario para builds con stripped
typetrees), despacha al extractor correspondiente y guarda el CSV deduplicado.

Flujo:
  1. Detectar backend (Mono / IL2CPP).
  2. Inicializar StrippedTypetreeReader con la versión de Unity del juego.
  3. Cargar DLLs (Mono: Managed/*.dll | IL2CPP: dummy DLLs vía Cpp2IL).
  4. Escanear MonoScripts en los assets → mapa path_id → (asm, fullname, classname).
  5. Para cada archivo de asset:
       - Tipos nativos (TextMesh, TextAsset, …): extractor.extract_native(obj, path)
       - MonoBehaviour: reader.read(obj) → extractor.extract_from_data(data, path)
  6. Deduplicar y escribir CSV.
"""

from __future__ import annotations

import sys
from pathlib import Path

try:
    import UnityPy
except ImportError:
    sys.exit("Falta UnityPy. Instálalo con: pip install unitypy")

from .backend.detect import (
    Backend, BackendUnknownError, detect_backend,
    find_game_assembly, find_global_metadata, find_managed_dir,
)
from .backend.cpp2il import run_cpp2il
from .backend.typetree import StrippedTypetreeReader
from .csv_io import compute_id, merge_rows, read_csv, sanitize_utf8, write_csv
from .translate_cmd import _matches_source_lang
from .extractors.base import TextEntry
from .extractors.custom_mono import (
    extract_custom_monobehaviour,
    extract_raw_monobehaviour_strings,
)
from .extractors.dotnet_us import extract_dotnet_user_strings
from .extractors.il2cpp_metadata import extract_il2cpp_string_literals
from .extractors.registry import get_extractor_for_native, get_extractor_for_script

try:
    from rich.progress import track
    from rich.console import Console
    _console = Console(stderr=True)
    RICH = True
except ImportError:
    RICH = False


# ---------------------------------------------------------------------------
# Extensiones que nunca contienen assets Unity útiles
# ---------------------------------------------------------------------------

_SKIP_EXTENSIONS = {
    ".dll", ".exe", ".pdb",
    ".png", ".jpg", ".jpeg", ".tga", ".bmp", ".gif", ".webp",
    ".wav", ".ogg", ".mp3", ".mp4", ".webm", ".avi",
    ".shader", ".cso", ".hlsl", ".glsl",
    ".py", ".md",
    ".resS", ".resource",
}


def _iter_asset_files(game_root: Path):
    data_dirs = list(game_root.glob("*_Data"))
    if not data_dirs:
        data_dirs = [game_root]

    for data_dir in data_dirs:
        for path in data_dir.rglob("*"):
            if path.is_file() and path.suffix.lower() not in _SKIP_EXTENSIONS:
                yield path


# ---------------------------------------------------------------------------
# Procesamiento de un único archivo
# ---------------------------------------------------------------------------

def _process_file(
    filepath: Path,
    tt_reader: StrippedTypetreeReader,
    verbose: bool,
) -> list[TextEntry]:
    """Carga un archivo de asset y extrae todos los textos de él."""
    entries: list[TextEntry] = []
    asset_path = str(filepath)

    try:
        env = UnityPy.load(asset_path)
    except Exception as exc:
        if verbose:
            print(f"  [extract] No se pudo cargar {filepath.name}: {exc}", file=sys.stderr)
        return entries

    for obj in env.objects:
        type_name = obj.type.name

        # --- Tipos nativos (TextMesh, TextAsset, …) ---
        extractor = get_extractor_for_native(type_name)
        if extractor:
            try:
                for entry in extractor.extract_native(obj, asset_path):
                    entries.append(entry)
            except Exception as exc:
                if verbose:
                    print(f"  [native/{type_name}] {filepath.name}: {exc}", file=sys.stderr)
            continue

        # --- MonoBehaviour: usar StrippedTypetreeReader ---
        if type_name == "MonoBehaviour":
            classname, data = tt_reader.read(obj)
            if classname is None:
                continue
            if data is None:
                # Fallback binario si read_typetree falló (ej. ChapterData)
                try:
                    raw = bytes(obj.get_raw_data())
                    entries.extend(extract_raw_monobehaviour_strings(classname, raw, asset_path))
                except Exception:
                    pass
                continue
            extractor = get_extractor_for_script(classname)
            if extractor is not None:
                try:
                    for entry in extractor.extract_from_data(data, asset_path):
                        entries.append(entry)
                except Exception as exc:
                    if verbose:
                        print(f"  [mono/{classname}] {filepath.name}: {exc}", file=sys.stderr)
            else:
                # MonoBehaviour/ScriptableObject personalizado (ignorar metadatos internos de Live2D/TMP)
                if not classname.startswith(("Cubism", "TMP_")):
                    entries.extend(extract_custom_monobehaviour(classname, data, asset_path))

    return entries


# ---------------------------------------------------------------------------
# Comando principal
# ---------------------------------------------------------------------------

def run_extract(
    game_root: Path,
    output_csv: Path,
    backend_override: str | None = None,
    src_lang: str | None = None,
    verbose: bool = False,
) -> int:
    """
    Extrae todos los textos del juego y los guarda en output_csv.

    Returns
    -------
    int
        Número de entradas nuevas añadidas al CSV.
    """
    game_root = game_root.resolve()

    # --- 1. Detectar backend ---
    if backend_override:
        backend = Backend.MONO if backend_override.lower() == "mono" else Backend.IL2CPP
        print(f"Backend forzado: {backend.name}", file=sys.stderr)
    else:
        try:
            backend = detect_backend(game_root)
            print(f"Backend detectado: {backend.name}", file=sys.stderr)
        except BackendUnknownError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 0

    # --- 2. Detectar carpeta *_Data ---
    data_dirs = list(game_root.glob("*_Data"))
    game_data_dir = data_dirs[0] if data_dirs else game_root

    # --- 3. Detectar versión de Unity (necesaria para TypeTreeGenerator) ---
    unity_version: str | None = None
    # Intentar leer desde cualquier asset file
    for candidate in sorted(game_data_dir.glob("*.assets")):
        try:
            env = UnityPy.load(str(candidate))
            for key in env.files:
                ver = getattr(env.files[key], "unity_version", None)
                if ver:
                    unity_version = ver
                    break
        except Exception:
            pass
        if unity_version:
            break

    if not unity_version:
        # Fallback: buscar en globalgamemanagers
        for candidate in sorted(game_data_dir.glob("globalgame*")):
            try:
                env = UnityPy.load(str(candidate))
                for key in env.files:
                    ver = getattr(env.files[key], "unity_version", None)
                    if ver:
                        unity_version = ver
                        break
            except Exception:
                pass
            if unity_version:
                break

    if not unity_version:
        print("⚠ No se pudo detectar la versión de Unity. Usando '2022.3.0f1' como fallback.", file=sys.stderr)
        unity_version = "2022.3.0f1"
    else:
        print(f"Versión de Unity detectada: {unity_version}", file=sys.stderr)

    # --- 4. Inicializar StrippedTypetreeReader ---
    tt_reader = StrippedTypetreeReader(unity_version)

    try:
        if backend == Backend.IL2CPP:
            # IL2CPP: usar TypeTreeGenerator.load_il2cpp directo (sin bajar Cpp2IL externo)
            print("Cargando metadatos IL2CPP…", file=sys.stderr)
            game_assembly   = find_game_assembly(game_root)
            global_metadata = find_global_metadata(game_root)
            try:
                tt_reader.load_il2cpp(game_assembly, global_metadata)
            except Exception as e:
                print(f"⚠ load_il2cpp directo falló ({e}); intentando Cpp2IL…", file=sys.stderr)
                try:
                    dummy_dll_dir = run_cpp2il(game_assembly, global_metadata)
                    tt_reader.load_dlls(dummy_dll_dir)
                except Exception as e2:
                    print(f"⚠ Cpp2IL falló: {e2}", file=sys.stderr)
                    print("  Continuando sin DLL dummy (los MonoBehaviour IL2CPP no se podrán leer).", file=sys.stderr)
        else:
            # Mono: cargar DLLs desde Managed/
            managed_dir = find_managed_dir(game_root)
            tt_reader.load_dlls(managed_dir)
    except Exception as e:
        print(f"⚠ No se pudieron cargar DLLs: {e}", file=sys.stderr)
        print("  Solo se extraerán tipos nativos (TextAsset, etc.).", file=sys.stderr)

    # --- 5. Escanear MonoScripts (construir mapa path_id → clase) ---
    print("Escaneando MonoScripts…", file=sys.stderr)
    tt_reader.scan_monoscripts(game_data_dir)

    # --- 6. Recopilar archivos y extraer textos ---
    asset_files = list(_iter_asset_files(game_root))
    print(f"Archivos a procesar: {len(asset_files)}", file=sys.stderr)

    all_entries: list[TextEntry] = []

    if backend == Backend.MONO:
        try:
            managed_dir = find_managed_dir(game_root)
            all_entries.extend(extract_dotnet_user_strings(managed_dir))
        except Exception as e:
            if verbose:
                print(f"  [dotnet_us] {e}", file=sys.stderr)
    elif backend == Backend.IL2CPP:
        try:
            gm_path = find_global_metadata(game_root)
            all_entries.extend(extract_il2cpp_string_literals(gm_path))
        except Exception as e:
            if verbose:
                print(f"  [il2cpp_metadata] {e}", file=sys.stderr)

    if RICH:
        iterator = track(asset_files, description="Extrayendo textos…", console=_console)
    else:
        iterator = asset_files

    for filepath in iterator:
        entries = _process_file(filepath, tt_reader, verbose)
        all_entries.extend(entries)
        if verbose and entries:
            for e in entries:
                print(f"  [{e.tipo}] {e.original[:60]!r}  ({filepath.name})", file=sys.stderr)

    print(f"Textos encontrados (con duplicados): {len(all_entries)}", file=sys.stderr)

    # --- 7. Convertir a filas CSV ---
    new_rows = []
    skipped_lang = 0
    for entry in all_entries:
        orig_clean = sanitize_utf8(entry.original)
        if src_lang and not _matches_source_lang(orig_clean, src_lang):
            skipped_lang += 1
            continue
        new_rows.append({
            "id":         compute_id(orig_clean),
            "original":   orig_clean,
            "traduccion": "",
            "tipo":       entry.tipo,
            "origen":     entry.origen,
        })
    if skipped_lang:
        print(f"Omitidos {skipped_lang} textos de otros idiomas distintos a '{src_lang}'.", file=sys.stderr)

    # --- 8. Deduplicar y merge con CSV existente ---
    existing = read_csv(output_csv)
    merged, added = merge_rows(existing, new_rows)
    write_csv(output_csv, merged)

    print(f"Filas en CSV: {len(merged)} total ({added} nuevas)", file=sys.stderr)
    return added
