# static_translator.spec  —  PyInstaller 6.x
# Uso:  cd cli && python -m PyInstaller static_translator.spec --clean --noconfirm
# Exe:  cli/dist/static-translator.exe

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

# Recopilar datos y submódulos antes del Analysis
unitypy_datas = collect_data_files('UnityPy')
ttg_datas     = collect_data_files('TypeTreeGeneratorAPI')
unitypy_hidden = collect_submodules('UnityPy')
ttg_hidden     = collect_submodules('TypeTreeGeneratorAPI')
dt_hidden      = collect_submodules('deep_translator')
pkg_hidden     = collect_submodules('static_translator')

bundled_datas = [
    ('static_translator/loader/*', 'static_translator/loader'),
    ('static_translator/bepinex/*', 'static_translator/bepinex'),
    ('static_translator/assets/*', 'static_translator/assets'),
]

a = Analysis(
    ['cli_entry.py'],
    pathex=['.'],
    binaries=[],
    datas=unitypy_datas + ttg_datas + bundled_datas,
    hiddenimports=(
        unitypy_hidden
        + ttg_hidden
        + dt_hidden
        + pkg_hidden
        + [
            'click._compat',
            'lxml',
            'lxml.etree',
            'Crypto',
            'Crypto.Cipher',
            'xml.etree.ElementTree',
            'pythonnet',
            'clr',
            'clr_loader',
            'PyQt6',
            'PyQt6.QtCore',
            'PyQt6.QtGui',
            'PyQt6.QtWidgets',
            'PyQt6.QtSvg',
        ]
    ),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'matplotlib', 'torch', 'tensorflow', 'numpy', 'pandas',
        'scipy', 'pyarrow', 'numba', 'llvmlite',
        'jupyter', 'IPython', 'cv2',
        'pytest', 'py', 'jinja2', 'unittest', 'pydoc', 'doctest', 'xmlrpc',
        'tkinter', 'PyQt6.QtWebEngineCore', 'PyQt6.QtWebEngineWidgets',
        'PyQt6.QtMultimedia', 'PyQt6.QtNetwork', 'PyQt6.QtQml', 'PyQt6.QtQuick',
    ],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='static-translator',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon='static_translator/assets/icono.ico',
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='static-translator',
)
