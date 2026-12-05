"""
install_cmd.py — Instala BepInEx en el juego y despliega el loader + CSV de traducción.

Detecta automáticamente si el juego es Mono o IL2CPP e instala la versión correcta:
  - Mono   → BepInEx 5.x (estable)
  - IL2CPP → BepInEx 6.x bleeding-edge (el único con soporte IL2CPP activo)

Pasos:
  1. Detectar si BepInEx ya está instalado (y si es la versión correcta).
  2. Si no: descargar desde GitHub y descomprimirlo.
  3. Localizar el .dll del loader (compilado o en el repositorio de desarrollo).
  4. Copiar loader .dll a BepInEx/plugins/StaticTranslator/
  5. Copiar el CSV de traducción al mismo directorio.
"""

from __future__ import annotations

import io
import re
import shutil
import struct
import sys
import zipfile
from pathlib import Path

try:
    import requests
except ImportError:
    requests = None  # type: ignore

# ---------------------------------------------------------------------------
# URLs de descarga (Google Drive)
# ---------------------------------------------------------------------------

# BepInEx 5 (Mono)
BEPINEX5_VERSION = "5.4.23.6"
BEPINEX5_URL = "https://github.com/BepInEx/BepInEx/releases/download/v5.4.23.6/BepInEx_win_x64_5.4.23.6.zip"
BEPINEX5_X86_URL = "https://github.com/BepInEx/BepInEx/releases/download/v5.4.23.6/BepInEx_win_x86_5.4.23.6.zip"

# StaticTranslatorLoader.dll (Mono) — Google Drive
LOADER_MONO_URL = "https://drive.google.com/uc?export=download&id=1JS3zObQvO6tbjdlVqZ2Cpgy0ze4q2NlV"

# BepInEx 6 (IL2CPP) — bleeding-edge (soporta Unity 2020-2023 y Unity 6 / metadata v31)
BEPINEX6_VERSION = "6.0.0-be.793"
BEPINEX6_URL = (
    "https://builds.bepinex.dev/projects/bepinex_be/793/"
    "BepInEx-Unity.IL2CPP-win-x64-6.0.0-be.793%2Bdbc82f0.zip"
)
BEPINEX6_X86_URL = (
    "https://builds.bepinex.dev/projects/bepinex_be/793/"
    "BepInEx-Unity.IL2CPP-win-x86-6.0.0-be.793%2Bdbc82f0.zip"
)
LOADER_IL2CPP_URL = "https://drive.google.com/uc?export=download&id=1d1bXb8iONwFA3wBWIoUg6eDxrhcDWug7"

PLUGIN_DIR_NAME = "StaticTranslator"


# ---------------------------------------------------------------------------
# Detección
# ---------------------------------------------------------------------------

def _pe_arch(exe_path: Path) -> str | None:
    """Devuelve 'x86' o 'x64' leyendo la cabecera PE de un ejecutable/DLL."""
    try:
        with exe_path.open("rb") as f:
            head = f.read(0x40)
            if len(head) < 0x40 or head[:2] != b"MZ":
                return None
            pe_off = struct.unpack_from("<I", head, 0x3C)[0]
            f.seek(pe_off)
            pe = f.read(6)
            if len(pe) < 6 or pe[:4] != b"PE\x00\x00":
                return None
            machine = struct.unpack_from("<H", pe, 4)[0]
            if machine == 0x014C:
                return "x86"
            if machine == 0x8664:
                return "x64"
    except OSError:
        pass
    return None


def _detect_arch(game_root: Path) -> str:
    """Detecta si el juego Unity es de 32 bits ('x86') o 64 bits ('x64')."""
    for exe in game_root.glob("*.exe"):
        if "UnityCrashHandler" in exe.name:
            continue
        arch = _pe_arch(exe)
        if arch:
            return arch
    if (game_root / "UnityCrashHandler32.exe").exists():
        return "x86"
    return "x64"


def _bepinex5_installed(game_root: Path) -> bool:
    """BepInEx 5 (Mono) — core/BepInEx.dll."""
    return (game_root / "BepInEx" / "core" / "BepInEx.dll").exists()


def _bepinex6_installed(game_root: Path) -> bool:
    """BepInEx 6 (IL2CPP) — core/BepInEx.Core.dll."""
    return (game_root / "BepInEx" / "core" / "BepInEx.Core.dll").exists()


