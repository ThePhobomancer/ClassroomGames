"""Folders inside folders, the folders the app makes, and questions in a fixed order."""

import pytest
from PySide6.QtCore import QFile
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox

from gamemaker.editor import EditorScreen, HomeScreen
from gamemaker.engine import Game
from gamemaker.library import BOXES, EFFECT_SOUNDS, ICONS, Library, open_game
from gamemaker.questions_file import parse, write
from gamemaker.sharing import open_shared, save_game
from gamemaker.textgame import TextGame, convert


@pytest.fixture
def game(make_game):
    def build(text, files):
        folder = make_game(files).path
        (folder / "questions.txt").write_text(text, encoding="utf-8")
        return open_game(folder)
    return build


def names(game):
    return [t.picture.path.name if t.picture.path else t.question for t in game.tiles]


# ------------------------------------------------------- folders inside folders
def test_question_files_in_folders(game):
    g = game("Question: What is this?\ntiger.png = tiger\npets/dog.png = dog\nfarm/dog.png = farm dog\nclip.mp4 = clip\n",
             {"images/animals/wild": ["tiger.png"], "images/questions/pets": ["dog.png"], "images/questions/farm": ["dog.png"],
              "videos/short": ["clip.mp4"], "sounds/recordings/animals/wild": ["tiger.mp3"],
              "sounds/recordings/pets": ["dog.mp3"], "sounds/recordings/other": ["clip.mp3"]})
    pictures = g.questions()[0].pictures
    assert [p.path.parent.name for p in pictures] == ["wild", "pets", "farm", "short"]
    assert [p.sound and f"{p.sound.parent.name}/{p.sound.name}" for p in pictures] == [
        "wild/tiger.mp3", "pets/dog.mp3", "pets/dog.mp3", "other/clip.mp3"]
    assert not g.problems() and not g.unused_recordings()


def test_same_name_in_two_folders_is_reported(game):
    files = {"images/a": ["dog.png"], "images/b": ["dog.png"]}
    g = game("Question: What?\ndog.png = dog\n", files)
    assert any("Line 2" in p and "a/dog.png" in p for p in g.problems())
    g = game("Question: What?\ndog.png = dog\n", files | {"images/questions": ["dog.png"]})
    assert not any("Line 2" in p for p in g.problems())


@pytest.mark.parametrize("new", [True, False])
def test_effects_icons_and_sounds_in_folders(make_game, tmp_path, new):
    images, sounds = ("images/", "sounds/effects") if new else ("", "Sound Effects")
    folder = make_game({f"{images}Rewards/gold": ["Star 3.png"], f"{images}Rewards": ["Star 3.png"],
                        f"{images}{'icons' if new else 'Question Icons'}/set": ["default.png", "A.png"],
                        f"{images}Mystery Boxes/set": ["1.png"], f"{sounds}/loud": ["correct.mp3"],
                        ("images/questions" if new else "Questions/What"): ["cat.png"]}).path
    if new:
        (folder / "questions.txt").write_text("Question: What\ncat.png = cat\n")
    g = open_game(folder)
    assert len(g.effects("reward")) == 2 and set(g.icons(ICONS)[0]) == {"default", "A"}
    assert set(g.icons(BOXES)[0]) == {"1"} and set(g.effect_sounds()[0]) == {"correct"}
    # each keeps its own options, also in a shared game
    g.settings.effects = {"reward/gold/Star 3.png": {"amount": 9}}
    g.save()
    save_game(g, tmp_path / "s.zip")
    library = Library(tmp_path / "home", tmp_path / "config.json")
    for one in (g, open_shared(library, tmp_path / "s.zip")):
        assert {e.path.parent.name.casefold(): e.amount for e in one.effects("reward")} == {"rewards": 3, "gold": 9}
    # a new default replaces the one in the other folder
    g.make_default_icon(ICONS, g.icons(ICONS)[0]["A"])
    assert list(g.icons(ICONS)[0]) == ["default"] and len(g.icons(ICONS)[1]) == 1


def test_convert_with_folders(make_game, tmp_path):
    old = make_game({"Questions/What": ["cat.png"], "Rewards/gold": ["Star.png"], "Question Icons/set": ["A.png"]})
    old.settings.effects = {"reward/gold/Star.png": {"amount": 7}}
    new = convert(old, tmp_path / "new")
    assert new.effects("reward")[0].amount == 7 and "A" in new.icons(ICONS)[0]


def test_use_pictures_in_the_game_folder(app, game, monkeypatch):
    g = game("", {"images/animals": ["cat.png", "dog.png"], "images/food": ["dog.png"], "images": ["cover.png"]})
    assert [(n, len(f)) for n, f in g.waiting_folders()] == [("images/animals", 2), ("images/food", 1)]
    editor = EditorScreen(g)
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a: (a[3][0], True))
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("What animal?", True))
    editor.use_waiting()
    assert [p.path.parent.name for p in g.questions()[0].pictures] == ["animals", "animals"]
    assert "animals/dog.png = dog" in g.text_file.read_text("utf-8-sig")
    assert not list(g.path.rglob("dog (2).png")) and len(g.waiting_folders()) == 1


