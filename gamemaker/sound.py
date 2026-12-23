"""Small sound effects, made by the app itself and played without extra packages."""

from __future__ import annotations

import array
import math
import random
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

RATE = 22050
# name -> list of (start seconds, length, start Hz, end Hz)
_TUNES = {
    "reward": [(0, .12, 523, 523), (.1, .12, 659, 659), (.2, .12, 784, 784), (.3, .4, 1047, 1047)],
    "special": [(i * .07, .16, f, f) for i, f in enumerate((440, 554, 659, 880, 1109, 1319))],
    "bad": [(0, .3, 330, 294), (.28, .3, 277, 247), (.56, .6, 220, 110)],
    "open": [(0, .09, 440, 660)],
    "tick": [(0, .04, 1000, 1000)],
    "time": [(0, .22, 494, 494), (.25, .22, 494, 494), (.5, .5, 392, 392)],
    "win": [(0, .15, 523, 523), (.15, .15, 523, 523), (.3, .15, 523, 523), (.45, .3, 698, 698),
            (.75, .7, 1047, 1047), (.75, .7, 784, 784)],
}


def _render(name: str, target: Path) -> None:
    notes = _TUNES[name]
    data = [0.0] * int(RATE * (max(s + d for s, d, _, _ in notes) + .05))
    noise = random.Random(1)
    for start, length, f0, f1 in notes:
        phase, count = 0.0, int(RATE * length)
        for i in range(count):
            t = i / count
            phase += 2 * math.pi * (f0 + (f1 - f0) * t) / RATE
            value = math.sin(phase) + .3 * math.sin(2 * phase)
            if name == "bad":
                value += .25 * noise.uniform(-1, 1)
            data[int(start * RATE) + i] += value * min(1, i / 100) * (1 - t) ** 1.5
    peak = max(map(abs, data)) or 1
    samples = array.array("h", (int(v / peak * 14000) for v in data))
    if sys.byteorder == "big":
        samples.byteswap()
    with wave.open(str(target), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(samples.tobytes())


class Sounds:
    def __init__(self):
        self.enabled = True
        self._dir = Path(tempfile.mkdtemp(prefix="gamemaker-"))
        self._player = None if sys.platform == "win32" else next(
            (p for p in ("pw-play", "paplay", "aplay", "afplay") if shutil.which(p)), None)
        self._running: subprocess.Popen | None = None

    def play(self, name: str, always: bool = False) -> None:
        """A game must never stop because of a sound, so failures are silent."""
        if not (self.enabled or always):
            return
        try:
            file = self._dir / f"{name}.wav"
            if not file.exists():
                _render(name, file)
            if sys.platform == "win32":
                import winsound
                winsound.PlaySound(str(file), winsound.SND_FILENAME | winsound.SND_ASYNC)
            elif self._player:
                if self._running and self._running.poll() is None:
                    self._running.terminate()
                self._running = subprocess.Popen([self._player, str(file)], stdin=subprocess.DEVNULL,
                                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, RuntimeError):
            pass

    def close(self) -> None:
        if sys.platform == "win32":
            import winsound
            winsound.PlaySound(None, 0)
        shutil.rmtree(self._dir, ignore_errors=True)
