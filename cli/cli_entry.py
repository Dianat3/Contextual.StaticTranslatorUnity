"""
cli_entry.py — Punto de entrada para el exe compilado con PyInstaller.

No se usa al instalar el paquete con pip (eso usa __main__.py).
Aquí sí se pueden hacer imports absolutos porque este archivo
se ejecuta como top-level y el paquete static_translator está
disponible como módulo normal dentro del bundle.
"""

import sys
import io

# Forzar UTF-8 en stdout/stderr (consolas Windows con páginas de código antiguas)
if hasattr(sys.stdout, 'buffer'):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'buffer'):
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

from static_translator.__main__ import cli

if __name__ == '__main__':
    cli()