# ------------------------------------------------------- the folders the app makes
def test_make_folders(tmp_path):
    g = TextGame.make(tmp_path / "New")
    note = g.path / "What goes where.txt"
    assert "images/questions" in note.read_text("utf-8-sig")
    (g.path / "images/rewards").rmdir()
    note.write_text("mine")
    g.make_folders()
    assert (g.path / "images/rewards").is_dir() and note.read_text() == "mine"
    assert g.folder(EFFECT_SOUNDS) and not g.questions()


def test_empty_folder_becomes_a_game(app, tmp_path, monkeypatch):
    empty = tmp_path / "Lesson 5"
    empty.mkdir()
    (empty / "plan.pdf").write_text("mine")
    home = HomeScreen(Library(tmp_path / "home", tmp_path / "config.json"))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: str(empty))
    answers = [QMessageBox.No, QMessageBox.Yes]
    monkeypatch.setattr(QMessageBox, "question", lambda *a: answers.pop(0))
    monkeypatch.setattr(QMessageBox, "information", lambda *a: None)
    opened = []
    home.edit.connect(opened.append)
    home.link()
    assert not opened and [p.name for p in empty.iterdir()] == ["plan.pdf"]
    home.link()
    assert isinstance(opened[0], TextGame) and (empty / "images/questions").is_dir() and (empty / "plan.pdf").exists()


# ------------------------------------------------------- a fixed order
ORDER = "# note\nQuestion: One\nz.png = z\na.png = a\n\nQuestion: Two\nAnswer: 2\n\nQuestion: Three\nm.png = m\n"
ORDER_FILES = {"images/questions": ["a.png", "m.png", "z.png"]}


def test_fixed_order(game):
    g = game(ORDER, ORDER_FILES)
    assert len({tuple(names(Game(g, seed=s))) for s in range(20)}) > 1
    g.settings.fixed_order = True
    for seed in range(5):
        assert names(Game(g, seed=seed)) == ["z.png", "a.png", "Two", "m.png"]
    g.settings.tiles = 2
    assert names(Game(g)) == ["z.png", "a.png"]
    g.settings.tiles, g.settings.scramble = 0, True
    played = Game(g, seed=3)
    assert [t.picture.answer for t in sorted(played.tiles, key=lambda t: t.label)] == ["z", "a", "2", "m"]


def test_fixed_order_in_jeopardy(game):
    g = game("".join(f"Category: C{c}\nQuestion: Q{c}\nPoints: 100\nz.png = first\na.png = second\n" for c in range(8)),
             ORDER_FILES)
    g.settings.board, g.settings.fixed_order = "jeopardy", True
    for seed in range(5):
        played = Game(g, seed=seed)
        assert played.categories == [f"C{c}" for c in range(6)]
        assert {t.picture.answer for t in played.tiles} == {"first"}


def test_moving(app, game):
    g = game(ORDER, ORDER_FILES)
    editor = EditorScreen(g)
    editor.list.setCurrentRow(0)
    assert not editor.up.isEnabled() and editor.down.isEnabled()
    editor.move_question(1)
    assert [q.text for q in editor.questions] == ["Two", "One", "Three"] and editor.list.currentRow() == 1
    assert g.text_file.read_text("utf-8-sig").startswith("# note\n\nQuestion: Two")
    editor.move_picture(editor.questions[1].pictures[0], 1)
    again = open_game(g.path).questions()
    assert [[p.answer for p in q.pictures] for q in again] == [["2"], ["a", "z"], ["m"]]


def test_moving_keeps_categories(game):
    g = game("Category: A\nQuestion: One\nAnswer: 1\nCategory:\nQuestion: Two\nAnswer: 2\nCategory: B\nQuestion: Three\n", {})
    g.move_question(g.questions()[2], -2)
    assert [(q.text, q.category) for q in open_game(g.path).questions()] == [("Three", "B"), ("One", "A"), ("Two", "")]


def test_category_after_a_question_without_pictures():
    text = "Category: A\nQuestion: One\nAnswer: 1\n\nQuestion: Two\n\nCategory: B\nQuestion: Three\nAnswer: 3\n"
    doc = parse(text)
    assert [b.category for b in doc.blocks] == ["A", "A", "B"] and write(doc) == text
    assert parse("Question: One\nCategory: A\nAnswer: 1\n").blocks[0].category == "A"


def test_remove_an_icon(app, game, monkeypatch):
    g = game("Question: x\n", {"images/icons": ["A.png"]})
    editor = EditorScreen(g)
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    monkeypatch.setattr(QFile, "moveToTrash", lambda f: __import__("os").remove(f) or True)
    editor._remove_file(g.icons(ICONS)[0]["A"])
    assert not g.icons(ICONS)[0]
