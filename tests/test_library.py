import json

import pytest

from gamemaker.library import (BOXES, ICONS, GameFolder, Library, Settings, answer_text, fill_sentence, hint_text, parse_effect, safe_name,
                               sound_for)
from pathlib import Path


@pytest.mark.parametrize("name", ["Are you a boy or a girl", "What is this_", "wild_animals", "good Morning..x"])
def test_question_is_exactly_the_folder_name(make_game, name):
    q, = make_game({f"Questions/{name}": ["a.png"]}).questions()
    assert q.text == name


@pytest.mark.parametrize("stem, text", [
    ("I go by bus", "I go by bus"), ("polar_bear", "polar bear"), ("cat (2)", "cat"), ("cat - Copy", "cat"),
    ("1. cat", "cat"), ("7 seven", "7 seven"), ("IMG_20240101_1234", ""), ("DSC01234", ""),
    ("WhatsApp", "WhatsApp"), ("Screenshot 2024-01-01 at 10.20.30", ""), ("d41d8cd98f00b204e9800998ecf8427e", ""),
    ("7", "7"), ("猫", "猫"), ("picture", ""), ("pic", ""), ("plane", "plane"), ("Route 66", "Route 66"),
])
def test_answer_text(stem, text):
    assert answer_text(stem) == text


def test_letters_are_answers():
    assert [answer_text(c) for c in "Ppa"] == ["P", "p", "a"]


def test_numbered_series():
    names = ["cat1", "cat2", "dog_1", "bus3"]
    assert [answer_text(n, names) for n in names] == ["cat", "cat", "dog 1", "bus3"]


@pytest.mark.parametrize("kind, name, title, action, amount", [
    ("reward", "Alakazam 5.png", "Alakazam", "gain", 5), ("reward", "Coin +3 points.png", "Coin", "gain", 3),
    ("reward", "Star.png", "Star", "gain", None), ("reward", "IMG_1234.png", "", "gain", None),
    ("reward", "Star (2).png", "Star", "gain", None),
    ("special", "Steal 3.png", "Steal 3", "steal", 3), ("special", "Mewtwo swap.png", "Mewtwo swap", "swap", None),
    ("special", "Snake.png", "Snake", "auto", None), ("special", "Football.png", "Football", "auto", None),
    ("bad", "Bomb 3.png", "Bomb", "lose", 3), ("bad", "Team Rocket all 2.png", "Team Rocket all", "all_lose", 2),
])
def test_effect_names(kind, name, title, action, amount):
    e = parse_effect(kind, Path(name))
    assert (e.title, e.action, e.amount) == (title, action, amount)


@pytest.mark.parametrize("text", ["What?", "a/b\\c", "CON", "end.", "  ", "x" * 300, "../up"])
def test_safe_name(text):
    name = safe_name(text)
    assert name and not set(name) & set('<>:"/\\|?*') and len(name) <= 101
    assert name.upper() != "CON" and not name.endswith((".", " "))


def test_reads_folders(make_game):
    g = make_game({"questions/What is this": ["cat.png", "dog.JPG"], "Reward images": ["Star 2.png"]})
    (g.path / "questions/What is this/notes.txt").write_text("x")
    q, = g.questions()
    assert q.text == "What is this" and [p.answer for p in q.pictures] == ["cat", "dog"]
    assert g.effects("reward")[0].amount == 2 and g.effects("bad") == []


def test_plain_folder_of_folders_is_a_game(make_game):
    g = make_game({"Animals": ["cat.png"], "Food": ["egg.png"], "Rewards": ["Star.png"]})
    assert [q.text for q in g.questions()] == ["Animals", "Food"]
    g.add_question("Cars")
    assert [q.text for q in g.questions()] == ["Animals", "Cars", "Food"]


def test_question_keeps_forbidden_letters(make_game):
    g = make_game({"Questions": []})
    g.add_question("Yes / no: is it big?")
    again = GameFolder(g.path)
    assert again.questions()[0].text == "Yes / no: is it big?"


def test_changes_are_saved(make_game):
    g = make_game({"Questions/Pets": ["cat.png"], "Bad Effects": ["Boo.png"]})
    g.settings.answers["Pets/cat.png"] = "a cat"
    g.settings.effects["bad/Boo.png"] = {"action": "zero", "amount": 0}
    g.settings.questions["Pets"] = {"use": False, "text": "My pets"}
    g.save()
    g = GameFolder(g.path)
    q, = g.questions()
    assert (q.text, q.use, q.pictures[0].answer) == ("My pets", False, "a cat")
    assert g.effects("bad")[0].action == "zero"
    assert g.picture_count() == 0 and "at least one" in g.problems()[0]


