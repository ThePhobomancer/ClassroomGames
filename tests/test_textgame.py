import os
from pathlib import Path

import pytest
from PySide6.QtCore import QFile
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QInputDialog, QMessageBox

from gamemaker.choices import Choice
from gamemaker.editor import EditorScreen
from gamemaker.engine import Game
from gamemaker.library import Library, open_game
from gamemaker.questions_file import parse, write
from gamemaker.sharing import open_shared, save_game
from gamemaker.textgame import FileChanged, TextGame
from tests.test_screens import beep, play, window    # noqa: F401

TEXT = """# my note
Question: What animal is this?
Sentence: It is ___.
tiger.png = a tiger
lion.png = a lion

Question: Where is the cat?
Picture: cat1.png
* in the box
- on the box
- under the box
"""


@pytest.fixture
def game(make_game):
    make_game({"images/questions": ["tiger.png", "lion.png", "cat1.png", "extra.png"],
               "images/rewards": ["Star 2.png"], "images/bad effects": ["Bomb 1.png"]})

    def build(text=TEXT, data=None):
        folder = make_game({}).path
        (folder / "questions.txt").write_bytes(data or text.encode())
        return open_game(folder)
    return build


def simple(q):
    return q.text, [(p.path.name, p.solution, [("*" if c.right else "") + c.text for c in p.choices]) for p in q.pictures]


def lines(text):
    return parse(text).problems


# ---------------------------------------------------------------- the file

def test_both_styles(game):
    g = game()
    assert isinstance(g, TextGame) and [simple(q) for q in g.questions()] == [
        ("What animal is this?", [("tiger.png", "a tiger", []), ("lion.png", "a lion", [])]),
        ("Where is the cat?", [("cat1.png", "in the box", ["*in the box", "on the box", "under the box"])])]
    assert g.questions()[0].sentence == "It is ___."
    assert g.problems() == ["Not used in questions.txt yet: extra.png"]


@pytest.mark.parametrize("text", [
    TEXT,
    "Question: a\nUse: no\nSound: q.mp3\nChoices: other answers\nx.png = 1 + 1 = 2\nSound: x y.mp3\nPicture: y.png\nz.png =\n",
    "Category: Pets\nQuestion: a\nPoints: 200\nx.png = x\nPoints: 400\ny.png = y\n\nQuestion: b\nz.png = z\n\n"
    "Category:\nQuestion: c\nz.png = z\n",
    "Question: a\nAnswer: a dog\n* a dog\n- a cat\nPicture: x.png\nPicture: -y.png = y\n",
])
def test_writing_keeps_everything(text):
    doc = parse(text)
    assert not doc.problems
    once = write(doc)
    assert write(parse(once)) == once
    for line in filter(None, text.splitlines()):
        assert line in once.splitlines() + ["Points: 0"], line


def test_points_and_categories():
    doc = parse("Category: Pets\nQuestion: a\nPoints: $200\nx.png\ny.png\nPoints: 400\nz.png\n"
                "Question: b\nPicture: x.png\nPoints: 600\n* yes\n- no\nCategory: Food\nQuestion: c\nx.png\n")
    assert [(b.text, b.category, [i.points for i in b.items]) for b in doc.blocks] == [
        ("a", "Pets", [200, 200, 400]), ("b", "Pets", [600]), ("c", "Food", [0])]
    assert not doc.problems


def test_easy_going_reading(game):
    text = "질문： 이것은 무엇입니까?\n“TIGER.PNG” = 호랑이\nlion = 사자\nquestion : b\n  picture:cat1.png=x\n•one\n– two\n*three"
    for data in (text.encode("utf-8-sig"), text.encode("utf-16"), text.replace("“", "").replace("”", "")
                 .replace("•", "-").replace("–", "-").encode("cp949")):
        g = game(data=data)
        assert [simple(q)[1] for q in g.questions()] == [
            [("tiger.png", "호랑이", []), ("lion.png", "사자", [])], [("cat1.png", "three", ["one", "two", "*three"])]]


def test_choices_for_all_pictures(game):
    g = game("Question: What is it?\n- a lion\n- a tiger\n- a cow\ntiger.png = a tiger\nlion.png = lion\n")
    assert [simple(q)[1] for q in g.questions()] == [[("tiger.png", "a tiger", ["a lion", "*a tiger", "a cow"]),
                                                     ("lion.png", "a lion", ["*a lion", "a tiger", "a cow"])]]
    g.edit_choices(g.questions()[0].pictures[0], [Choice("yes", True), Choice("no")])
    assert [p.solution for p in g.questions()[0].pictures] == ["yes", "a lion"] and not lines(g.text_file.read_text("utf-8-sig"))


