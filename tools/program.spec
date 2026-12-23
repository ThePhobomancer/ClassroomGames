# Used by build.py.
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
UNUSED = ["tkinter", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf", "PySide6.QtOpenGL",
          "PySide6.QtVirtualKeyboard", "PySide6.QtWebEngineCore", "PIL", "numpy"]
# Every Linux desktop has these, and its graphics drivers need its own version of them.
FROM_THE_SYSTEM = ("libstdc++.so", "libgcc_s.so", "libgbm.so", "libX11.so", "libX11-xcb.so", "libasound.so",
                   "libfontconfig.so", "libfreetype.so", "libexpat.so", "libz.so")

a = Analysis([str(ROOT / "run.py")], hiddenimports=["PySide6.QtSvg"], excludes=UNUSED,
             datas=[(str(ROOT / "samples"), "samples"), (str(ROOT / "gamemaker" / "fonts"), "gamemaker/fonts"),
                    (str(ROOT / "gamemaker" / "emojis"), "gamemaker/emojis"),
                    (str(ROOT / "THIRD_PARTY.md"), "."), (str(ROOT / "LICENSE"), ".")])
binaries = [b for b in a.binaries if not (sys.platform == "linux" and Path(b[0]).name.startswith(FROM_THE_SYSTEM))]
EXE(PYZ(a.pure), a.scripts, binaries, a.datas, console=False,
    name="ClassroomGameMaker" + ("-Linux" if sys.platform == "linux" else ""))