@pytest.mark.parametrize("text", ["{broken", "[]", '{"board": 5, "teams": [1, ""], "tiles": -4, "answers": {"a": 1}}'])
def test_damaged_settings(make_game, text):
    g = make_game({"Questions/Pets": ["cat.png"]})
    (g.path / "game.json").write_text(text)
    g = GameFolder(g.path)
    assert g.settings.board == "letters" and g.settings.teams and g.settings.tiles == 0
    g.save()
    assert json.loads((g.path / "game.json").read_text())["board"] == "letters"
    if text == "{broken":
        assert (g.path / "game.json.damaged").read_text() == text


def test_adding_pictures_never_overwrites(make_game, tmp_path):
    g = make_game({"Questions/Pets": ["cat.png"], "other": ["cat.png"]})
    folder = g.path / "Questions/Pets"
    assert g.add_media(folder, [g.path / "other/cat.png", g.path / "game.json"]) == 1
    assert sorted(p.name for p in folder.iterdir()) == ["cat (2).png", "cat.png"]


def test_library(tmp_path, make_game):
    lib = Library(tmp_path / "games", tmp_path / "c.json")
    assert lib.first_run and lib.games() == []
    a = lib.create("Unit 1: Pets?")
    b = lib.create("Unit 1: Pets?")
    assert a.path != b.path
    lib.duplicate(a)
    outside = make_game({"Animals": ["cat.png"]}, name="Outside")
    lib.link(outside.path)
    lib = Library(tmp_path / "elsewhere", tmp_path / "c.json")
    assert not lib.first_run and len(lib.games()) == 4
    lib.unlink(outside.path)
    assert len(lib.games()) == 3 and outside.path.exists()


def test_videos_count_as_pictures(make_game):
    g = make_game({"Questions/What is it": ["cat.gif"], "Rewards": []})
    (g.path / "Questions/What is it/dog runs.MP4").write_bytes(b"x")
    (g.path / "Rewards/Party 4.webm").write_bytes(b"x")
    q, = g.questions()
    assert [p.answer for p in q.pictures] == ["cat", "dog runs"]
    assert g.effects("reward")[0].amount == 4 and g.cover().name == "cat.gif"


def test_jeopardy_folders(make_game):
    g = make_game({"Questions/What animal is this/200": ["tiger.png"], "Questions/What animal is this/$1000": ["yak.png"],
                   "Questions/What animal is this/100 points": ["cat.png"], "Questions/What animal is this/notes": ["x.png"],
                   "Questions/What animal is this": ["dog.png"]}, board="jeopardy")
    q, = g.questions()
    assert [(p.answer, p.points) for p in q.pictures] == [("dog", 0), ("cat", 100), ("tiger", 200), ("yak", 1000)]
    assert "no points" in g.problems()[0]


def test_changing_points_moves_the_picture(make_game):
    g = make_game({"Questions/Pets/200": ["cat.png"], "Questions/Pets/$400": ["cat.png"]}, board="jeopardy")
    g.settings.answers["Pets/200/cat.png"] = "Tom"
    q, = g.questions()
    g.set_points(q, q.pictures[0], 400)
    q, = GameFolder(g.path).questions()
    assert [(p.path.name, p.answer, p.points) for p in q.pictures] == [("cat (2).png", "Tom", 400), ("cat.png", "cat", 400)]
    g.set_points(q, q.pictures[1], 0)
    assert (g.path / "Questions/Pets/cat.png").exists()


def test_import_keeps_points(make_game):
    source = make_game({"Pets/200": ["cat.png"], "Pets": ["dog.png"]}, name="Source")
    g = make_game({"Questions": []}, board="jeopardy")
    g.import_question_folder(source.path / "Pets")
    q, = g.questions()
    assert [p.points for p in q.pictures] == [0, 200]


def test_new_category_has_points_folders(make_game):
    folder = make_game({"Questions": []}, board="jeopardy").add_question("Pets")
    assert sorted(int(p.name) for p in folder.iterdir()) == [200, 400, 600, 800, 1000]


def test_at_least_two_teams(make_game):
    g = make_game({"Questions": []})
    (g.path / "game.json").write_text('{"teams": ["Reds"]}')
    assert GameFolder(g.path).settings.teams == ["Reds", "Team 2"]


def test_question_icons(make_game):
    g = make_game({"Animals": ["cat.png"], "questionicon": ["a.png", "B.jpg", "07.png", "10.png", "Default.gif", "ball.png", "0.png"]})
    named, unused = g.icons()
    assert {k: p.name for k, p in named.items()} == {"A": "a.png", "B": "B.jpg", "7": "07.png", "10": "10.png",
                                                      "default": "Default.gif"}
    assert [p.name for p in unused] == ["0.png", "ball.png"]
    assert [q.text for q in g.questions()] == ["Animals"]      # the icons are not a question
    assert make_game({"Animals": ["cat.png"]}, name="Plain").icons() == ({}, [])


def test_choosing_another_default_icon(make_game):
    g = make_game({"questionicon": ["default.png", "ball.jpg"]})
    g.make_default_icon(ICONS, g.path / "questionicon/ball.jpg")
    named, unused = g.icons()
    assert named["default"].name == "default.jpg" and [p.name for p in unused] == ["old default.png"]


