"""Make the double-click program, one file, for the system this runs on:  python tools/build.py

Needs:  pip install -r requirements.txt pyinstaller
A program made on Linux runs on that version and newer ones, so build it on an old one: see linux.Dockerfile.
"""
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parent.parent

PyInstaller.__main__.run([str(ROOT / "tools" / "program.spec"), "--noconfirm", "--clean",
                          "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build")])
