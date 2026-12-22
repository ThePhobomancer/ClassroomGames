import random

import pytest

from gamemaker.engine import Game, StudentPicker
from gamemaker.library import Effect


def content(n=6, m=3):
    return {f"Questions/Q{i}": [f"q{i} pic {j}x.png" for j in range(m)] for i in range(n)}


def effect(action, amount=3, kind="special"):
    return Effect(kind, None, "", action, amount)


def categories(n=3, values=(200, 400, 600, 800, 1000)):
    return {f"Questions/C{i}/{v}": [f"c{i} v{v} a.png", f"c{i} v{v} b.png"] for i in range(n) for v in values}


@pytest.fixture
def game(make_game):
    """A Jeopardy game with scores 1000, 2000 and 3000, and a 200 point tile open."""
    g = Game(make_game(categories(), board="jeopardy", teams=["A", "B", "C"]), seed=1)
    for team, score in zip(g.teams, (1000, 2000, 3000)):
        team.score = score
    g.open(g.tiles[0])
    return g


def scores(g):
    return [t.score for t in g.teams]


def test_boards(make_game):
    letters = Game(make_game(content(), board="letters"))
    assert [t.label for t in letters.tiles] == list("ABCDEFGHIJKLMNOPQR")
    many = Game(make_game(content(6, 6), board="letters"))
    assert len(many.tiles) == 26 and {t.question for t in many.tiles} == {f"Q{i}" for i in range(6)}
    numbers = Game(make_game(content(), board="numbers", tiles=40, scramble=True))
    assert sorted(int(t.label) for t in numbers.tiles) == list(range(1, 41))


def test_small_board_picks_random_folders_and_pictures(make_game):
    folder = make_game(content(8, 4), tiles=5)
    seen_folders, seen_pictures = set(), set()
    for seed in range(80):
        tiles = Game(folder, seed=seed).tiles
        assert len({t.question for t in tiles}) == 5     # five different folders
        seen_folders |= {t.question for t in tiles}
        seen_pictures |= {t.picture.path for t in tiles}
    assert len(seen_folders) == 8 and len(seen_pictures) == 32


def test_jeopardy_picks_random_categories_and_pictures(make_game):
    folder = make_game({f"Questions/C{i}/200": [f"{a}.png" for a in ("tiger", "pig", "lion", "bear", "zebra")]
                        for i in range(8)}, board="jeopardy")
    games = [Game(folder, seed=seed) for seed in range(80)]
    assert {c for g in games for c in g.categories} == {f"C{i}" for i in range(8)}
    assert len({t.picture.path for g in games for t in g.tiles}) == 40
    assert all(len(g.tiles) == 6 for g in games)


def test_jeopardy_board(make_game):
    g = Game(make_game(categories(8), board="jeopardy"))
    assert len(g.categories) == 6 and len(g.tiles) == 30
    for t in g.tiles:
        assert g.categories[t.column] == t.question
        assert t.picture.path.parent.name == str(t.value) and t.value == (t.row + 1) * 200


def test_jeopardy_board_with_gaps(make_game):
    g = Game(make_game({"Questions/A/100": ["x.png"], "Questions/A/300": ["y.png"], "Questions/B/200": ["z.png"]},
                       board="jeopardy"))
    assert [(t.column, t.row, t.value) for t in g.tiles] == [(0, 0, 100), (0, 2, 300), (1, 1, 200)]


def test_pictures_without_points_folders_still_make_a_board(make_game):
    g = Game(make_game(content(2, 7), board="jeopardy"))
    assert [t.value for t in g.tiles] == [200, 400, 600, 800, 1000] * 2


def test_letter_games_use_pictures_from_points_folders(make_game):
    assert len(Game(make_game(categories(1), board="letters")).tiles) == 10


@pytest.mark.parametrize("board", ["letters", "numbers"])
def test_letter_and_number_games_keep_no_score(make_game, board):
    g = Game(make_game(content(), board=board, teams=["A", "B"]))
    assert g.teams == []
    g.open(g.tiles[0])
    out = g.resolve(effect("steal"))
    assert out.done and out.choices == [] and out.text == "Steal 3 points from another team!"
    assert g.resolve(effect("gain", 1, "reward")).text == "1 point!"
    assert not g.wrong()
    g.end_turn()
    assert g.tiles[0].used
    g.undo()
    assert not g.tiles[0].used


