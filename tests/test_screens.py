"""Click through the real screens, without showing them."""
import wave

import pytest
from PySide6.QtTest import QTest
from PySide6.QtCore import QEventLoop, QMimeData, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

from gamemaker.app import MainWindow
from gamemaker.editor import ClassListDialog, FlashcardDialog
from gamemaker.flashcards import make_pdf, printable
from gamemaker.library import GameFolder, Library
from gamemaker.widgets import TileButton
from gamemaker.winner import Podium


@pytest.fixture
def window(app, tmp_path):
    w = MainWindow(Library(tmp_path / "games", tmp_path / "config.json"))
    w.sounds.enabled = False
    w.show()
    yield w
    w.close()


def wait(milliseconds):
    """Not QTest.qWait: it keeps Python locked, so that a sound that is just ending could block it for ever."""
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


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
    s = play(window, make_game(PETS), hints=False, sentences=False, after_correct="effect", final_round=False,
             questions={"What is it": {"sentence": "It is ___."}})
    s._open(s.game.tiles[0])
    assert s.answer_label.text() == "" and not s.hint_button.isVisible() and not s.question_sound.isVisible()
    s._correct()
    assert s.outcome.done and not s.boxes.isVisible()


@pytest.mark.parametrize("board", ["letters", "numbers", "korean", "jeopardy"])
def test_straight_back_to_the_board(window, make_game, board):
    s = play(window, make_game(QUIZ), board=board, after_correct="board", teams=["A", "B"], final_round=False)
    first = s.game.tiles[0]
    s._open(first)
    s._correct()
    assert s.pages.currentWidget() is s.board_page and first.used and s.outcome is None
    if board == "jeopardy":
        assert s.game.teams[0].score == first.value and s.game.current == 1
    s._undo()
    assert not first.used and not any(t.score for t in s.game.teams)
    for tile in s.game.tiles:
        s._open(tile)
        s._correct()
    assert s.pages.currentWidget() is s.final_page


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
    wait(20)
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
            wait(10)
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


@pytest.fixture
def copied(app):
    """Put a picture, or something else, on the clipboard."""
    def put(image=True, text="", urls=()):
        data = QMimeData()
        if image:
            picture = QImage(50, 40, QImage.Format_RGB32)
            picture.fill(QColor("blue"))
            data.setImageData(picture)
        if text:
            data.setText(text)
        if urls:
            data.setUrls([QUrl.fromLocalFile(str(u)) for u in urls])
        QApplication.clipboard().setMimeData(data)
    yield put
    QApplication.clipboard().clear()


def test_paste_into_a_question(window, make_game, copied, monkeypatch):
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Is it a cat?", True))
    g = make_game({"Questions/Pets/200": ["dog.png"]}, board="jeopardy")
    g.save()
    window.edit(g)
    e = window.stack.currentWidget()
    copied()
    e.new_points.setValue(400)
    QTest.keyClick(e.sentence_edit, Qt.Key_V, Qt.ControlModifier)      # also while the cursor is in a text box
    q, = GameFolder(g.path).questions()
    assert [(p.answer, p.points) for p in q.pictures] == [("dog", 200), ("Is it a cat?", 400)]
    copied(text="hello")
    QTest.keyClick(e.sentence_edit, Qt.Key_V, Qt.ControlModifier)
    assert e.sentence_edit.text() == "hello" and e.game.picture_count() == 2


def test_paste_on_the_other_pages(window, make_game, copied, monkeypatch):
    names = iter(["Crown 4", "default", "2"])
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: (next(names), True))
    monkeypatch.setattr(QMessageBox, "information", lambda *a: None)
    g = make_game(PETS)
    window.edit(g)
    e = window.stack.currentWidget()
    copied()
    pages = [e.tabs.tabText(i) for i in range(e.tabs.count())]
    for page in ("Rewards", "Question Icons", "Mystery Boxes", "Options"):
        e.tabs.setCurrentIndex(pages.index(page))
        e.paste()
    g = GameFolder(g.path)
    assert [x.amount for x in g.effects("reward")] == [4, 2]
    assert set(g.icons()[0]) == {"default"} and set(g.icons("mysterybox")[0]) == {"2"}
    e.tabs.setCurrentIndex(0)
    copied(image=False, urls=[g.path / "Rewards/Star 2.png"])
    e.paste()
    assert len(e.game.questions()[0].pictures) == 2
    copied(image=False, text="only text")
    e.paste()


