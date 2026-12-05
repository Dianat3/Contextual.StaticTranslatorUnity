"""
backend/cpp2il.py — Descarga y ejecución de Cpp2IL para generar DLL dummy en IL2CPP.

Cpp2IL convierte GameAssembly.dll + global-metadata.dat en DLL dummy que
UnityPy puede usar para leer los typetrees de MonoBehaviours.

Flujo:
  1. Comprobar si ya existe Cpp2IL en la caché (~/.static_translator/cpp2il/).
  2. Si no, descargar el release más reciente de GitHub.
  3. Ejecutar Cpp2IL con los archivos del juego.
  4. Guardar los DLL dummy en caché indexada por hash del GameAssembly.
  5. Devolver la carpeta con los DLL dummy.
"""

from __future__ import annotations

import hashlib
import os
import platform
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

try:
    import requests
except ImportError:
    requests = None  # type: ignore

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

GITHUB_API_URL = "https://api.github.com/repos/SamboyCoding/Cpp2IL/releases/latest"
CACHE_ROOT = Path.home() / ".static_translator"
CPP2IL_DIR = CACHE_ROOT / "cpp2il"


def _get_cache_root() -> Path:
    CACHE_ROOT.mkdir(parents=True, exist_ok=True)
    CPP2IL_DIR.mkdir(parents=True, exist_ok=True)
    return CPP2IL_DIR


def _game_hash(game_assembly: Path) -> str:
    """Hash rápido (primeros 64 KB) de GameAssembly.dll para indexar la caché."""
    h = hashlib.sha1()
    with game_assembly.open("rb") as f:
        h.update(f.read(65536))
    return h.hexdigest()[:16]


# ---------------------------------------------------------------------------
# Descarga de Cpp2IL
# ---------------------------------------------------------------------------

def _select_platform_asset(assets: list[dict]) -> tuple[str, str] | None:
    """Selecciona (nombre, url) del asset de Cpp2IL adecuado para la plataforma actual."""
    system = platform.system().lower()
    if system == "windows":
        # Preferir ejecutable standalone (ej. Cpp2IL-2022.0.7-Windows.exe) o zip de Windows
        for a in assets:
            name = a.get("name", "")
            low = name.lower()
            if "windows" in low and low.endswith(".exe"):
                return name, a["browser_download_url"]
        for a in assets:
            name = a.get("name", "")
            low = name.lower()
            if "windows" in low and low.endswith(".zip"):
                return name, a["browser_download_url"]
    elif system == "linux":
        for a in assets:
            name = a.get("name", "")
            if "linux" in name.lower():
                return name, a["browser_download_url"]
    elif system == "darwin":
        for a in assets:
            name = a.get("name", "")
            low = name.lower()
            if "macos" in low or "osx" in low:
                return name, a["browser_download_url"]
    else:
        raise RuntimeError(f"Plataforma no soportada por Cpp2IL: {system}")
    return None


def _exe_name() -> str:
    return "Cpp2IL.exe" if platform.system().lower() == "windows" else "Cpp2IL"


def download_cpp2il(force: bool = False) -> Path:
    """
    Descarga Cpp2IL si no está en la caché.

    Returns
    -------
    Path
        Ruta al ejecutable de Cpp2IL.
    """
    if requests is None:
        raise ImportError("Falta el paquete 'requests'. Instálalo con: pip install requests")

    _get_cache_root()
    exe = CPP2IL_DIR / _exe_name()
    if exe.exists() and not force:
        return exe

    print("Cpp2IL no encontrado en caché. Descargando desde GitHub…", file=sys.stderr)

    resp = requests.get(GITHUB_API_URL, timeout=15)
    resp.raise_for_status()
    release = resp.json()
    version = release.get("tag_name", "desconocida")

    selected = _select_platform_asset(release.get("assets", []))
    if not selected:
        available = [a["name"] for a in release.get("assets", [])]
        raise RuntimeError(
            f"No se encontró un asset compatible en la release {version} de Cpp2IL.\n"
            f"Assets disponibles: {available}"
        )

    asset_name, asset_url = selected
    print(f"  Descargando {asset_name} (v{version})…", file=sys.stderr)

    if asset_name.lower().endswith(".zip"):
        zip_path = CPP2IL_DIR / asset_name
        with requests.get(asset_url, stream=True, timeout=120) as r:
            r.raise_for_status()
            with zip_path.open("wb") as f:
                for chunk in r.iter_content(chunk_size=8192):
                    f.write(chunk)

        print(f"  Extrayendo en {CPP2IL_DIR}…", file=sys.stderr)
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(CPP2IL_DIR)
        zip_path.unlink(missing_ok=True)
    else:
        with requests.get(asset_url, stream=True, timeout=120) as r:
            r.raise_for_status()
            with exe.open("wb") as f:
                for chunk in r.iter_content(chunk_size=8192):
                    f.write(chunk)

    if not exe.exists():
        raise RuntimeError(
            f"El ejecutable '{exe.name}' no se encontró tras extraer Cpp2IL.\n"
            f"Contenido de {CPP2IL_DIR}: {list(CPP2IL_DIR.iterdir())}"
        )

    # En Linux/Mac, dar permisos de ejecución
    if platform.system().lower() != "windows":
        exe.chmod(exe.stat().st_mode | 0o111)

    print(f"  Cpp2IL listo: {exe}", file=sys.stderr)
    return exe


# ---------------------------------------------------------------------------
# Ejecución de Cpp2IL
# ---------------------------------------------------------------------------

def run_cpp2il(
    game_assembly: Path,
    global_metadata: Path,
    unity_version: str | None = None,
) -> Path:
    """
    Ejecuta Cpp2IL para generar los DLL dummy del juego.

    Parameters
    ----------
    game_assembly    : Path  — ruta a GameAssembly.dll
    global_metadata  : Path  — ruta a global-metadata.dat
    unity_version    : str   — versión de Unity, p.ej. '2021.3.10f1'.
                               Si es None, Cpp2IL intentará autodetectarla.

    Returns
    -------
    Path
        Carpeta que contiene los DLL dummy generados.
    """
    game_hash = _game_hash(game_assembly)
    output_dir = CACHE_ROOT / "cpp2il_cache" / game_hash
    output_dir.mkdir(parents=True, exist_ok=True)

    # Si ya existe la caché con DLLs, reutilizarla
    existing_dlls = list(output_dir.glob("*.dll"))
    if existing_dlls:
        print(
            f"  Cpp2IL: usando caché existente ({len(existing_dlls)} DLLs) en {output_dir}",
            file=sys.stderr,
        )
        return output_dir

    exe = download_cpp2il()

    cmd = [
        str(exe),
        "--game-path", str(game_assembly.parent),
        "--output-root", str(output_dir),
        "--skip-analysis",
        "--skip-metadata-txts",
        "--disable-registration-prompts",
    ]

    print(f"  Ejecutando Cpp2IL… (puede tardar 1-2 minutos)", file=sys.stderr)
    result = subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"Cpp2IL falló (código {result.returncode}).\n"
            f"stdout: {result.stdout[-2000:]}\n"
            f"stderr: {result.stderr[-2000:]}"
        )

    generated = list(output_dir.glob("*.dll"))
    if not generated:
        # Cpp2IL a veces crea subdirectorios
        generated = list(output_dir.rglob("*.dll"))

    if not generated:
        raise RuntimeError(
            f"Cpp2IL terminó sin errores pero no generó ningún DLL en '{output_dir}'."
        )

    print(f"  Cpp2IL generó {len(generated)} DLLs en {output_dir}", file=sys.stderr)
    return output_dir
