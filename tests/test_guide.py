import pytest
from PySide6.QtWidgets import QFileDialog, QInputDialog

from gamemaker.guide import NewGameGuide
from gamemaker.library import STYLES, GameFolder, Settings, style_of, use_style
from gamemaker.app import MainWindow
from gamemaker.library import Library


@pytest.fixture
def pictures(make_game):
    """Folders as a teacher may have them: no game, just pictures."""
    return make_game({"What animal is this": ["cat.png", "dog.png"], "What food is this": ["pie.png"],
                      "Category/200": ["a.png"], "Category/400": ["b.png"], "Empty": []}, name="Mine").path


def test_styles():
    settings = Settings()
    assert style_of(settings) == "normal"
    for name in STYLES:
        use_style(settings, name)
        assert style_of(settings) == name
    settings.after_correct = "effect"
    assert style_of(settings) == ""


def test_guide_makes_a_game(app, tmp_path, pictures, monkeypatch):
    library = Library(tmp_path / "games", tmp_path / "config.json")
    library.root.mkdir()
    window = MainWindow(library)
    window.sounds.enabled = False

    def use(guide):
        assert not guide.next.isEnabled()
        guide.name.setText("Unit 4")
        guide.go(1)
        guide.add([pictures])                        # a folder that holds several
        guide.add([pictures / "What food is this"])  # there already
        assert [q[0] for q in guide.questions] == ["Category", "What animal is this", "What food is this"]
        monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Is it a cat?", True))
        guide.add([pictures / "What animal is this" / "cat.png"])
        monkeypatch.setattr(QFileDialog, "getOpenFileNames",
                            lambda *a, **k: ([str(pictures / "What food is this" / "pie.png")], ""))
        guide._type_question()
        guide._remove()
        guide.go(2)
        guide.styles._clicked("quick")
        guide._finish(True)
        return True
    monkeypatch.setattr(NewGameGuide, "exec", use)
    window.home.create()
    screen = window.stack.currentWidget()
    game = GameFolder(library.root / "Unit 4")
    assert screen.folder.path == game.path and screen is not window.home
    assert sorted((q.text, len(q.pictures)) for q in game.questions()) == [
        ("Category", 2), ("Is it a cat?", 1), ("What animal is this", 2), ("What food is this", 1)]
    assert [len(game.effects(k)) > 3 for k in ("reward", "special", "bad")] == [True] * 3
    assert style_of(game.settings) == "quick" and game.settings.board == "letters"
    assert (pictures / "What animal is this" / "cat.png").exists()
    screen.start()
    assert len(screen.game.tiles) == 6
    window.close()


def test_guide_without_pictures_and_cancelled(app, tmp_path, monkeypatch):
    guide = NewGameGuide()
    guide.name.setText("X")
    guide.boards.buttons()[-1].click()
    guide.go(1)
    assert guide.board() == "jeopardy" and not guide.jeopardy_hint.isHidden()
    guide.go(2)
    assert not guide.play_button.isEnabled() and guide.edit_button.isEnabled()
    library = Library(tmp_path / "games", tmp_path / "config.json")
    library.root.mkdir()
    window = MainWindow(library)
    monkeypatch.setattr(NewGameGuide, "exec", lambda g: False)
    window.home.create()
    assert not list(library.root.iterdir())
    window.close()


def test_guide_without_sample_effects(app, tmp_path):
    guide = NewGameGuide()
    guide.sample_effects.setChecked(False)
    game = Library(tmp_path / "games", tmp_path / "config.json").create("X")
    guide.fill(game)
    assert not any(game.effects(k) for k in ("reward", "special", "bad"))


def test_style_on_the_options_page(app, make_game):
    from gamemaker.editor import EditorScreen
    folder = make_game({"Questions/Q": ["a.png"]})
    editor = EditorScreen(folder)
    editor.styles._clicked("party")
    assert editor.option_boxes["scramble"].isChecked() and editor.option_boxes["max_points"].value() == 10
    assert style_of(GameFolder(folder.path).settings) == "party"
    editor.option_boxes["after_correct"].setCurrentIndex(2)
    assert GameFolder(folder.path).settings.after_correct == "board"
    assert editor.styles.style_name == "" and not any(b.isChecked() for b in editor.styles.buttons.values())
    editor.styles._clicked("normal")
    assert style_of(GameFolder(folder.path).settings) == "normal" and editor.option_boxes["after_correct"].currentData() == "boxes"


def test_every_file_window_opens(app, make_game, monkeypatch):
    from gamemaker.editor import EditorScreen
    folder = make_game({"Questions/Q": ["a.png"]})
    editor, filters = EditorScreen(folder), []

    def window(*args):
        filters.append(args[-1])
        return "", ""
    monkeypatch.setattr(QFileDialog, "getOpenFileName", window)
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a: ([], window(*a)[0]))
    editor._pick_files()
    editor._choose_sound(folder.path, "x")
    editor._choose_extra("background")
    assert ["*.mp4" in f for f in filters] == [True, False, False] and "*.mp3" in filters[1]