@pytest.mark.parametrize("style, pages", [("word", 2), ("two_sided", 4), ("worksheet", 2)])
def test_flashcards(app, make_game, tmp_path, style, pages):
    g = make_game({"Questions/What is it": [f"thing {c}.png" for c in "abcde"]},
                  questions={"What is it": {"sentence": "It is ___."}})
    (g.path / "Questions/What is it/film.mp4").write_bytes(b"x")
    cards = printable(g.questions())
    assert len(cards) == 5
    assert make_pdf(cards, tmp_path / "cards.pdf", style, 4) == pages
    assert (tmp_path / "cards.pdf").read_bytes().startswith(b"%PDF")
    with pytest.raises(OSError):
        make_pdf(cards, tmp_path / "missing/cards.pdf")


@pytest.mark.parametrize("on", [True, False])
def test_winner_screen(window, make_game, on):
    s = play(window, make_game(QUIZ), board="jeopardy", winner_screen=on, teams=list("ABCDE"))
    for team, score in zip(s.game.teams, (100, 500, 500, 0, 300)):
        team.score = score
    s._show_final()
    window.grab()
    podium = s.final_page.findChild(Podium)
    assert (podium is not None) is on
    if on:
        assert [(place, name) for place, name, _, _ in podium.teams] == [(1, "B"), (1, "C"), (3, "E")]
        assert podium.timer.isActive()
        s._show_board()
        assert not podium.timer.isActive()


def test_share_and_flashcards_from_the_screens(window, make_game, tmp_path, monkeypatch):
    messages = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: messages.append(a[1]))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(tmp_path / "out"), ""))
    monkeypatch.setattr("gamemaker.editor.open_folder", lambda p: messages.append(p.name))
    window.home.share(make_game(PETS))
    window.home.add_shared(tmp_path / "out.zip")
    assert [g.name for g in window.library.games()] == ["Game"]
    FlashcardDialog(window.library.games()[0])._save()
    assert messages == ["Ready to share", "Game added", "out.pdf"]


def test_continue_and_review(window, make_game):
    folder = make_game({"Questions/What is it": ["cat.png", "dog.png", "owl.png"]})
    s = play(window, folder)
    assert not s.end_button.isVisible() and not s.continue_button.isVisibleTo(s.start_page)
    s._open(s.game.tiles[0])
    s._wrong()
    word = s.game.missed[0].picture.answer
    window.go_home()
    window.play(GameFolder(folder.path))
    s = window.stack.currentWidget()
    assert s.continue_button.isVisible()
    s.resume()
    assert [t.used for t in s.game.tiles] == [True, False, False] and s.end_button.isVisible()
    s._open(s.game.tiles[1])
    s._wrong()
    s._finish()
    assert GameFolder(folder.path).load_progress()         # not finished yet, so still there
    s._show_review(0)
    assert s.review_answer.text() == "" and s.review_count.text() == "1 of 2"
    s._key_next()
    assert s.review_answer.text() == word
    s._key_next()
    assert s.review_count.text() == "2 of 2"
    s._leave_review()
    assert s.pages.currentWidget() is s.final_page
    s._show_board()
    s._open(s.game.tiles[2])
    s._correct()
    s._next_turn()
    assert s.pages.currentWidget() is s.final_page and GameFolder(folder.path).load_progress() is None


@pytest.mark.parametrize("board, key, label", [
    ("korean", "r", "ㄱ"), ("korean", "ㄱ", "ㄱ"), ("korean", "C", "ㅊ"), ("syllables", "R", "가"), ("syllables", "ㅎ", "하")])
def test_keys_on_a_korean_board(window, make_game, board, key, label):
    s = play(window, make_game({"Questions/What is it": [f"{chr(97 + i)}x.png" for i in range(24)]}), board=board)
    s._key(key, lambda: None)
    assert s.tile.label == label and s.pages.currentWidget() is s.question_page


def test_choose_a_language(window, make_game, tmp_path):
    try:
        window.home.languages.setCurrentIndex(1)
        window.home.languages.activated.emit(1)
        wait(50)
        assert window.library.language == "ko" and "교실" in window.windowTitle()
        assert QMessageBox(QMessageBox.Question, "", "", QMessageBox.Cancel).button(QMessageBox.Cancel).text() == "취소"
        s = play(window, make_game({"Questions/What is it": ["cat.png"]}), board="jeopardy")
        assert [t.name for t in s.game.teams] == ["1팀", "2팀"]
        s._open(s.game.tiles[0])
        s._key_next()
        assert s.answer_label.text() == "cat" and s.question_label.text() == "What is it"
        window.edit(s.folder)
        editor = window.stack.currentWidget()
        assert editor.tabs.tabText(1) == "보상" and editor.page_names[1] == "Rewards"
    finally:
        window.choose_language("en")
    assert "Classroom" in window.windowTitle()