def test_points_can_be_left_out(make_game):
    g = Game(make_game(content(), max_points=0))
    g.open(g.tiles[0])
    assert g.resolve(effect("gain", None, "reward")).text == ""
    assert g.resolve(effect("lose", None, "bad")).text == "Oh no! Lose points!"


def test_correct_answer_always_earns_the_tile(make_game):
    g = Game(make_game(categories() | {"Bad Effects": ["Bomb 1.png"]}, board="jeopardy", chance_reward=0,
                       chance_bad=100, after_correct="effect", teams=["A", "B"]))
    g.open(next(t for t in g.tiles if t.value == 800))
    assert g.correct().text == "Oh no! A loses 100 points!"
    assert scores(g) == [700, 0]


@pytest.mark.parametrize("values, unit", [((1, 2), 1), ((10, 20), 10), ((100, 200), 100), ((200, 400), 100)])
def test_small_numbers_fit_the_board(make_game, values, unit):
    assert Game(make_game(categories(1, values), board="jeopardy")).unit == unit


def test_empty_game(make_game):
    g = Game(make_game({"Questions": []}))
    assert g.tiles == [] and g.finished


@pytest.mark.parametrize("action, expected", [
    ("gain", [1000, 2000, 3000]),   # correct() gives the points of the tile
    ("everyone", [1300, 2300, 3300]), ("double", [2000, 2000, 3000]), ("again", [1300, 2000, 3000]),
    ("lose", [700, 2000, 3000]), ("all_lose", [700, 1700, 2700]), ("half", [500, 2000, 3000]),
    ("zero", [0, 2000, 3000]), ("skip", [1000, 2000, 3000]),
])
def test_direct_effects(game, action, expected):
    kind = "bad" if action in ("lose", "all_lose", "half", "zero", "skip") else "special"
    if action == "gain":
        kind = "reward"
    out = game.resolve(effect(action, kind=kind))
    assert out.done and scores(game) == expected


@pytest.mark.parametrize("action, target, expected", [
    ("swap", 2, [3000, 2000, 1000]), ("steal", 1, [1300, 1700, 3000]), ("blast", 1, [1000, 1700, 3000]),
    ("battle", 0, [1300, 2000, 3000]),
])
def test_team_effects(game, action, target, expected):
    out = game.resolve(effect(action))
    assert not out.done and scores(game) == [1000, 2000, 3000]
    game.choose(out, target)
    game.choose(out, target)   # a double click changes nothing
    assert out.done and scores(game) == expected


def test_turns_skip_and_again(game):
    game.teams[1].skip = 1
    game.end_turn()
    assert game.current == 2 and game.teams[1].skip == 0
    game.open(game.tiles[1])
    game.resolve(effect("again"))
    game.end_turn()
    assert game.current == 2


def test_undo_restores_everything(game):
    game.resolve(effect("all_lose", kind="bad"))
    game.end_turn()
    assert game.tiles[0].used
    game.undo()
    assert scores(game) == [1000, 2000, 3000] and not game.tiles[0].used and game.current == 0
    game.adjust(0, 5)
    game.undo()
    assert scores(game) == [1000, 2000, 3000]


def test_jeopardy_wrong_answers(make_game):
    g = Game(make_game(categories(), board="jeopardy", teams=["A", "B"]))
    tile = next(t for t in g.tiles if t.value == 400)
    g.open(tile)
    assert g.wrong() and g.answering == 1
    assert not g.wrong()
    assert scores(g) == [-400, -400]
    g.end_turn()
    assert g.current == 1 and tile.used


@pytest.mark.parametrize("board", ["letters", "numbers", "jeopardy"])
@pytest.mark.parametrize("teams, after", [(2, "boxes"), (6, "effect")])
def test_random_games_reach_the_end(make_game, board, teams, after):
    files = {"Rewards": ["Star 2.png", "Coin.png"], "Bad Effects": ["Bomb.png", "all.png", "skip.png", "half.png"],
             "Special Effects": ["a.png", "swap.png", "steal 2.png", "battle.png", "double.png", "mystery.png",
                                 "blast.png", "again.png", "everyone.png"]}
    folder = make_game(content() | files, board=board, teams=[f"T{i}" for i in range(teams)],
                       chance_reward=20, chance_special=50, chance_bad=30, after_correct=after)
    for seed in range(60):
        g, rng = Game(folder, seed=seed), random.Random(seed)
        while not g.finished:
            g.open(rng.choice([t for t in g.tiles if not t.used]))
            before = scores(g)
            if rng.random() < .3:
                while g.wrong():
                    pass
            else:
                out = g.correct()
                if out.effect.action == "mystery":
                    assert len(g.boxes) == 3
                    out = g.open_box(rng.randrange(3))
                    assert out.effect.action != "mystery"
                if out.choices:
                    assert scores(g)[g.answering] == before[g.answering] + g.tile.value
                    g.choose(out, rng.choice(out.choices))
                assert out.done and out.text
            g.end_turn()
            assert g.current in range(teams) and len(g.teams) == (teams if board == "jeopardy" else 0)


