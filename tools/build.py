"""Make the double-click program for the system this runs on:  python tools/build.py

Needs:  pip install -r requirements.txt pyinstaller
"""
import sys
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parent.parent
SEPARATOR = ";" if sys.platform == "win32" else ":"
UNUSED = ["tkinter", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf", "PySide6.QtOpenGL",
          "PySide6.QtVirtualKeyboard", "PySide6.QtWebEngineCore", "PIL", "numpy"]

PyInstaller.__main__.run([
    str(ROOT / "run.py"), "--name", "ClassroomGameMaker", "--onefile", "--windowed", "--noconfirm", "--clean",
    "--add-data", f"{ROOT / 'samples'}{SEPARATOR}samples",
    "--hidden-import", "PySide6.QtSvg",
    "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build"), "--specpath", str(ROOT / "build"),
    *(arg for name in UNUSED for arg in ("--exclude-module", name)),
])
