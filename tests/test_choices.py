"""Multiple choice questions from text files."""
import random
import zipfile
from pathlib import Path

import pytest
from PySide6.QtCore import QFile
from PySide6.QtWidgets import QMessageBox

from gamemaker.choice_dialog import ChoiceDialog
from gamemaker.choices import Choice, parse_choices, pick_choices, read_choices, write_choices
from gamemaker.library import GameFolder, Library
from gamemaker.sharing import open_shared, save_game
from tests.test_screens import play, window  # noqa: F401  (window is a fixture)

Q = "Questions/What is it"
TEXT = "a lion\n*a tiger\na zebra\n"


@pytest.fixture
def game(make_game):
    g = make_game({Q: ["a tiger.png", "a cat.png"]})
    (g.path / Q / "a tiger.txt").write_text(TEXT)
    return g


def simple(choices):
    return [("*" if c.right else "") + c.text for c in choices]


@pytest.mark.parametrize("text, answer, expected", [
    (TEXT, "", ["a lion", "*a tiger", "a zebra"]),
    ("\r\n  * tiger \r\n\r\nlion\r\n", "", ["*tiger", "lion"]),
    ("lion\ntiger", "a tiger", ["lion", "*tiger"]),                 # no star: the answer of the picture
    ("lion\nTiger.\na tiger", "a tiger", ["lion", "Tiger.", "*a tiger"]),
    ("lion\nbear", "tiger", ["lion", "bear"]),
    ("A. lion\n*B. tiger\nC) bear", "", ["lion", "*tiger", "bear"]),
    ("1. lion\n2. tiger", "tiger", ["lion", "*tiger"]),
    ("3. March\n*4. May", "", ["3. March", "*4. May"]),
    ("*3\n4\n5", "", ["*3", "4", "5"]),
    ("cat\n*cat\ndog", "", ["*cat", "dog"]),
    ("*tiger", "", []), ("", "tiger", []), ("*\n \n**", "", []),
])
def test_text(text, answer, expected):
    assert simple(parse_choices(text, answer)) == expected


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp949"])
def test_encodings_of_notepad(tmp_path, encoding):
    file = tmp_path / "x.txt"
    file.write_bytes("사자\r\n*호랑이\r\n".encode(encoding))
    assert simple(read_choices(file)) == ["사자", "*호랑이"]
    file.write_bytes("café\n*thé".encode("cp1252"))
    assert simple(read_choices(file)) == ["café", "*thé"]


def test_write_and_read(tmp_path):
    choices = [Choice("사자"), Choice("a tiger", True)]
    write_choices(tmp_path / "x.txt", choices)
    assert read_choices(tmp_path / "x.txt") == choices


def test_the_right_one_is_always_shown():
    many = [Choice(str(i), i == 9) for i in range(10)]
    orders = {tuple(simple(pick_choices(many, random.Random(i)))) for i in range(20)}
    assert all(len(o) == 6 and "*9" in o for o in orders) and len(orders) > 10


def test_question(window, game):    # noqa: F811
    s = play(window, game)
    tiger = next(t for t in s.game.tiles if t.picture.path.stem == "a tiger")
    s._open(tiger)
    assert sorted(b.text() for b in s.choices) == ["a lion", "a tiger", "a zebra"] and s.choice_panel.isVisible()
    assert not s.answer_label.isVisible() and s.hint_button.isVisible()
    s._hint()
    assert [b.state for b in s.choices if b.state] == ["out"] and not s.hint_button.isEnabled()
    next(b for b in s.choices if not b.right and not b.state).click()
    assert sorted(b.state for b in s.choices) == ["", "out", "wrong"]
    s._reveal()
    assert [b.text() for b in s.choices if b.state == "right"] == ["a tiger"]
    s._correct()
    s._next_turn()
    s._open(next(t for t in s.game.tiles if not t.used))        # a picture without a text file
    assert not s.choices and not s.choice_panel.isVisible() and s.answer_label.isVisible()


def test_click_on_the_right_choice_with_a_sentence(window, game):    # noqa: F811
    s = play(window, game, questions={"What is it": {"sentence": "It is ___."}})
    s._open(next(t for t in s.game.tiles if t.picture.choices))
    assert s.answer_label.isVisible() and s.answer_label.text() == "It is _____."
    next(b for b in s.choices if b.right).click()
    assert s.answer_label.text() == "It is a tiger." and s.pages.currentWidget() is s.question_page


def test_switched_off(window, game):    # noqa: F811
    s = play(window, game, choices=False)
    s._open(next(t for t in s.game.tiles if t.picture.choices))
    assert not s.choices and s.answer_label.isVisible()


