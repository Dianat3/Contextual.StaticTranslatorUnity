"""
auto_cmd.py — Orquesta el flujo completo: extract → translate → install.

Uso:
    python -m static_translator auto <CARPETA_JUEGO> <IDIOMA_DESTINO> [IDIOMA_ORIGEN]

Ejemplo:
    python -m static_translator auto D:/Juego es ja
"""

from __future__ import annotations

import sys
from pathlib import Path


def run_auto(
    game_root: Path,
    tgt_lang: str,
    src_lang: str = "ja",
    csv_path: Path | None = None,
    backend_override: str | None = None,
    model: str = "local-model",
    batch_size: int = 20,
    workers: int = 1,
    lm_url: str = "http://localhost:1234/v1/chat/completions",
    custom_font: str = "",
    auto_fit: bool = True,
    font_scale: float = 1.0,
    strip_accents: bool = False,
    lite: bool = False,
    verbose: bool = False,
    skip_extract: bool = False,
    skip_translate: bool = False,
    skip_install: bool = False,
    context: str = "",
    api_key: str = "",
) -> None:
    """
    Flujo completo: extraer → traducir → instalar BepInEx + loader + CSV.
    """
    game_root = game_root.resolve()

    # CSV por defecto: junto al .exe del juego
    if csv_path is None:
        csv_path = game_root / "static_translator.csv"

    # --- Detectar backend una sola vez (lo necesitan extract e install) ---
    from .backend.detect import Backend, BackendUnknownError, detect_backend

    if backend_override:
        backend = Backend.MONO if backend_override.lower() == "mono" else Backend.IL2CPP
    else:
        try:
            backend = detect_backend(game_root)
        except BackendUnknownError as e:
            _fail(f"No se pudo detectar el backend: {e}")
            raise SystemExit(1)

    is_il2cpp = (backend == Backend.IL2CPP)
    backend_label = "IL2CPP" if is_il2cpp else "Mono"

    _header(f"StaticTranslator — {src_lang} → {tgt_lang}  [{backend_label}]")
    _header(f"Juego: {game_root}")
    _header(f"CSV:   {csv_path}")
    print(file=sys.stderr)

    # ------------------------------------------------------------------ #
    # 1. EXTRACT                                                           #
    # ------------------------------------------------------------------ #
    if not skip_extract:
        _step("1/4", "Extrayendo textos del juego…")
        from .extract_cmd import run_extract
        try:
            added = run_extract(
                game_root=game_root,
                output_csv=csv_path,
                backend_override=backend_override or backend.name.lower(),
                src_lang=src_lang,
                verbose=verbose,
            )
            _ok(f"{added} textos nuevos en {csv_path.name}")
        except Exception as e:
            _fail(f"Extracción fallida: {e}")
            raise SystemExit(1)
    else:
        _step("1/4", "Extracción omitida (--skip-extract)")

    # ------------------------------------------------------------------ #
    # 2. TRANSLATE                                                         #
    # ------------------------------------------------------------------ #
    if not skip_translate:
        engine_label = "Modo Lite (deep-translator)" if lite else f"LM Studio ({lm_url})"
        _step("2/4", f"Traduciendo con {engine_label}…")
        from .translate_cmd import run_translate
        try:
            translated = run_translate(
                csv_path=csv_path,
                src_lang=src_lang,
                tgt_lang=tgt_lang,
                model=model,
                batch_size=batch_size,
                workers=workers,
                lm_url=lm_url,
                lite=lite,
                verbose=verbose,
                context=context,
                api_key=api_key,
            )
            _ok(f"{translated} filas traducidas")
        except Exception as e:
            _fail(f"Traducción fallida: {e}")
            raise SystemExit(1)
    else:
        _step("2/4", "Traducción omitida (--skip-translate)")

    # ------------------------------------------------------------------ #
    # 3. INSTALAR BepInEx (versión correcta según backend)                 #
    # ------------------------------------------------------------------ #
    if not skip_install:
        bepinex_label = "BepInEx 6 (IL2CPP)" if is_il2cpp else "BepInEx 5 (Mono)"
        _step("3/4", f"Instalando {bepinex_label}…")
        from .install_cmd import install_bepinex
        try:
            install_bepinex(game_root, is_il2cpp=is_il2cpp)
            _ok(f"{bepinex_label} listo")
        except Exception as e:
            _fail(f"BepInEx: {e}")
            raise SystemExit(1)

        # -------------------------------------------------------------- #
        # 4. INSTALAR LOADER + CSV                                        #
        # -------------------------------------------------------------- #
        _step("4/4", "Instalando loader y CSV de traducción…")
        from .install_cmd import install_loader, install_loader_config, install_translation
        try:
            plugin_dir = install_loader(game_root, is_il2cpp=is_il2cpp)
            install_translation(game_root, csv_path)
            install_loader_config(
                game_root,
                custom_font=custom_font,
                auto_fit=auto_fit,
                font_scale=font_scale,
                strip_accents=strip_accents,
            )
            _ok(f"Instalado en {plugin_dir}")
        except Exception as e:
            _fail(f"Instalación del loader: {e}")
            raise SystemExit(1)
    else:
        _step("3/4", "Instalación omitida (--skip-install)")
        _step("4/4", "Instalación omitida (--skip-install)")

    # ------------------------------------------------------------------ #
    # Resumen final                                                        #
    # ------------------------------------------------------------------ #
    print(file=sys.stderr)
    _header("¡Listo! Inicia el juego para ver la traducción.")
    plugin_dir = game_root / "BepInEx" / "plugins" / "StaticTranslator"
    print(f"\n  Plugin:    {plugin_dir}", file=sys.stderr)
    print(f"  CSV:       {plugin_dir / 'textos.csv'}", file=sys.stderr)
    print(f"  BepInEx log: {game_root / 'BepInEx' / 'LogOutput.log'}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Helpers de salida
# ---------------------------------------------------------------------------

def _header(msg: str) -> None:
    print(f"{'─' * 60}", file=sys.stderr)
    print(f"  {msg}", file=sys.stderr)


def _step(num: str, msg: str) -> None:
    print(f"\n[{num}] {msg}", file=sys.stderr)


def _ok(msg: str) -> None:
    print(f"  ✅ {msg}", file=sys.stderr)


def _fail(msg: str) -> None:
    print(f"  ❌ {msg}", file=sys.stderr)
