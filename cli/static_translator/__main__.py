"""
__main__.py — Punto de entrada de la CLI.

Uso:
    static-translator extract <carpeta_juego> [opciones]
    static-translator translate <csv> [opciones]
    python -m static_translator extract ...
"""
from __future__ import annotations

import sys

from pathlib import Path

try:
    import click
except ImportError:
    sys.exit("Falta 'click'. Instálalo con: pip install click")


@click.group(invoke_without_command=True)
@click.version_option("0.1.0", prog_name="static-translator")
@click.pass_context
def cli(ctx: click.Context):
    """
    StaticTranslatorUnity - Extrae y traduce textos de juegos Unity.

    Sin subcomandos abre la interfaz gráfica (GUI).
    Subcomandos:\n
      gui       - Abre la interfaz gráfica.\n
      extract   - Extrae textos del juego a un CSV.\n
      translate - Traduce el CSV con LM Studio.\n
      auto      - Extrae + traduce + instala (flujo completo).
    """
    if ctx.invoked_subcommand is None:
        from .gui import run_gui
        run_gui()


@cli.command()
def gui():
    """Abre la interfaz gráfica."""
    from .gui import run_gui
    run_gui()


# ---------------------------------------------------------------------------
# Subcomando: extract
# ---------------------------------------------------------------------------

