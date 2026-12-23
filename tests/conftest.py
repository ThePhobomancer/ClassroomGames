import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def make_game(tmp_path):
    """Build a game folder from {"Questions/Pets": ["cat.png"], ...}."""
    from PIL import Image

    from gamemaker.library import GameFolder

    def build(content, name="Game", **settings):
        root = tmp_path / name
        root.mkdir(exist_ok=True)
        for folder, files in content.items():
            (root / folder).mkdir(parents=True, exist_ok=True)
            for f in files:
                if Path(f).suffix in (".mp3", ".mp4"):
                    (root / folder / f).write_bytes(b"x")
                    continue
                Image.new("RGB", (40, 30), "red").save(root / folder / f)
        game = GameFolder(root)
        for k, v in settings.items():
            setattr(game.settings, k, v)
        return game
    return build


@pytest.fixture(scope="session")
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])