def _install_unstripped_corlib_if_needed(game_root: Path) -> None:
    """Si mscorlib.dll del juego Mono está recortado, instala unstripped_corlib y ajusta doorstop_config.ini."""
    is_stripped = False
    for mscorlib in game_root.glob("*_Data/Managed/mscorlib.dll"):
        try:
            is_stripped = b"GetPEKind" not in mscorlib.read_bytes()
        except OSError:
            pass
        break

    if not is_stripped:
        return

    corlib_zip = Path(__file__).parent / "bepinex" / "unstripped_corlib_win_x64.zip"
    if not corlib_zip.is_file():
        print(
            "  [install] ⚠ AVISO: mscorlib.dll está recortado (Unity Managed Stripping) y falta unstripped_corlib_win_x64.zip.",
            file=sys.stderr,
        )
        return

    dest_dir = game_root / "BepInEx" / "unstripped_corlib"
    dest_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(corlib_zip) as zf:
        zf.extractall(dest_dir)

    ini_path = game_root / "doorstop_config.ini"
    if ini_path.is_file():
        txt = ini_path.read_text(encoding="utf-8", errors="replace")
        new_txt = re.sub(
            r"(?m)^dll_search_path_override\s*=.*$",
            r"dll_search_path_override = BepInEx\\unstripped_corlib",
            txt,
        )
        if new_txt != txt:
            ini_path.write_text(new_txt, encoding="utf-8")

    print("  [install] ✅ mscorlib.dll recortado detectado → unstripped_corlib instalado automáticamente.", file=sys.stderr)


def _bepinex_installed_for(game_root: Path, is_il2cpp: bool) -> bool:
    if is_il2cpp:
        return _bepinex6_installed(game_root)
    return _bepinex5_installed(game_root)


# ---------------------------------------------------------------------------
# Descarga con barra de progreso
# ---------------------------------------------------------------------------

def _download_bytes(url: str, label: str) -> bytes:
    """Descarga una URL (incluyendo confirmación de Google Drive) y devuelve bytes."""
    if requests is None:
        raise ImportError("Falta 'requests'. Instálalo con: pip install requests")

    print(f"  [install] Descargando {label}…", file=sys.stderr)
    session = requests.Session()
    resp = session.get(url, timeout=180, stream=True)
    resp.raise_for_status()

    # Si Google Drive devuelve página HTML de confirmación/redirección
    ctype = resp.headers.get("content-type", "").lower()
    if "text/html" in ctype:
        html = resp.text
        m_id = re.search(r"[?&]id=([A-Za-z0-9_-]+)", url)
        m_confirm = re.search(r'name="confirm"\s+value="([^"]+)"', html) or re.search(
            r"confirm=([0-9A-Za-z_-]+)", html
        )
        if m_id:
            confirm = m_confirm.group(1) if m_confirm else "t"
            dl_url = f"https://drive.usercontent.google.com/download?id={m_id.group(1)}&export=download&confirm={confirm}"
            resp = session.get(dl_url, timeout=180, stream=True)
            resp.raise_for_status()

    total = int(resp.headers.get("content-length", 0))
    buf = io.BytesIO()
    downloaded = 0
    last_pct = -1

    for chunk in resp.iter_content(chunk_size=65536):
        buf.write(chunk)
        downloaded += len(chunk)
        if total:
            pct = downloaded * 100 // total
            if pct != last_pct and pct % 10 == 0:
                print(f"\r  [install] {label}: {pct}%   ", end="", file=sys.stderr)
                last_pct = pct

    if total:
        print(file=sys.stderr)
    return buf.getvalue()


def _download_zip(url: str, label: str) -> zipfile.ZipFile:
    """Descarga una URL y devuelve un ZipFile en memoria."""
    raw = _download_bytes(url, label)
    return zipfile.ZipFile(io.BytesIO(raw))


# ---------------------------------------------------------------------------
# BepInEx
# ---------------------------------------------------------------------------

def _find_bundled_bepinex_zip(is_il2cpp: bool, arch: str = "x64") -> Path | None:
    """Busca el ZIP de BepInEx empaquetado junto al paquete / .exe."""
    bep_dir = Path(__file__).parent / "bepinex"
    if not bep_dir.is_dir():
        return None
    pattern = f"*IL2CPP*win-{arch}*.zip" if is_il2cpp else f"BepInEx_win_{arch}_*.zip"
    matches = sorted(bep_dir.glob(pattern))
    return matches[0] if matches else None


