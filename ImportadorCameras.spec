# -*- mode: python ; coding: utf-8 -*-
"""Build do executavel: pyinstaller ImportadorCameras.spec

Gera um unico arquivo ImportadorCameras.exe (sem console), com o icone da marca e
os assets embutidos (logo/icone em app/assets e a casca web em app/web, com as
fontes Inter dentro dela). A interface e pywebview (WebView2 do sistema), nao Qt:
o executavel nao embute PySide6.
"""

from pathlib import Path

ROOT = Path(SPECPATH)

# Modulos grandes que o app nao usa - cortam bastante o tamanho do .exe.
#
# CUIDADO: nao excluir da stdlib o que as dependencias usam. Exemplos que ja
# quebraram o .exe: "email" (requests/urllib3) e "xml" (openpyxl le xlsx, que e
# um zip de XMLs).
EXCLUDES = [
    "PySide6",
    "tkinter",
    "numpy",
    "scipy",
    "matplotlib",
    "pandas",
]

a = Analysis(
    ["run_app.py"],
    pathex=[str(ROOT)],
    binaries=[],
    # Assets embutidos: o codigo os procura via app/paths.py (app/web e a casca
    # servida pelo pywebview; app/assets guarda o .ico usado no build/instalador).
    datas=[
        (str(ROOT / "app" / "assets"), "app/assets"),
        (str(ROOT / "app" / "web"), "app/web"),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="ImportadorCameras",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # UPX desligado: compressao costuma disparar falso positivo de antivirus,
    # o que atrapalharia a distribuicao interna.
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "app" / "assets" / "app_icon.ico"),
    version=str(ROOT / "version_info.txt"),
)
