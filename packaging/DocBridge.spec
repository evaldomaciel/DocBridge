# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller, modo pasta (RNF05): DocBridge(.exe) + _internal/. Use scripts/build.py, que roda este arquivo,
confere o resultado com --diagnostico e gera o .zip/.tar.gz."""
import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent  # noqa: F821 - SPECPATH é definido pelo PyInstaller
SRC = ROOT / "src"
RESOURCES = SRC / "docbridge" / "resources"
VERSION = re.search(r'__version__ = "([^"]+)"', (SRC / "docbridge" / "__init__.py").read_text(encoding="utf-8")).group(1)

version_info = None
if sys.platform == "win32":
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo,
        StringFileInfo,
        StringStruct,
        StringTable,
        VarFileInfo,
        VarStruct,
        VSVersionInfo,
    )

    numbers = tuple(int(n) for n in (VERSION.split(".") + ["0", "0", "0"])[:4])
    version_info = VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            StringFileInfo(
                [
                    StringTable(
                        "041604B0",
                        [
                            StringStruct("ProductName", "DocBridge"),
                            StringStruct("FileDescription", "DocBridge - carga de documentos para o TOTVS Fluig"),
                            StringStruct("FileVersion", VERSION),
                            StringStruct("ProductVersion", VERSION),
                            StringStruct("OriginalFilename", "DocBridge.exe"),
                            StringStruct("LegalCopyright", "Licença MIT"),
                        ],
                    )
                ]
            ),
            VarFileInfo([VarStruct("Translation", [0x0416, 1200])]),
        ],
    )

a = Analysis(
    [str(SRC / "docbridge" / "app.py")],
    pathex=[str(SRC)],
    datas=[(str(RESOURCES), "docbridge/resources")],
    # o keyring escolhe o cofre por entry points em tempo de execução; garante que todos os backends vão juntos
    hiddenimports=collect_submodules("keyring.backends"),
    excludes=["tkinter", "pytest", "pytestqt", "responses"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="DocBridge",
    console=False,
    icon=str(RESOURCES / "docbridge.ico"),
    version=version_info,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="DocBridge", upx=False)