def test_mystery_box_pictures(make_game):
    g = make_game({"Animals": ["cat.png"], "mysterybox": ["default.gif", "2.png", "4.png", "A.png"]})
    named, unused = g.icons(BOXES)
    assert set(named) == {"default", "2"} and [p.name for p in unused] == ["4.png", "A.png"]
    assert g.icons() == ({}, []) and [q.text for q in g.questions()] == ["Animals"]


def test_new_games_have_folders_for_icons(tmp_path):
    path = Library(tmp_path / "games", tmp_path / "c.json").create("X").path
    assert (path / "images/icons").is_dir() and (path / "images/mystery boxes").is_dir()


@pytest.mark.parametrize("answer, steps", [
    ("a tiger", ["a   t _ _ _ _", "a   t i _ _ _", "a   t i g _ _", "a   t i g e _", "a   t i g e _"]),
    ("猫", ["_"]), ("T-shirt", ["T - _ _ _ _ _"]), ("", [""]),
])
def test_hints(answer, steps):
    assert [hint_text(answer, i + 1).replace("\u00a0", " ") for i in range(len(steps))] == steps


@pytest.mark.parametrize("sentence, answer, text", [
    ("It is ___.", "a tiger", "It is a tiger."), ("It is ___.", "", "It is _____."), ("I like", "tea", "I like tea"),
    ("", "tea", "tea"),
])
def test_sentences(sentence, answer, text):
    assert fill_sentence(sentence, answer) == text


def test_recordings(make_game):
    g = make_game({"Questions/Pets/200": ["cat.png"], "Questions/Pets": ["dog.png"], "Rewards": ["Star 2.png"]},
                  board="jeopardy")
    pets = g.path / "Questions/Pets"
    for name in ("200/CAT.mp3", "question.wav"):
        (pets / name).write_bytes(b"x")
    (g.path / "Rewards/Star 2.ogg").write_bytes(b"x")
    q, = g.questions()
    assert q.sound.name == "question.wav" and [p.sound and p.sound.name for p in q.pictures] == [None, "CAT.mp3"]
    assert sound_for(g.effects("reward")[0].path).name == "Star 2.ogg"
    g.set_points(q, q.pictures[1], 400)       # the recording moves too
    q, = g.questions()
    assert q.pictures[1].sound.relative_to(pets).as_posix() == "400/cat.mp3"


def test_copying_keeps_recordings_with_their_pictures(make_game):
    source = make_game({"Pets": ["cat.png"]}, name="Source").path / "Pets"
    (source / "cat.mp3").write_bytes(b"new")
    (source / "question.mp3").write_bytes(b"q")
    g = make_game({"Questions/Mine": ["cat.png"]})
    mine = g.path / "Questions/Mine"
    assert g.add_media(mine, [source / "cat.png", source / "cat.mp3"]) == 1
    assert (mine / "cat (2).mp3").read_bytes() == b"new" and not (mine / "cat.mp3").exists()
    g.set_sound(mine, "cat", source / "question.mp3")
    assert (mine / "cat.mp3").read_bytes() == b"q"
    assert sound_for(g.import_question_folder(source), "question")


def test_class_lists_are_saved(tmp_path):
    lib = Library(tmp_path / "games", tmp_path / "c.json")
    lib.classes["3B"] = ["Amy", "李明"]
    lib.save()
    assert Library(tmp_path / "games", tmp_path / "c.json").classes == {"3B": ["Amy", "李明"]}
    (tmp_path / "c.json").write_text('{"classes": {"x": 3, "y": [1, "Bo"]}}')
    assert Library(tmp_path / "games", tmp_path / "c.json").classes == {"y": ["Bo"]}


def test_korean_names_in_every_form(make_game):
    import unicodedata
    folder = make_game({"questionicon": ["ㄱ.png", "\u1102.png", "\u1161.png", "가.png", "각.png"],
                        unicodedata.normalize("NFD", "Questions/이것은 무엇입니까"): [unicodedata.normalize("NFD", "호랑이.png")]})
    named, unused = folder.icons()
    assert set(named) == {"ㄱ", "ㄴ", "ㅏ", "가"} and [p.name for p in unused] == ["각.png"]
    question = folder.questions()[0]
    assert (question.text, question.pictures[0].answer) == ("이것은 무엇입니까", "호랑이")
    sound = question.pictures[0].path.with_name("호랑이.mp3")
    sound.write_bytes(b"x")
    assert folder.questions()[0].pictures[0].sound == sound


@pytest.mark.parametrize("saved, now", [({}, "boxes"), ({"mystery": True}, "boxes"), ({"mystery": False}, "effect"),
                                        ({"after_correct": "board", "mystery": False}, "board"),
                                        ({"after_correct": "?"}, "boxes")])
def test_after_a_correct_answer(saved, now):
    assert Settings.from_dict(saved).after_correct == now
