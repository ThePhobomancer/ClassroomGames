"""Click through the real screens, without showing them."""
import wave

import pytest
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from gamemaker.app import MainWindow
from gamemaker.editor import ClassListDialog
from gamemaker.library import GameFolder, Library
from gamemaker.widgets import TileButton


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path):
    w = MainWindow(Library(tmp_path / "games", tmp_path / "config.json"))
    w.sounds.enabled = False
    w.show()
    yield w
    w.close()


def beep(path):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\0\0" * 800)


def play(window, folder, **settings):
    for k, v in ({"sound": False} | settings).items():
        setattr(folder.settings, k, v)
    folder.save()
    window.play(folder)
    screen = window.stack.currentWidget()
    screen.start()
    return screen


PETS = {"Questions/What is it": ["a tiger.png"], "Rewards": ["Star 2.png"], "Bad Effects": ["Bomb 1.png"],
        "Special Effects": ["Swap.png"]}
QUIZ = {f"Questions/C{i}/{v}": ["x.png", "y.png"] for i in range(2) for v in (200, 400)}


def test_question_with_sentence_hint_and_recordings(window, make_game):
    g = make_game(PETS)
    beep(g.path / "Questions/What is it/question.wav")
    beep(g.path / "Questions/What is it/a tiger.wav")
    s = play(window, g, questions={"What is it": {"sentence": "It is ___."}})
    s._open(s.game.tiles[0])
    text = lambda: s.answer_label.text().replace("\u00a0", " ")
    assert text() == "It is _____." and s.question_sound.isVisible() and s.answer_sound.isVisible()
    assert s.recording._player.source().fileName() == "question.wav"
    s._hint()
    assert text() == "It is a   t _ _ _ _."
    for _ in range(9):
        s._hint()
    assert text() == "It is a   t i g e _." and not s.hint_button.isEnabled()
    s._reveal()
    assert text() == "It is a tiger." and s.recording._player.source().fileName() == "a tiger.wav"


def test_everything_switched_off(window, make_game):
    s = play(window, make_game(PETS), hints=False, sentences=False, mystery=False, final_round=False,
             questions={"What is it": {"sentence": "It is ___."}})
    s._open(s.game.tiles[0])
    assert s.answer_label.text() == "" and not s.hint_button.isVisible() and not s.question_sound.isVisible()
    s._correct()
    assert s.outcome.done and not s.boxes.isVisible()


def test_mystery_boxes(window, make_game):
    s = play(window, make_game(PETS))
    s._open(s.game.tiles[0])
    s._correct()
    boxes = [b for b in s.boxes.findChildren(TileButton) if b.isVisible()]
    assert len(boxes) == 3 and s.boxes.isVisible()
    boxes[1].click()
    assert s.outcome.effect == s.game.boxes[1] or s.game.boxes[1].action == "auto"
    s._next_turn()
    assert s.pages.currentWidget() is s.final_page


@pytest.mark.parametrize("marks", [True, False])
def test_pictures_on_mystery_boxes(window, make_game, marks):
    s = play(window, make_game(PETS | {"mysterybox": ["default.png", "2.png"]}), box_labels=marks)
    s._open(s.game.tiles[0])
    s._correct()
    boxes = [b for b in s.boxes.findChildren(TileButton) if b.isVisible()]
    assert [b.image.isNull() for b in boxes] == [False] * 3 and {b.show_label for b in boxes} == {marks}
    boxes[2].click()
    assert s.outcome.effect.action != "mystery"


def test_final_round(window, make_game):
    s = play(window, make_game(QUIZ), board="jeopardy", teams=["A", "B"])
    s.game.teams[0].score = 1000
    s._finish()
    assert s.pages.currentWidget() is s.bets_page
    assert [b.maximum() for b in s.bet_boxes] == [1000, 400]
    s.bet_boxes[0].setValue(300)
    s.bet_boxes[1].setValue(400)
    s._final_question()
    assert s.judge_button.isVisible() and not s.correct_button.isVisible()
    s._correct()      # the C key does nothing here
    s._close_question()
    assert [b.value() for b in s.bet_boxes] == [300, 400]     # the bets are kept
    s._final_question()
    s._show_judge()
    s.judge_buttons[1].click()
    s._end_final()
    assert [t.score for t in s.game.teams] == [700, 400] and s.pages.currentWidget() is s.final_page
    s._show_board()
    s._open(s.game.tiles[0])
    assert s.correct_button.isVisible() and not s.judge_button.isVisible()


def test_leaving_the_final_round_goes_back_to_the_game(window, make_game):
    s = play(window, make_game(QUIZ), board="jeopardy")
    s._finish()
    s._leave_final()
    s._open(s.game.tiles[0])
    s._correct()
    assert s.pages.currentWidget() is s.effect_page
    s._undo()
    assert s.game.teams[0].score == 0


@pytest.mark.parametrize("letter", "CXTH")
def test_keys_open_tiles_on_the_board(window, make_game, letter):
    s = play(window, make_game({"Questions/Q": [f"{i} pic.png" for i in range(26)]}))
    window.activateWindow()
    QTest.qWait(20)
    QTest.keyClick(window, getattr(Qt, f"Key_{letter}"))
    assert s.tile.label == letter and s.pages.currentWidget() is s.question_page


def test_student_picker(window, make_game):
    dialog = ClassListDialog(window.library)
    dialog.add_class("3B")
    dialog.names.setPlainText("Amy\n\n Bo \nCy")
    dialog._save()
    assert window.library.classes == {"3B": ["Amy", "Bo", "Cy"]}
    assert not play(window, make_game(PETS)).student_button.isVisible()
    s = play(window, make_game(PETS), student_class="3B")
    assert s.student_button.isVisible()
    s.wheel.turn.setDuration(30)
    picked = []
    for _ in range(3):
        s._spin()
        while not s.wheel.chosen:
            QTest.qWait(10)
        part = 360 / len(s.wheel.names)
        under_pointer = s.wheel.names[int((-s.wheel.angle % 360) // part)]
        assert under_pointer == s.wheel.chosen
        picked.append(s.wheel.chosen)
    assert sorted(picked) == ["Amy", "Bo", "Cy"]
    s._key("Escape", None)
    assert not s.wheel.isVisible()


@pytest.mark.parametrize("on", [True, False])
def test_letters_on_replaced_icons(window, make_game, on):
    g = make_game(PETS | {"questionicon": ["A.png", "default.png"]})
    s = play(window, g, icon_labels=on)
    tile, = s.board_page.findChildren(TileButton)
    assert tile.show_label is on and not tile.image.isNull()


def test_editor(window, make_game, monkeypatch):
    monkeypatch.setattr(QMessageBox, "information", lambda *a: None)
    g = make_game({"Questions/Pets/200": ["cat.png"], "Rewards": ["Star.png"], "Bad Effects": ["Bomb.png"]},
                  board="jeopardy")
    g.save()
    beep(g.path / "cat.wav")
    beep(g.path / "question.wav")
    window.edit(g)
    e = window.stack.currentWidget()
    e.drop_on_questions([g.path / "cat.wav", g.path / "question.wav"])
    e.sentence_edit.setText("It is ___.")
    e._sentence_changed()
    q, = GameFolder(g.path).questions()
    assert q.sentence == "It is ___." and q.sound and q.pictures[0].sound.parent.name == "200"
    for i in range(e.tabs.count()):
        e.tabs.setCurrentIndex(i)
        window.grab()