def test_problem_is_shown(game):
    assert not game.problems()
    (game.path / Q / "a cat.txt").write_text("lion\nbear")
    assert "a cat.txt" in game.problems()[0]


def test_the_text_file_stays_with_its_picture(game, tmp_path):
    question = game.questions()[0]
    picture = next(p for p in question.pictures if p.choices)
    game.set_points(question, picture, 200)
    assert (game.path / Q / "200/a tiger.txt").exists() and not (game.path / Q / "a tiger.txt").exists()
    other = Library(tmp_path / "games", tmp_path / "config.json").create("Other", "jeopardy")
    folder = other.import_question_folder(game.path / Q)
    assert (folder / "200/a tiger.txt").read_text() == TEXT


def test_shared_without_other_text_files(game, tmp_path):
    (game.path / Q / "names of my students.txt").write_text("secret")
    (game.path / "a tiger.txt").write_text("secret")
    save_game(game, tmp_path / "x.zip")
    names = zipfile.ZipFile(tmp_path / "x.zip").namelist()
    assert [n for n in names if n.endswith(".txt")] == [f"Game/{Q}/a tiger.txt"]
    with zipfile.ZipFile(tmp_path / "x.zip", "a") as z:
        z.writestr("Game/readme.txt", "x")
    opened = open_shared(Library(tmp_path / "games", tmp_path / "config.json"), tmp_path / "x.zip")
    assert [p.name for p in opened.path.rglob("*.txt")] == ["a tiger.txt"]
    assert any(p.choices for p in opened.questions()[0].pictures)


def test_dialog(app, game):
    pictures = {p.path.stem: p for p in game.questions()[0].pictures}
    d = ChoiceDialog(pictures["a cat"])
    assert d.rows[0][1].text() == "a cat" and d.rows[0][0].isChecked() and len(d.rows) == 4
    d._save()
    assert d.result() and d.choices == []             # nothing was typed
    d = ChoiceDialog(pictures["a cat"])
    d.rows[1][1].setText(" * a dog ")
    d.rows[0][0].setChecked(False)
    d._save()
    assert not d.result() and not d.problem.isHidden()
    d.rows[0][0].setChecked(True)
    d._save()
    assert d.result() and simple(d.choices) == ["*a cat", "a dog"]
    assert simple(ChoiceDialog(pictures["a tiger"]).choices) == ["a lion", "*a tiger", "a zebra"]


def test_editor(app, game, monkeypatch, tmp_path):
    from gamemaker.editor import EditorScreen
    editor = EditorScreen(game)
    pictures = {p.path.stem: p for p in editor.questions[0].pictures}

    def type_choices(dialog):
        dialog.choices = [Choice("a cat", True), Choice("a dog")]
        return True
    monkeypatch.setattr(ChoiceDialog, "exec", type_choices)
    editor._edit_choices(pictures["a cat"])
    assert simple(read_choices(game.path / Q / "a cat.txt")) == ["*a cat", "a dog"]
    dropped = tmp_path / "A CAT.txt"
    dropped.write_text("*a cat\na cow")
    editor._copy_question(editor.questions[0], [dropped])
    assert simple(read_choices(game.path / Q / "a cat.txt")) == ["*a cat", "a cow"]
    trash = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    monkeypatch.setattr(QFile, "moveToTrash", lambda f: trash.append(Path(f).name) or True)
    (game.path / Q / "a tiger.png").rename(tmp_path / "gone.png")
    editor._remove_picture(game.path / Q / "a tiger.png")
    assert trash == ["a tiger.png", "a tiger.txt"]


def test_final_round_and_review(window, make_game):    # noqa: F811
    quiz = {f"Questions/C{i}/{v}": ["x.png", "IMG_1234.png"] for i in range(2) for v in (200, 400)}
    g = make_game(quiz)
    for p in g.path.rglob("*.png"):
        p.with_suffix(".txt").write_text("*yes\nno")
    s = play(window, GameFolder(g.path), board="jeopardy", teams=["A", "B"])
    s._open(s.game.tiles[0])
    s._wrong()
    s._wrong()
    assert [b.text() for b in s.choices if b.state == "right"] == ["yes"]
    s._next_turn()
    s._finish()
    s._final_question()
    assert len(s.choices) == 2 and s.judge_button.isVisible()
    s._show_judge()
    s._end_final()
    s._show_review(0)
    s._reveal_review()
    assert s.review_answer.text() == "yes"
