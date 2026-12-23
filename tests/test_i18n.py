import ast
import re
import string
from pathlib import Path

import pytest

from gamemaker import i18n, library
from gamemaker.engine import describe
from gamemaker.flashcards import CARD_STYLES, PAPERS
from gamemaker.korean import KOREAN_TEXTS
from gamemaker.library import Library
from gamemaker.library_dialog import WHERE
from gamemaker.widgets import THEMES

SOURCE = Path(i18n.__file__).parent


def fields(text):
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


@pytest.fixture
def korean():
    i18n.set_language("ko")
    yield
    i18n.set_language("en")


def test_every_text_has_a_translation():
    """Also catches a text that was changed in the code and not in korean.py."""
    used = set()
    for file in SOURCE.glob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr":
                given = {k.arg for k in node.keywords}
                for part in ast.walk(node.args[0]):
                    if isinstance(part, ast.Constant) and isinstance(part.value, str):
                        if part.value in KOREAN_TEXTS:
                            used.add(part.value)
                            assert fields(part.value) == given or not given, part.value
                        else:
                            assert not re.search("[A-Za-z]{2}", part.value) or part.value == "default", part.value
    labels = {*library.BOARDS.values(), *library.SPECIAL_ACTIONS.values(), *library.BAD_ACTIONS.values(), *library.SOUND_EVENTS.values(), *WHERE.values(),
              *THEMES, *CARD_STYLES.values(), *PAPERS, *library.KIND_FOLDER.values()} - {"A4"}
    assert labels <= set(KOREAN_TEXTS)


def test_translations_keep_the_values():
    for english, korean in KOREAN_TEXTS.items():
        assert fields(english) == fields(korean), english
        assert re.search("[가-힣]|^[^A-Za-z]*$", re.sub(r"\{.*?\}", "", korean)), english


def test_effects_in_korean(korean):
    assert describe("steal", 3) == "다른 팀의 3점 뺏기!"
    for action in (*library.SPECIAL_ACTIONS, *library.BAD_ACTIONS, "gain"):
        if action != "auto":
            assert not re.search("[A-Za-z]", describe(action, 0) + describe(action, 1))


def test_folders_and_options_are_the_same_in_every_language(korean, tmp_path):
    lib = Library(tmp_path / "games", tmp_path / "config.json")
    lib.language = "ko"
    game = lib.create("동물")
    assert (game.path / "images/rewards").is_dir() and game.settings.theme == "Sky"
    assert Library(tmp_path / "games", tmp_path / "config.json").language == "en"      # not saved yet
    lib.save()
    assert Library(tmp_path / "games", tmp_path / "config.json").language == "ko"


def test_team_names(korean):
    assert [i18n.team_name(n, 2) for n in ("", "Team 2", "Team 3", "Tigers")] == ["2팀", "2팀", "Team 3", "Tigers"]
    i18n.set_language("en")
    assert i18n.team_name("2팀", 2) == "Team 2"