def test_mistakes_have_a_line_number(game):
    text = "tiger.png = x\nQuestin: b\nQuestion: a\nSentense: It is ___.\ntigr.png = a tiger\nlion.png = a lion\n" \
           "hello there\nPoints: many\nQuestion: b\ncat1.png\n* one\nQuestion:\n"
    problems = lines(text)
    assert [p.split(":")[0] for p in problems] == [f"Line {n}" for n in (1, 2, 4, 7, 8, 12, 10)]
    assert "“Sentence:”" in problems[2]
    g = game(text)
    assert [p.solution for p in g.questions()[0].pictures] == ["a lion"]          # the rest still works
    assert "Did you mean “tiger.png”?" in "\n".join(game("Question: a\ntigr.png = a tiger").problems())
    g = game(text)
    g.edit_question(g.questions()[0], "sentence", "It is ___.")
    after = g.text_file.read_text("utf-8-sig").splitlines()
    assert {"tiger.png = x", "Questin: b", "Sentense: It is ___.", "tigr.png = a tiger", "hello there",
            "Points: many", "* one"} <= set(after)
    assert g.document().problems and g.document().problems == lines("\n".join(after))


# ------------------------------------------------------------- the game

def test_jeopardy_columns(game):
    g = game("Category: Pets\nQuestion: What is it?\nPoints: 200\ntiger.png = a tiger\nQuestion: Is it big?\nPoints: 400\n"
             "lion.png = yes\nCategory: Cats\nQuestion: Where?\nPoints: 200\ncat1.png = here\n")
    g.settings.board = "jeopardy"
    for seed in range(5):
        one = Game(g, seed)
        assert one.categories == ["Pets", "Cats"]
        assert sorted((t.column, t.value, t.question) for t in one.tiles) == [
            (0, 200, "What is it?"), (0, 400, "Is it big?"), (1, 200, "Where?")]
    again = Game(g, saved=one.state())
    assert [t.question for t in again.tiles] == [t.question for t in one.tiles]


def test_same_picture_twice(game):
    g = game("Question: a\ntiger.png = one\ntiger.png = two\nQuestion: a\ntiger.png = three\n")
    assert len({p.key for q in g.questions() for p in q.pictures}) == 3
    one = Game(g, 1)
    assert [t.picture.answer for t in Game(g, saved=one.state()).tiles] == [t.picture.answer for t in one.tiles]


def test_recordings_and_videos(game):
    g = game("Question: a\nSound: hello.wav\ntiger.png = x\nlion.png = y\nSound: roar\nclip.mp4 = z\n")
    (g.path / "sounds/recordings").mkdir(parents=True)
    (g.path / "videos").mkdir()
    (g.path / "videos/clip.mp4").write_bytes(b"x")
    for name in ("hello", "tiger", "roar", "Star 2"):
        beep(g.path / f"sounds/recordings/{name}.wav")
    q = g.questions()[0]
    assert q.sound.name == "hello.wav" and [p.sound and p.sound.name for p in q.pictures] == ["tiger.wav", "roar.wav", None]
    assert g.effect_recording(g.effects("reward")[0].path).name == "Star 2.wav"


def test_play_on_the_screen(window, game):    # noqa: F811
    s = play(window, game(), winner_screen=False)
    assert isinstance(s.folder, TextGame) and len(s.game.tiles) == 3
    s._open(next(t for t in s.game.tiles if t.picture.path.name == "cat1.png"))
    assert len(s.choices) == 3 and s.question_label.text() == "Where is the cat?"


# ------------------------------------------------------------ changes

def test_new_game_starts_with_an_example(tmp_path):
    g = Library(tmp_path / "games", tmp_path / "c.json").create("New")
    assert g.path.joinpath("questions.txt").exists() and not g.questions() and g.problems() == [
        "Add at least one question with a picture or video before playing."]
    first = g.text_file.read_bytes()
    assert first.startswith(b"\xef\xbb\xbf# ") and b"\r\n" in first
    g.new_question("One?")
    assert g.new_question("Two?") == 1
    g.forget_question(g.questions()[0])
    text = g.text_file.read_text("utf-8-sig")
    assert text.startswith("# The questions") and [q.text for q in open_game(g.path).questions()] == ["Two?"]