def install_bepinex(game_root: Path, is_il2cpp: bool = False) -> None:
    """
    Instala BepInEx en game_root si no está ya (o si la arquitectura winhttp.dll no coincide).
    Usa el ZIP empaquetado (offline) primero y la URL como respaldo.
    """
    arch = _detect_arch(game_root)
    winhttp = game_root / "winhttp.dll"
    winhttp_arch = _pe_arch(winhttp) if winhttp.exists() else None
    arch_mismatch = winhttp_arch is not None and winhttp_arch != arch

    if _bepinex_installed_for(game_root, is_il2cpp) and not arch_mismatch:
        version_str = "6 (IL2CPP)" if is_il2cpp else "5 (Mono)"
        print(f"  [install] BepInEx {version_str} ({arch}) ya instalado.", file=sys.stderr)
        if not is_il2cpp:
            _install_unstripped_corlib_if_needed(game_root)
        return

    if arch_mismatch:
        print(f"  [install] ⚠ Arquitectura incorrecta en winhttp.dll ({winhttp_arch} vs {arch}). Reinstalando…", file=sys.stderr)

    # Si hay BepInEx de la versión equivocada, avisar
    if is_il2cpp and _bepinex5_installed(game_root):
        print("  [install] ⚠ Se detectó BepInEx 5 (Mono) pero el juego es IL2CPP.", file=sys.stderr)
        print("  [install]   Instalando BepInEx 6 (IL2CPP) encima…", file=sys.stderr)
    elif not is_il2cpp and _bepinex6_installed(game_root):
        print("  [install] ⚠ Se detectó BepInEx 6 (IL2CPP) pero el juego es Mono.", file=sys.stderr)
        print("  [install]   Instalando BepInEx 5 (Mono) encima…", file=sys.stderr)

    if is_il2cpp:
        label = f"BepInEx {BEPINEX6_VERSION} (IL2CPP {arch})"
        url   = BEPINEX6_X86_URL if arch == "x86" else BEPINEX6_URL
    else:
        label = f"BepInEx {BEPINEX5_VERSION} (Mono {arch})"
        url   = BEPINEX5_X86_URL if arch == "x86" else BEPINEX5_URL

    bundled_zip = _find_bundled_bepinex_zip(is_il2cpp, arch)
    if bundled_zip is not None:
        print(f"  [install] Extrayendo {label} (paquete local)…", file=sys.stderr)
        with zipfile.ZipFile(bundled_zip) as zf:
            zf.extractall(game_root)
    else:
        with _download_zip(url, label) as zf:
            print("  [install] Descomprimiendo…", file=sys.stderr)
            zf.extractall(game_root)

    if _bepinex_installed_for(game_root, is_il2cpp):
        print(f"  [install] ✅ {label} instalado correctamente.", file=sys.stderr)
        if not is_il2cpp:
            _install_unstripped_corlib_if_needed(game_root)
    else:
        raise RuntimeError(
            f"{label} no se instaló correctamente en '{game_root}'.\n"
            "Comprueba que el juego sea compatible con esta versión de BepInEx."
        )


# ---------------------------------------------------------------------------
# Loader .dll
# ---------------------------------------------------------------------------

def _find_loader_dll(is_il2cpp: bool = False) -> Path | None:
    """
    Busca el .dll del loader (Mono o IL2CPP) en este orden:
      1. Junto al paquete instalado (distribución): <package_dir>/loader/<dll>
      2. Build de Release/Debug del proyecto de desarrollo.
    """
    pkg_dir = Path(__file__).parent
    dll_name = "StaticTranslatorLoader.IL2CPP.dll" if is_il2cpp else "StaticTranslatorLoader.dll"
    proj_dir = "StaticTranslatorLoader.IL2CPP" if is_il2cpp else "StaticTranslatorLoader"

    # 1. Bundled (distribución con PyInstaller)
    bundled = pkg_dir / "loader" / dll_name
    if bundled.exists():
        return bundled

    # 2. Proyecto de desarrollo
    dev_root = pkg_dir.parent.parent  # StaticTraslatorUnity/
    for config in ("Release", "Debug"):
        for candidate in sorted(dev_root.glob(f"loader/{proj_dir}/bin/{config}/**/*.dll")):
            if candidate.name == dll_name:
                return candidate

    return None


