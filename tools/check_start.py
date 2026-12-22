"""Start a finished program, and check that its window opens:  python tools/check_start.py dist/ClassroomGameMaker.exe

Makes a picture of the screen, screen.png.  Needs Pillow; on Linux also xdotool, ImageMagick and a screen (xvfb-run).
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TITLE = "Classroom Game Maker"


def window_open() -> bool:
    if sys.platform == "win32":
        import ctypes
        return bool(ctypes.windll.user32.FindWindowW(None, TITLE))
    return subprocess.run(["xdotool", "search", "--onlyvisible", "--name", TITLE], capture_output=True).returncode == 0


def picture() -> None:
    if sys.platform == "win32":
        from PIL import ImageGrab
        ImageGrab.grab().save("screen.png")
    else:
        subprocess.run(["import", "-window", "root", "screen.png"], check=True)


def main() -> int:
    home = Path(tempfile.mkdtemp(prefix="gamemaker-check-"))
    program = subprocess.Popen([str(Path(sys.argv[1]).resolve())], env={**os.environ, "GAMEMAKER_HOME": str(home)})
    try:
        for second in range(90):
            if program.poll() is not None:
                print("The program stopped with code", program.returncode)
                return 1
            if window_open():
                break
            time.sleep(1)
        else:
            print("No window after 90 seconds")
            return 1
        time.sleep(5)
        picture()
        if program.poll() is not None or not window_open():
            print("The window did not stay open")
            return 1
        games = sorted(p.name for p in (home / "games").iterdir())
        print(f"The window opened after about {second} seconds, with these games: {', '.join(games)}")
        return 0 if len(games) == 3 else 1
    finally:
        if sys.platform == "win32":          # the program is two processes
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(program.pid)], capture_output=True)
        else:
            program.terminate()


if __name__ == "__main__":
    sys.exit(main())