def test_adding_files(game, make_game):
    g = game("Question: a\n")
    source = make_game({"Pets": ["tiger.png", "IMG_1234.png"], "Pets/200": ["a cow.png"]}, "Other").path / "Pets"
    beep(source / "tiger.wav")
    beep(source / "question.wav")
    (source / "tiger.txt").write_text("*a tiger\na dog")
    assert g.import_question(source) == 1
    q = g.questions()[1]
    assert [(p.path.name, p.answer, p.points) for p in q.pictures] == [
        ("IMG_1234.png", "", 0), ("tiger (2).png", "tiger", 0), ("a cow.png", "a cow", 200)]
    assert q.pictures[1].solution == "a tiger" and q.pictures[1].sound and q.sound
    extra = g.path / "images/questions/extra.png"
    assert g.add_pictures(g.questions()[0], [extra, g.path / "game.json"], 400) == 1       # not copied again
    assert g.questions()[0].pictures[0].path == extra and not g.problems()[0].startswith("Some")


def test_changes_in_another_program_are_kept(game):
    g = game()
    picture = g.questions()[0].pictures[0]
    g.edit_answer(picture, "the  tiger")
    g.edit_answer(picture, "one tiger")                      # still the same picture
    text = g.text_file.read_text("utf-8-sig").replace("a lion", "a big lion")
    g.text_file.write_text(text)
    with pytest.raises(FileChanged):
        g.edit_answer(picture, "x")
    assert g.text_file.read_text() == text
    assert [p.answer for p in g.questions()[0].pictures] == ["one tiger", "a big lion"]


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="root can read everything")
def test_a_file_that_cannot_be_read_is_not_replaced(game):
    g = game()
    g.text_file.chmod(0)
    with pytest.raises(OSError):
        open_game(g.path).new_question("x")


def test_recording_from_the_editor(game, tmp_path):
    g = game()
    beep(tmp_path / "a.wav")
    q = g.questions()[0]
    g.record(q, None, tmp_path / "a.wav")
    g.record(q, q.pictures[0], tmp_path / "a.wav")
    q = g.questions()[0]
    assert q.sound.name == "What animal is this.wav" and q.pictures[0].sound.name == "tiger.wav"
    g.record(q, None, tmp_path / "a.wav")                    # replaces the first one
    assert len(list((g.path / "sounds/recordings").iterdir())) == 2
    q.sound.unlink()
    g.forget_recording(q.sound)
    assert g.questions()[0].sound is None and "Sound: What" not in g.text_file.read_text("utf-8-sig")


def test_editor(app, game, tmp_path, monkeypatch):
    g = game(TEXT + "\nQuestion: Again\ntiger.png = the same tiger\n")
    beep(tmp_path / "Lion.wav")
    trash, asked = [], []
    monkeypatch.setattr(QMessageBox, "question", lambda *a: asked.append(a[2]) or QMessageBox.Yes)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: asked.append(a[2]))
    monkeypatch.setattr(QFile, "moveToTrash", lambda f: trash.append(Path(f).name) or Path(f).unlink() or True)
    editor = EditorScreen(g)
    editor._copy_question(editor.questions[0], [tmp_path / "Lion.wav"])
    assert editor.questions[0].pictures[1].sound.name == "lion.wav"
    editor._remove_picture(editor.questions[0].pictures[0])                  # another question has it too
    assert not trash and [p.answer for p in editor.questions[0].pictures] == ["a lion"]
    editor._remove_picture(editor.questions[0].pictures[0])
    assert trash == ["lion.png", "lion.wav"]
    editor.question_edit.setText("What is it now?")
    editor._question_changed()
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("A new one", True))
    editor.new_question()
    assert editor._current().text == "A new one"
    image = QImage(9, 9, QImage.Format_RGB32)
    image.fill(QColor("red"))
    g.paste_picture(editor._current(), 0, "yes: a cat?", lambda path: image.save(str(path)))
    editor.refresh()
    assert [p.answer for p in editor._current().pictures] == ["yes: a cat?"]
    editor._set("board", "jeopardy")
    assert not editor.category_row.isHidden()
    editor.category_edit.setText("Pets")
    editor._category_changed()
    editor._points_changed(editor._current(), editor._current().pictures[0], 400)
    g.text_file.write_text(g.text_file.read_text("utf-8-sig").replace("Pets", "Animals"))
    editor.sentence_edit.setText("x")
    editor._sentence_changed()
    assert "another program" in asked[-1]
    editor.refresh()
    q = open_game(g.path).questions()[-1]
    assert (q.text, q.category, q.sentence, q.pictures[0].points) == ("A new one", "Animals", "", 400)
    editor.list.setCurrentRow(2)
    editor.remove_question()
    assert [q.text for q in editor.questions] == ["What is it now?", "Where is the cat?", "A new one"]
    assert trash[-1] == "tiger.png"


