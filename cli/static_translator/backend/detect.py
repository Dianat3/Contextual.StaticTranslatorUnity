"""
backend/detect.py — Autodetección de Mono vs IL2CPP.

Dado el directorio raíz del juego (donde está el .exe), determina qué
backend de scripting usa Unity.  Si no se puede determinar, lanza
BackendUnknownError con instrucciones para usar --backend.
"""

from __future__ import annotations

from enum import Enum, auto
from pathlib import Path


class Backend(Enum):
    MONO   = auto()
    IL2CPP = auto()


class BackendUnknownError(Exception):
    """No se pudo detectar el backend automáticamente."""
    pass


def detect_backend(game_root: Path) -> Backend:
    """
    Detecta el backend de scripting del juego.

    Reglas (en orden de prioridad):
      1. IL2CPP: existe GameAssembly.dll  Y  <*>_Data/il2cpp_data/Metadata/global-metadata.dat
      2. Mono  : existe <*>_Data/Managed/Assembly-CSharp.dll
      3. Ninguna: lanza BackendUnknownError

    Parameters
    ----------
    game_root : Path
        Carpeta raíz del juego (donde está el .exe).

    Returns
    -------
    Backend
        Backend detectado.

    Raises
    ------
    BackendUnknownError
        Si no se puede determinar el backend.
    """
    game_root = game_root.resolve()

    # --- IL2CPP ---
    game_assembly = game_root / "GameAssembly.dll"
    metadata_candidates = list(game_root.glob("*_Data/il2cpp_data/Metadata/global-metadata.dat"))
    if game_assembly.exists() and metadata_candidates:
        return Backend.IL2CPP

    # --- Mono ---
    managed_dll_candidates = list(game_root.glob("*_Data/Managed/Assembly-CSharp.dll"))
    if managed_dll_candidates:
        return Backend.MONO

    # --- Fallback: carpeta Managed aunque no tenga Assembly-CSharp ---
    managed_dirs = list(game_root.glob("*_Data/Managed"))
    if managed_dirs and any(managed_dirs):
        return Backend.MONO

    raise BackendUnknownError(
        f"No se pudo detectar el backend de scripting en '{game_root}'.\n"
        "Usa la opción --backend con uno de los valores: mono, il2cpp\n\n"
        "Pistas:\n"
        "  IL2CPP → debe existir GameAssembly.dll en la raíz del juego\n"
        "           y <Juego>_Data/il2cpp_data/Metadata/global-metadata.dat\n"
        "  Mono   → debe existir <Juego>_Data/Managed/Assembly-CSharp.dll"
    )


def find_game_assembly(game_root: Path) -> Path:
    """Devuelve la ruta a GameAssembly.dll (IL2CPP). Lanza si no existe."""
    p = (game_root / "GameAssembly.dll").resolve()
    if not p.exists():
        raise FileNotFoundError(f"GameAssembly.dll no encontrado en '{game_root}'")
    return p


def find_global_metadata(game_root: Path) -> Path:
    """Devuelve la ruta a global-metadata.dat (IL2CPP). Lanza si no existe."""
    candidates = list(game_root.glob("*_Data/il2cpp_data/Metadata/global-metadata.dat"))
    if not candidates:
        raise FileNotFoundError(
            f"global-metadata.dat no encontrado bajo '{game_root}/*_Data/il2cpp_data/Metadata/'"
        )
    return candidates[0].resolve()


def find_managed_dir(game_root: Path) -> Path:
    """Devuelve la carpeta Managed/ (Mono). Lanza si no existe."""
    candidates = list(game_root.glob("*_Data/Managed"))
    if not candidates:
        raise FileNotFoundError(
            f"Carpeta Managed/ no encontrada bajo '{game_root}/*_Data/'"
        )
    return candidates[0].resolve()
