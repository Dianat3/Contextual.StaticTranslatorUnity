@echo off
:: build.bat — Compila static-translator.exe con PyInstaller
:: Ejecutar desde la raíz del proyecto: build.bat
:: El exe queda en: cli\dist\static-translator.exe

setlocal
cd /d "%~dp0cli"

echo [1/3] Verificando dependencias...
python -m pip install -e . pyinstaller --quiet
if errorlevel 1 (
    echo ERROR: Fallo al instalar dependencias.
    exit /b 1
)

echo [2/3] Compilando exe...
python -m PyInstaller static_translator.spec --clean --noconfirm
if errorlevel 1 (
    echo ERROR: PyInstaller fallo.
    exit /b 1
)

echo [3/3] Listo.
echo.
echo   Ejecutable: cli\dist\static-translator.exe
echo.
echo Prueba rapida:
echo   cli\dist\static-translator.exe --help
echo   cli\dist\static-translator.exe extract "C:\ruta\al\juego" --output textos.csv
echo.
endlocal
