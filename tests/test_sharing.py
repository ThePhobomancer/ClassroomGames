import json
import zipfile

import pytest

from gamemaker.library import GameFolder, Library
from gamemaker.sharing import ShareError, open_shared, save_game


@pytest.fixture
def library(tmp_path):
    return Library(tmp_path / "library", tmp_path / "config.json")


def make_zip(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path


def test_there_and_back(make_game, library, tmp_path):
    g = make_game({"Questions/Pets/200": ["cat.png"], "Rewards": ["Star 2.png"], "Special Effects": ["Fox.png"],
                   "questionicon": ["A.png"]}, board="jeopardy", student_class="Class 3B")
    (g.path / "Questions/Pets/200/cat.mp3").write_bytes(b"meow")
    (g.path / "notes.docx").write_bytes(b"private")
    g.settings.answers["Pets/200/cat.png"] = "a big cat"
    g.settings.effects["special/Fox.png"] = {"action": "steal", "amount": 4}
    g.settings.questions["Pets"] = {"text": "What is it?", "sentence": "It is ___."}
    g.save()
    save_game(g, tmp_path / "shared.zip")
    assert b"Class 3B" not in (tmp_path / "shared.zip").read_bytes()
    new = open_shared(library, tmp_path / "shared.zip")
    assert new.path == library.root / "Game" and [p.name for p in library.root.iterdir()] == ["Game"]
    q, = new.questions()
    assert (q.text, q.sentence, q.pictures[0].answer, q.pictures[0].points) == ("What is it?", "It is ___.", "a big cat", 200)
    assert q.pictures[0].sound.read_bytes() == b"meow"
    assert (new.effects("special")[0].action, new.effects("special")[0].amount) == ("steal", 4)
    assert new.settings.board == "jeopardy" and not (new.path / "notes.docx").exists()
    assert open_shared(library, tmp_path / "shared.zip").name == "Game (2)"     # never overwrites


def test_names_that_windows_refuses(library, tmp_path):
    settings = {"answers": {"Is it big?/yes: very.png": "Yes!"}, "questions": {"Is it big?": {"sentence": "It ___"}},
                "effects": {"bad/Boo?.png": {"action": "zero", "amount": 0}}}
    new = open_shared(library, make_zip(tmp_path / "a.zip", {
        "My: game?/Questions/Is it big?/yes: very.png": b"1", "My: game?/Questions/Is it big?/YES - very.png": b"2",
        "My: game?/Bad Effects/Boo?.png": b"3", "My: game?/game.json": json.dumps(settings)}))
    assert not set("".join(str(p.relative_to(library.root)) for p in new.path.rglob("*"))) & set('?:*"<>|')
    q, = new.questions()
    assert q.text == "Is it big?" and q.sentence == "It ___" and len(q.pictures) == 2
    assert "Yes!" in [p.answer for p in q.pictures]
    assert new.effects("bad")[0].action == "zero"


@pytest.mark.parametrize("top", ["", "Fun/"])
def test_zip_made_by_hand(library, tmp_path, top):
    new = open_shared(library, make_zip(tmp_path / "My zip.zip", {f"{top}Questions/Pets/cat.png": b"1"}))
    assert new.name == ("Fun" if top else "My zip") and new.questions()[0].text == "Pets"


def test_dangerous_files_stay_out(library, tmp_path):
    new = open_shared(library, make_zip(tmp_path / "x.zip", {
        "G/Questions/Pets/cat.png": b"1", "../../evil.png": b"2", "/etc/evil.png": b"3", "G/run.exe": b"4",
        "C:\\evil.png": b"5", "G/Questions/Pets/x.bat": b"6"}))
    assert not list(tmp_path.glob("evil*")) and not list(tmp_path.parent.glob("evil*"))
    assert all(p.resolve().is_relative_to(library.root.resolve()) for p in library.root.rglob("*"))
    assert not list(new.path.rglob("*.exe")) and not list(new.path.rglob("*.bat"))


@pytest.mark.parametrize("files", [{}, {"a.txt": b"x"}, {"Rewards/a.png": b"x"}])
def test_not_a_game(library, tmp_path, files):
    with pytest.raises(ShareError):
        open_shared(library, make_zip(tmp_path / "x.zip", files))
    assert list(library.root.iterdir()) == []


def test_damaged_file(library, tmp_path):
    (tmp_path / "x.zip").write_bytes(b"PK nonsense")
    with pytest.raises(ShareError):
        open_shared(library, tmp_path / "x.zip")