@cli.command()
@click.argument("game_root", metavar="CARPETA_JUEGO",
                type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option("--output", "-o", default="textos.csv", show_default=True,
              type=click.Path(path_type=Path),
              help="Ruta del CSV de salida.")
@click.option("--backend", type=click.Choice(["mono", "il2cpp"], case_sensitive=False),
              default=None,
              help="Forzar backend (omitir para autodetección).")
@click.option("--src", default=None,
              help="Filtrar textos por idioma de origen (ej. en, ja, zh, ko).")
@click.option("--verbose", "-v", is_flag=True, help="Mostrar cada texto extraído.")
def extract(game_root: Path, output: Path, backend: str | None, src: str | None, verbose: bool):
    """
    Extrae todos los textos del juego y los guarda en un CSV.

    CARPETA_JUEGO es la carpeta raíz del juego (donde está el .exe).
    """
    from .extract_cmd import run_extract
    added = run_extract(
        game_root=game_root,
        output_csv=output,
        backend_override=backend,
        src_lang=src,
        verbose=verbose,
    )
    click.echo(f"✅ {added} textos nuevos añadidos → {output}")


# ---------------------------------------------------------------------------
# Subcomando: translate
# ---------------------------------------------------------------------------

@cli.command()
@click.argument("csv_path", metavar="CSV",
                type=click.Path(exists=True, path_type=Path))
@click.option("--src", default="en", show_default=True,
              help="Idioma de origen (ej. en, ja, zh).")
@click.option("--tgt", required=True,
              help="Idioma de destino (ej. es, fr, de).")
@click.option("--model", default="local-model", show_default=True,
              help="Nombre del modelo en LM Studio.")
@click.option("--batch-size", default=20, show_default=True,
              help="Textos por llamada al LLM.")
@click.option("--workers", default=1, show_default=True,
              help="Cantidad de workers en paralelo para traducir lotes.")
@click.option("--lm-url", default="http://localhost:1234/v1/chat/completions",
              show_default=True, help="URL del servidor LM Studio.")
@click.option("--glossary", type=click.Path(path_type=Path), default=None,
              help="CSV de glosario (columnas: termino,traduccion).")
@click.option("--save-every", default=50, show_default=True,
              help="Guardar progreso cada N filas.")
@click.option("--lite", is_flag=True,
              help="Modo Lite: usa deep-translator en lugar de LM Studio.")
@click.option("--context", default="", show_default=True,
              help="Contexto extra sobre el juego para el LLM (género, tono, etc.).")
@click.option("--verbose", "-v", is_flag=True, help="Mostrar cada traducción.")
def translate(
    csv_path: Path,
    src: str,
    tgt: str,
    model: str,
    batch_size: int,
    workers: int,
    lm_url: str,
    glossary: Path | None,
    save_every: int,
    lite: bool,
    context: str,
    verbose: bool,
):
    """
    Traduce las filas pendientes del CSV usando LM Studio o Modo Lite.

    CSV es la ruta al CSV generado por `extract`.
    """
    from .translate_cmd import run_translate
    translated = run_translate(
        csv_path=csv_path,
        src_lang=src,
        tgt_lang=tgt,
        model=model,
        batch_size=batch_size,
        workers=workers,
        glossary_path=glossary,
        lm_url=lm_url,
        save_every=save_every,
        lite=lite,
        verbose=verbose,
        context=context,
    )
    click.echo(f"✅ {translated} filas traducidas → {csv_path}")



# ---------------------------------------------------------------------------
# Subcomando: auto
# ---------------------------------------------------------------------------

@cli.command()
@click.argument("game_root", metavar="CARPETA_JUEGO",
                type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.argument("tgt_lang", metavar="IDIOMA_DESTINO")
@click.argument("src_lang", metavar="IDIOMA_ORIGEN", default="ja")
@click.option("--csv", "csv_path", default=None,
              type=click.Path(path_type=Path),
              help="Ruta del CSV (default: <juego>/static_translator.csv).")
@click.option("--backend", type=click.Choice(["mono", "il2cpp"], case_sensitive=False),
              default=None, help="Forzar backend (omitir para autodetección).")
@click.option("--model", default="local-model", show_default=True,
              help="Modelo de LM Studio.")
@click.option("--batch-size", default=20, show_default=True,
              help="Textos por llamada al LLM.")
@click.option("--workers", default=1, show_default=True,
              help="Cantidad de workers en paralelo para traducir lotes.")
@click.option("--lm-url", default="http://localhost:1234/v1/chat/completions",
              show_default=True, help="URL del servidor LM Studio.")
@click.option("--custom-font", default="", show_default=True,
              help="Ruta a .ttf/.otf o nombre de fuente del sistema.")
@click.option("--auto-fit/--no-auto-fit", default=True, show_default=True,
              help="Ajustar texto automáticamente para que quepa en su contenedor.")
@click.option("--strip-accents/--no-strip-accents", default=False, show_default=True,
              help="Quitar tildes (áéíóúüñ) y signos ¿¡ al mostrar la traducción.")
@click.option("--font-scale", default=1.0, show_default=True,
              help="Escala de la fuente respecto a su tamaño original.")
@click.option("--skip-extract",   is_flag=True, help="Saltar extracción (usar CSV existente).")
@click.option("--skip-translate", is_flag=True, help="Saltar traducción.")
@click.option("--skip-install",   is_flag=True, help="Saltar instalación de BepInEx y loader.")
@click.option("--lite",           is_flag=True, help="Modo Lite: usa deep-translator en lugar de LM Studio.")
@click.option("--context",        default="", show_default=True,
              help="Contexto extra sobre el juego para el LLM (género, tono, etc.).")
@click.option("--verbose", "-v",  is_flag=True, help="Salida detallada.")
def auto(
    game_root: Path,
    tgt_lang: str,
    src_lang: str,
    csv_path: Path | None,
    backend: str | None,
    model: str,
    batch_size: int,
    workers: int,
    lm_url: str,
    custom_font: str,
    auto_fit: bool,
    strip_accents: bool,
    font_scale: float,
    skip_extract: bool,
    skip_translate: bool,
    skip_install: bool,
    lite: bool,
    context: str,
    verbose: bool,
):
    """
    Flujo completo: extrae textos, los traduce e instala el loader en el juego.

    \b
    Ejemplos:
      auto D:/Juego es ja          # japonés → español
      auto D:/Juego en zh          # chino → inglés
      auto D:/Juego es --skip-translate  # solo extraer e instalar
    """
    from .auto_cmd import run_auto
    run_auto(
        game_root=game_root,
        tgt_lang=tgt_lang,
        src_lang=src_lang,
        csv_path=csv_path,
        backend_override=backend,
        model=model,
        batch_size=batch_size,
        workers=workers,
        lm_url=lm_url,
        custom_font=custom_font,
        auto_fit=auto_fit,
        font_scale=font_scale,
        strip_accents=strip_accents,
        lite=lite,
        verbose=verbose,
        skip_extract=skip_extract,
        skip_translate=skip_translate,
        skip_install=skip_install,
        context=context,
    )


if __name__ == "__main__":
    cli()