def test_mystery_boxes_hold_one_of_each(make_game):
    files = {"Rewards": ["Star.png"], "Special Effects": ["Mystery.png", "Swap.png"], "Bad Effects": ["Bomb.png"]}
    for seed in range(20):
        g = Game(make_game(content() | files), seed=seed)
        g.open(g.tiles[0])
        assert g.correct().effect.action == "mystery"
        assert sorted(e.kind for e in g.boxes) == ["bad", "reward", "special"]
        assert "mystery" not in [e.action for e in g.boxes]


def test_mystery_boxes_without_bad_effects(make_game):
    g = Game(make_game(content() | {"Rewards": ["Star.png"], "Bad Effects": ["Bomb.png"]}, chance_bad=0), seed=1)
    g.open(g.tiles[0])
    g.correct()
    assert [e.kind for e in g.boxes] == ["reward"] * 3
    g = Game(make_game(content(), name="No effects"), seed=1)
    g.open(g.tiles[0])
    g.correct()
    assert g.open_box(2).done


def test_final_round(make_game):
    g = Game(make_game(categories(2), board="jeopardy", teams=["A", "B", "C"]), seed=3)
    final = g.final_question()
    assert final.picture.points == 1000 and final.picture.path not in {t.picture.path for t in g.tiles}
    g.teams[0].score, g.teams[1].score = 3000, -200
    assert [g.most_bet(i) for i in range(3)] == [3000, 1000, 1000]
    g.finish_final([3000, 500, 99999], [False, True, True])
    assert scores(g) == [0, 300, 1000]
    g.undo()
    assert scores(g) == [3000, -200, 0]


def test_final_round_when_every_picture_was_used(make_game):
    assert Game(make_game({"Questions/A/200": ["x.png"]}, board="jeopardy")).final_question().question == "A"


def test_everybody_gets_a_turn():
    picker = StudentPicker(["Amy", " Bo ", "", "Cy", "Amy"], random.Random(1))
    assert picker.names == ["Amy", "Bo", "Cy"]
    for _ in range(5):
        assert sorted(picker.pick() for _ in range(3)) == ["Amy", "Bo", "Cy"]


@pytest.mark.parametrize("board", ["letters", "jeopardy"])
def test_a_game_can_be_continued(make_game, board):
    folder = make_game(categories(), board=board, teams=["A", "B"])
    g = Game(folder, seed=5)
    g.open(g.tiles[3])
    g.wrong()
    g.end_turn()
    g.open(g.tiles[4])
    g.correct()
    g.end_turn()
    folder.save_progress(g.state())
    folder.settings.board, folder.settings.teams = "numbers", ["X", "Y", "Z"]     # changed in the meantime
    again = Game(folder, saved=folder.load_progress())
    assert again.state() == g.state() and again.jeopardy == (board == "jeopardy")
    assert [t.picture.path for t in again.missed] == [g.tiles[3].picture.path]
    g.tiles[7].picture.path.unlink()
    assert len(Game(folder, saved=folder.load_progress()).tiles) == len(g.tiles) - 1


@pytest.mark.parametrize("change", [
    {"tiles": []}, {"tiles": 5}, {"teams": []}, {"current": 9}, {"categories": []}, {"missed": [99]}, {"teams": [{}]}])
def test_damaged_progress_is_refused(make_game, change):
    folder = make_game(categories(), board="jeopardy")
    with pytest.raises(ValueError):
        Game(folder, saved=Game(folder).state() | change)


def test_missed_pictures(game):
    game.wrong()
    game.wrong()
    assert game.missed == [game.tiles[0]]
    game.undo()
    assert game.missed == []


@pytest.mark.parametrize("board, labels", [
    ("korean", "ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎㅏㅑㅓㅕㅗㅛㅜㅠㅡㅣ"), ("syllables", "가나다라마바사아자차카타파하")])
def test_korean_letters(make_game, board, labels):
    folder = make_game({"Questions/What is it": [f"{chr(97 + i)}x.png" for i in range(26)]}, board=board)
    assert "".join(t.label for t in Game(folder).tiles) == labels
