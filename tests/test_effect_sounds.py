from pathlib import Path

import pytest
from PySide6.QtCore import QFile
from PySide6.QtWidgets import QMessageBox

from gamemaker.editor import SOUNDS_TAB, EditorScreen
from gamemaker.engine import Outcome
from gamemaker.library import EFFECT_SOUNDS, SOUND_EVENTS, Library, parse_effect, sound_event
from gamemaker.sharing import open_shared, save_game
from gamemaker.widgets import Recording
from tests.test_screens import PETS, beep, play, window    # noqa: F401


@pytest.fixture
def played(monkeypatch):
    """The names of the sounds that a game plays.  Built-in ones are in brackets."""
    names = []
    monkeypatch.setattr(Recording, "play", lambda self, path: names.append(path.name))
    monkeypatch.setattr("gamemaker.sound.Sounds.play", lambda self, name, always=False: names.append(f"({name})"))
    return names


def add(game, *names, folder=EFFECT_SOUNDS):
    (game.path / folder).mkdir(exist_ok=True)
    for name in names:
        beep(game.path / folder / name)


@pytest.mark.parametrize("name,event", [
    ("correct.mp3", "correct"), ("Correct 2.wav", "correct"), ("WRONG(3).ogg", "wrong"), ("win_1.mp3", "win"),
    ("time.mp3", "time"), ("timer.mp3", ""), ("my correct.mp3", ""), ("2.mp3", "")])
def test_names(name, event):
    assert sound_event(Path(name)) == event


def test_folder(make_game):
    g = make_game({"What is it": ["a tiger.png"]})            # a game without a folder named Questions
    add(g, "correct 1.wav", "correct 2.wav", "Win.wav", "boom.wav", folder="Sound Effects")
    (g.path / "Sound Effects/readme.txt").write_text("x")
    named, unused = g.effect_sounds()
    assert {k: [p.name for p in v] for k, v in named.items()} == {
        "correct": ["correct 1.wav", "correct 2.wav"], "win": ["Win.wav"]}
    assert [p.name for p in unused] == ["boom.wav"]
    assert [q.text for q in g.questions()] == ["What is it"]


def test_new_game_has_the_folder(tmp_path):
    assert (Library(tmp_path / "games", tmp_path / "c.json").create("New").path / "sounds/effects").is_dir()


def test_game_plays_own_sounds(window, make_game, played):    # noqa: F811
    g = make_game(PETS)
    add(g, "open.wav", "correct.wav", "wrong.wav", "tick.wav", "time.wav")
    s = play(window, g, mystery=False, sound=True)
    s._open(s.game.tiles[0])
    s.seconds = 2
    s._tick()
    s._tick()
    s._wrong()
    assert played[:4] == ["open.wav", "tick.wav", "time.wav", "wrong.wav"]
    played.clear()
    s = play(window, g, mystery=True, sound=True)
    s._open(s.game.tiles[0])
    s._correct()                                              # the closed boxes: the answer was correct
    assert played == ["open.wav", "correct.wav"]
    s._show_effect(s.game.open_box(0))
    assert played[2:] in (["(reward)"], ["(special)"], ["(bad)"])


def test_recording_of_a_picture_goes_first(window, make_game, played):    # noqa: F811
    g = make_game({"Questions/What is it": ["a tiger.png"], "Rewards": ["Star 2.png"]})
    add(g, "reward.wav", "open.wav")
    add(g, "Star 2.wav", folder="Rewards")
    add(g, "question.wav", folder="Questions/What is it")
    s = play(window, g, mystery=True, sound=True)
    s._open(s.game.tiles[0])
    star = parse_effect("reward", g.path / "Rewards/Star 2.png")
    s._show_effect(Outcome(star, 2, "Star", []))
    assert played == ["question.wav", "Star 2.wav"]
    (g.path / "Rewards/Star 2.wav").unlink()
    s._show_effect(Outcome(star, 2, "Star", []))
    assert played[-1] == "reward.wav"


def test_real_player_is_muted_and_lets_go(window, make_game):    # noqa: F811
    g = make_game(PETS)
    add(g, "open.wav", "tick.wav")
    s = play(window, g, sound=True)
    s._open(s.game.tiles[0])
    s._sound("tick")
    assert s.own_sound._player.source().fileName() == "open.wav"       # the tick did not cut it off
    s._toggle_sound()
    assert s.own_sound._audio.isMuted() and s.tick_sound._audio.isMuted()
    s.close_game()
    assert s.own_sound._player.source().isEmpty() and s.tick_sound._player.source().isEmpty()


def test_editor(app, make_game, tmp_path, monkeypatch):
    g = make_game(PETS)                                       # an older game, without the folder
    editor = EditorScreen(g)
    assert len(editor.sound_grid.cards) == len(SOUND_EVENTS)
    messages, trash = [], []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: messages.append(a[2]))
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    monkeypatch.setattr(QFile, "moveToTrash", lambda f: trash.append(Path(f).name) or True)
    for name in ("Correct 1.wav", "correct 2.wav", "boom.wav"):
        beep(tmp_path / name)
    editor._add_sounds([tmp_path / "Correct 1.wav", tmp_path / "correct 2.wav"])
    assert not messages and len(g.effect_sounds()[0]["correct"]) == 2
    editor._add_sounds([tmp_path / "boom.wav"])
    assert "correct" in messages[0] and not g.effect_sounds()[1]
    add(g, "boom.wav")
    editor.refresh()
    assert len(editor.sound_grid.cards) == len(SOUND_EVENTS) + 1
    editor._remove_sound(g.path / EFFECT_SOUNDS / "boom.wav")
    assert trash == ["boom.wav"]
    assert SOUNDS_TAB in editor.page_names


def test_shared_game_keeps_its_sounds(make_game, tmp_path):
    g = make_game(PETS)
    add(g, "win.wav")
    save_game(g, tmp_path / "shared.zip")
    other = Library(tmp_path / "other", tmp_path / "c.json")
    assert "win" in open_shared(other, tmp_path / "shared.zip").effect_sounds()[0]