def _build_loader() -> Path | None:
    """Compila el loader con 'dotnet build'. Devuelve la ruta al .dll o None."""
    import subprocess

    pkg_dir  = Path(__file__).parent
    dev_root = pkg_dir.parent.parent
    csproj   = dev_root / "loader" / "StaticTranslatorLoader" / "StaticTranslatorLoader.csproj"

    if not csproj.exists():
        print("  [install] Proyecto del loader (.csproj) no encontrado.", file=sys.stderr)
        return None

    print("  [install] Compilando loader con dotnet…", file=sys.stderr)
    result = subprocess.run(
        ["dotnet", "build", str(csproj), "-c", "Release", "--nologo", "-v", "quiet"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(f"  [install] dotnet build falló:\n{result.stderr}", file=sys.stderr)
        return None

    dll = _find_loader_dll()
    if dll:
        print(f"  [install] Loader compilado → {dll}", file=sys.stderr)
    return dll


def install_loader(game_root: Path, is_il2cpp: bool = False) -> Path:
    """
    Instala el loader .dll (Mono o IL2CPP) en BepInEx/plugins/StaticTranslator/.
    Usa el .dll empaquetado/local primero (offline) y la URL como respaldo.
    """
    plugin_dir = game_root / "BepInEx" / "plugins" / PLUGIN_DIR_NAME
    plugin_dir.mkdir(parents=True, exist_ok=True)
    dll_name = "StaticTranslatorLoader.IL2CPP.dll" if is_il2cpp else "StaticTranslatorLoader.dll"
    dest = plugin_dir / dll_name

    dll = _find_loader_dll(is_il2cpp=is_il2cpp)
    if dll is not None:
        shutil.copy2(dll, dest)
        print(f"  [install] Loader instalado → {dest}", file=sys.stderr)
        return plugin_dir

    dl_url = LOADER_IL2CPP_URL if is_il2cpp else LOADER_MONO_URL
    if dl_url:
        try:
            raw_dll = _download_bytes(dl_url, dll_name)
            if raw_dll[:2] == b"MZ":
                dest.write_bytes(raw_dll)
                print(f"  [install] Loader descargado e instalado → {dest}", file=sys.stderr)
                return plugin_dir
        except Exception as exc:
            print(f"  [install] ⚠ Error descargando loader: {exc}", file=sys.stderr)

    if not is_il2cpp:
        print("  [install] .dll no encontrado, intentando compilar…", file=sys.stderr)
        dll = _build_loader()
        if dll is not None:
            shutil.copy2(dll, dest)
            print(f"  [install] Loader instalado → {dest}", file=sys.stderr)
            return plugin_dir

    raise FileNotFoundError(
        f"No se encontró {dll_name}.\n"
        "Compílalo manualmente con dotnet build -c Release."
    )


# ---------------------------------------------------------------------------
# CSV de traducción
# ---------------------------------------------------------------------------

def install_translation(game_root: Path, csv_path: Path) -> Path:
    """
    Copia el CSV de traducción a BepInEx/plugins/StaticTranslator/textos.csv.
    """
    plugin_dir = game_root / "BepInEx" / "plugins" / PLUGIN_DIR_NAME
    plugin_dir.mkdir(parents=True, exist_ok=True)

    dest = plugin_dir / "textos.csv"
    shutil.copy2(csv_path, dest)
    print(f"  [install] Traducción instalada → {dest}", file=sys.stderr)
    return dest


def install_loader_config(
    game_root: Path,
    custom_font: str = "",
    auto_fit: bool = True,
    font_scale: float = 1.0,
    strip_accents: bool = False,
) -> Path:
    """
    Escribe BepInEx/config/com.static_translator.loader.cfg con las opciones
    de fuente personalizada, auto-ajuste y escala. Si custom_font apunta a un
    archivo .ttf/.otf existente, lo copia junto al plugin.
    """
    font_spec = (custom_font or "").strip()
    if font_spec:
        src_font = Path(font_spec)
        if src_font.is_file():
            plugin_dir = game_root / "BepInEx" / "plugins" / PLUGIN_DIR_NAME
            plugin_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_font, plugin_dir / src_font.name)
            font_spec = src_font.name
            print(f"  [install] Fuente copiada → {plugin_dir / src_font.name}", file=sys.stderr)

    cfg_dir = game_root / "BepInEx" / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = cfg_dir / "com.static_translator.loader.cfg"

    cfg_text = (
        "[General]\n"
        f"CsvPath = {game_root / 'BepInEx' / 'plugins' / PLUGIN_DIR_NAME / 'textos.csv'}\n"
        f"CustomFont = {font_spec}\n"
        f"AutoFit = {'true' if auto_fit else 'false'}\n"
        f"FontScale = {float(font_scale):.3f}\n"
        f"StripAccents = {'true' if strip_accents else 'false'}\n"
        "TranslateTypewriterPrefixes = false\n"
        "SafeMode = true\n"
    )
    cfg_path.write_text(cfg_text, encoding="utf-8")
    print(f"  [install] Configuración escrita → {cfg_path}", file=sys.stderr)
    return cfg_path