# ------------------------------------------------------- older games

def old_game(make_game):
    g = make_game({"Questions/What is it": ["a tiger.png", "IMG_1234.png", "clip.png"], "Questions/Pets/200": ["cat.png"],
                   "Questions/Pets/400": ["cat.png"], "Rewards": ["Star 2.png", "Same.png"], "Bad Effects": ["Same.png"],
                   "questionicon": ["default.png", "A.png"], "mysterybox": ["1.png"]})
    d = g.path / "Questions/What is it"
    (d / "clip.png").rename(d / "clip.mp4")
    (d / "a tiger.txt").write_text("*a tiger\na dog")
    for file in ("a tiger.wav", "question.wav", "../../Rewards/Same.wav", "../../Bad Effects/Same.wav"):
        beep(d / file)
    (g.path / "Sound Effects").mkdir()
    beep(g.path / "Sound Effects/win.wav")
    (g.path / "Rewards/Star 2.png").rename(g.path / "background.png")
    g.settings.questions = {"What is it": {"text": "What is it?", "sentence": "It is ___.", "choices": True},
                            "Pets": {"use": False}}
    g.settings.answers = {"What is it/IMG_1234.png": "a photo"}
    g.settings.effects = {"reward/Same.png": {"amount": 7}}
    g.settings.theme = "Purple night"
    g.save()
    return open_game(g.path)


def described(g):
    return ([(q.text, q.sentence, q.use, bool(q.sound), q.make_choices,
              sorted((p.answer, p.solution, p.points, bool(p.sound), len(p.choices)) for p in q.pictures))
             for q in g.questions()],
            [[(e.title, e.amount, e.action, bool(g.effect_recording(e.path))) for e in g.effects(k)]
             for k in ("reward", "special", "bad")],
            sorted(g.icons()[0]), sorted(g.icons("mysterybox")[0]), sorted(g.effect_sounds()[0]),
            bool(g.extra_image("background")), g.settings.theme)


def test_convert(make_game, tmp_path):
    old = old_game(make_game)
    before = {p: p.read_bytes() for p in old.path.rglob("*") if p.is_file()}
    library = Library(tmp_path / "games", tmp_path / "c.json")
    new = library.convert(old)
    assert not isinstance(old, TextGame) and isinstance(new, TextGame) and new.name == "Game (new)"
    assert described(new) == described(old) and not new.problems()
    assert before == {p: p.read_bytes() for p in old.path.rglob("*") if p.is_file()}
    assert (new.path / "videos/clip.mp4").exists()
    assert [p.name for p in library.root.iterdir()] == ["Game (new)"]

    save_game(new, tmp_path / "shared.zip")
    shared = open_shared(library, tmp_path / "shared.zip")
    assert isinstance(shared, TextGame) and described(shared) == described(new) and not shared.problems()


def test_shared_names_that_windows_does_not_accept(tmp_path):
    import zipfile
    with zipfile.ZipFile(tmp_path / "x.zip", "w") as z:
        z.writestr("My game/questions.txt", "Question: a\nis it?.png = yes\nSound: what?.wav\n")
        z.writestr("My game/images/questions/is it?.png", b"1")
        z.writestr("My game/images/rewards/Star?.png", b"1")
        z.writestr("My game/sounds/recordings/what?.wav", b"1")
        z.writestr("My game/private.txt", b"1")
        z.writestr("My game/game.json", '{"effects": {"reward/Star?.png": {"amount": 9}}}')
    g = open_shared(Library(tmp_path / "games", tmp_path / "c.json"), tmp_path / "x.zip")
    picture = g.questions()[0].pictures[0]
    assert (picture.path.name, picture.answer, picture.sound.name) == ("is it.png", "yes", "what.wav")
    assert g.effects("reward")[0].amount == 9 and not (g.path / "private.txt").exists() and not g.problems()
