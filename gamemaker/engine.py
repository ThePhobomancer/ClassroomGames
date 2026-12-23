"""The rules of a running game.  No GUI code in here.

Only Jeopardy has teams and scores.  Letter and number games show the same
rewards and effects, but the teacher keeps the score.
"""

from __future__ import annotations

import random
import string
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from .i18n import tr
from .library import JEOPARDY_POINTS, KOREAN, SPECIAL_ACTIONS, SYLLABLES, Effect, GameFolder, Picture, QuestionFolder

ALPHABETS = {"letters": string.ascii_uppercase, "korean": KOREAN, "syllables": SYLLABLES}
MAX_NUMBERS = 60
AUTO_NUMBERS = 30
CATEGORIES = 6


@dataclass
class Tile:
    label: str
    question: str
    picture: Picture
    value: int = 0
    sentence: str = ""
    sound: Path | None = None    # recording of the question
    column: int = 0
    row: int = 0
    used: bool = False


@dataclass
class Team:
    name: str
    score: int = 0
    skip: int = 0


@dataclass
class Outcome:
    """What the team found behind the tile."""
    effect: Effect
    amount: int
    text: str
    choices: list[int]        # teams to choose from; empty when nothing to choose
    done: bool = False


def points(n: int) -> str:
    return tr("{n} point" if n == 1 else "{n} points", n=n)


def describe(action: str, n: int) -> str:
    """The instruction for a game in which the teacher keeps the score."""
    some = points(n) if n else tr("points")
    return {
        "gain": tr("{points}!", points=some) if n else "",
        "swap": tr("Swap points with another team!"),
        "steal": tr("Steal {points} from another team!", points=some),
        "blast": tr("Take {points} off another team!", points=some),
        "battle": tr("Battle! Rock, paper, scissors against another team.")
                  + (" " + tr("The winner gets {points}!", points=some) if n else ""),
        "double": tr("Double your points!"),
        "everyone": tr("Every team gets {points}!", points=some),
        "again": tr("{points} and another turn!", points=some) if n else tr("Have another turn!"),
        "mystery": tr("Pick a mystery box!"),
        "lose": tr("Oh no! Lose {points}!", points=some),
        "all_lose": tr("Oh no! All teams lose {points}!", points=some),
        "half": tr("Oh no! Lose half your points!"),
        "zero": tr("Oh no! Lose all your points!"),
        "skip": tr("Oh no! Miss your next turn!"),
    }[action]


class Game:
    def __init__(self, folder: GameFolder, seed=None, saved: dict | None = None):
        """A new game, or with the result of state() a game that was not finished.

        Raises ValueError when there is nothing left to play in the saved game.
        """
        self.rng = random.Random(seed)
        self.settings = folder.settings
        self.folder = folder
        self.jeopardy = (saved or {}).get("board", self.settings.board) == "jeopardy"
        self.teams = [Team(n) for n in self.settings.teams] if self.jeopardy else []
        self.categories: list[str] = []
        self.tiles = self._deal(folder) if saved is None else []
        self.effects = {k: folder.effects(k) for k in ("reward", "special", "bad")}
        self._bags: dict[str, list[Effect]] = {}
        self.current = 0          # whose turn it is
        self.answering = 0        # who is answering now
        self.tried: set[int] = set()
        self.tile: Tile | None = None
        self.again = False
        self._history: list[tuple] = []
        self.missed: list[Tile] = []        # answered wrong by somebody, for the review
        self.boxes: list[Effect] = []       # behind the three mystery boxes
        self._final_choices = [(q, pic) for q in folder.questions() if q.use for pic in q.pictures]
        if saved is not None:
            self._restore(saved)

    # -- board
    def _deal(self, folder: GameFolder) -> list[Tile]:
        """Choose folders and pictures at random, so that every new game is different."""
        questions = [q for q in folder.questions() if q.use and q.pictures]
        if self.jeopardy:
            categories: dict[str, list[tuple[QuestionFolder, Picture]]] = {}
            for q in questions:
                categories.setdefault(q.heading, []).extend((q, p) for p in q.pictures)
            groups = list(categories.items())
            if self.settings.fixed_order:
                groups = groups[:CATEGORIES]
            else:
                for _, cards in groups:
                    self.rng.shuffle(cards)
            if len(groups) > CATEGORIES:
                groups = [groups[i] for i in sorted(self.rng.sample(range(len(groups)), CATEGORIES))]
            self.categories = [name for name, _ in groups]
            cells = [self._cells(cards) for _, cards in groups]
            rows = sorted({points for c in cells for points in c})
            return [self._tile(str(points), *cells[c][points], points, c, rows.index(points))
                    for c in range(len(cells)) for points in sorted(cells[c])]

        if self.settings.fixed_order:
            cards = [(q, pic) for q in questions for pic in q.pictures]
        else:
            # One picture from every folder, then a second one, and so on until the board is full.
            groups = [(q, self.rng.sample(q.pictures, len(q.pictures))) for q in questions]
            self.rng.shuffle(groups)
            longest = max((len(p) for _, p in groups), default=0)
            cards = [(q, pics[i]) for i in range(longest) for q, pics in groups if i < len(pics)]
        if not cards:
            return []
        letters = ALPHABETS.get(self.settings.board, "")
        limit = len(letters) if letters else MAX_NUMBERS
        count = min(self.settings.tiles or min(len(cards), limit if letters else AUTO_NUMBERS), limit)
        cards = [cards[i % len(cards)] for i in range(count)]
        if not self.settings.fixed_order:
            self.rng.shuffle(cards)
        labels = list(letters[:count]) if letters else [str(i + 1) for i in range(count)]
        tiles = [self._tile(label, q, pic) for label, (q, pic) in zip(labels, cards)]
        if self.settings.scramble:         # in a fixed order, A still has the first question
            self.rng.shuffle(tiles)
        return tiles

    @staticmethod
    def _tile(label: str, question: QuestionFolder, picture: Picture, value=0, column=0, row=0) -> Tile:
        return Tile(label, question.text, picture, value, question.sentence, question.sound, column, row)

    def _cells(self, cards: list[tuple[QuestionFolder, Picture]]) -> dict[int, tuple[QuestionFolder, Picture]]:
        """points -> question and picture for one category.  They are in random order already,
        so of several with the same points a random one is used."""
        cells: dict[int, tuple[QuestionFolder, Picture]] = {}
        for card in cards:
            if card[1].points:
                cells.setdefault(card[1].points, card)
        # A category without any points can still be played.
        return cells or dict(zip(JEOPARDY_POINTS, cards))

    # -- continue later
    def state(self) -> dict:
        """The game as it stands on the board, ready for json."""
        return {"board": "jeopardy" if self.jeopardy else "other", "categories": self.categories,
                "current": self.current, "teams": [asdict(t) for t in self.teams],
                "missed": [self.tiles.index(t) for t in self.missed],
                "tiles": [{"label": t.label, "picture": t.picture.key, "value": t.value,
                           "column": t.column, "row": t.row, "used": t.used} for t in self.tiles]}

    def _restore(self, saved: dict) -> None:
        found = {pic.key: (q, pic) for q in self.folder.questions() for pic in q.pictures}
        try:
            self.categories = [str(c) for c in saved["categories"]]
            self.teams = [Team(str(t["name"]), int(t["score"]), int(t["skip"])) for t in saved["teams"]]
            self.current = self.answering = int(saved["current"])
            tiles: list[Tile | None] = []
            for t in saved["tiles"]:
                question, picture = found.get(t["picture"], (None, None))
                if question is None:        # the picture was removed in the meantime
                    tiles.append(None)
                    continue
                tile = self._tile(str(t["label"]), question, picture, int(t["value"]), int(t["column"]), int(t["row"]))
                tile.used = t["used"] is True
                tiles.append(tile)
            self.missed = [tiles[i] for i in saved["missed"] if tiles[i]]
        except (KeyError, TypeError, IndexError, AttributeError) as err:
            raise ValueError("The saved game cannot be read") from err
        self.tiles = [t for t in tiles if t]
        teams_fit = len(self.teams) in range(2, 7) and self.current in range(len(self.teams))
        columns_fit = all(t.column in range(len(self.categories)) for t in self.tiles)
        if self.finished or (self.jeopardy and not (teams_fit and columns_fit)) or (not self.jeopardy and self.teams):
            raise ValueError("There is nothing left to play")

    @property
    def finished(self) -> bool:
        return all(t.used for t in self.tiles)

    @property
    def unit(self) -> int:
        """Makes small numbers fit the board: "Bomb 3" costs 300 when the tiles start at 200."""
        lowest = min((t.value for t in self.tiles), default=1)
        return 10 ** (len(str(max(lowest, 1))) - 1)

    def ranking(self) -> list[Team]:
        return sorted(self.teams, key=lambda t: -t.score)

    # -- undo
    def _remember(self) -> None:
        self._history.append(([replace(t) for t in self.teams], self.current, [t.used for t in self.tiles],
                              list(self.missed)))
        del self._history[:-50]

    @property
    def can_undo(self) -> bool:
        return bool(self._history)

    def undo(self) -> None:
        """Back to the board as it was before the last question or score change."""
        if self._history:
            self.teams, self.current, used, self.missed = self._history.pop()
            for tile, u in zip(self.tiles, used):
                tile.used = u
            self.tile, self.again, self.answering = None, False, self.current

    # -- a turn
    def open(self, tile: Tile) -> None:
        self._remember()
        self.tile, self.tried, self.again = tile, set(), False
        self.answering = self.current

    def cancel(self) -> None:
        """Close the question; the tile stays on the board."""
        self.undo()

    def add(self, team: int, points: int) -> None:
        self.teams[team].score += points

    def adjust(self, team: int, points: int) -> None:
        """The teacher's + and - buttons."""
        if self.tile is None:
            self._remember()
        self.add(team, points)

    def wrong(self) -> bool:
        """Returns True when another team may try the same question (Jeopardy)."""
        self.tried.add(self.answering)
        if self.tile not in self.missed:
            self.missed.append(self.tile)
        if not self.jeopardy:
            return False
        if self.settings.wrong_loses:
            self.add(self.answering, -self.tile.value)
        for step in range(1, len(self.teams)):
            nxt = (self.answering + step) % len(self.teams)
            if nxt not in self.tried:
                self.answering = nxt
                return True
        return False

    def end_turn(self) -> None:
        if self.tile is not None:
            self.tile.used = True
            self.tile = None
        if self.again:
            self.current = self.answering
        elif self.teams:
            for _ in range(2 * len(self.teams)):
                self.current = (self.current + 1) % len(self.teams)
                if not self.teams[self.current].skip:
                    break
                self.teams[self.current].skip -= 1
        self.again = False
        self.answering = self.current

    # -- final round
    def final_question(self) -> Tile | None:
        """A picture that was not on the board, with the highest points there are."""
        used = {t.picture.path for t in self.tiles}
        choices = [c for c in self._final_choices if c[1].path not in used] or self._final_choices
        if not choices:
            return None
        top = max(pic.points for _, pic in choices)
        best = [c for c in choices if c[1].points == top]
        question, picture = best[0] if self.settings.fixed_order else self.rng.choice(best)
        return self._tile(tr("Final"), question, picture)

    def most_bet(self, team: int) -> int:
        """A team can bet all its points.  A team that is behind can still bet the best tile."""
        return max(self.teams[team].score, max((t.value for t in self.tiles), default=0))

    def finish_final(self, bets: list[int], right: list[bool]) -> None:
        self._remember()
        for i, (bet, ok) in enumerate(zip(bets, right)):
            bet = min(max(bet, 0), self.most_bet(i))
            self.add(i, bet if ok else -bet)

    # -- rewards and effects
    def _draw(self, kind: str) -> Effect:
        """Pictures come up in random order without repeats until all were shown."""
        if not self.effects[kind]:
            return Effect(kind, None, "", {"reward": "gain", "special": "auto", "bad": "lose"}[kind], None)
        bag = self._bags.setdefault(kind, [])
        if not bag:
            bag.extend(self.effects[kind])
            self.rng.shuffle(bag)
        return bag.pop()

    def correct(self) -> Outcome | None:
        """A correct answer.  In Jeopardy it always earns the points of the tile.

        None when the game goes straight back to the board.
        """
        if self.jeopardy:
            self.add(self.answering, self.tile.value)
        if self.settings.after_correct == "board":
            return None
        if self.settings.after_correct == "boxes":
            return self.resolve(Effect("special", None, "", "mystery", None))
        return self._outcome()

    def _fill_boxes(self) -> None:
        """One reward, one special effect and one bad effect, in any order.

        A kind that is switched off or has no pictures is replaced by another one.
        """
        chances = {"reward": self.settings.chance_reward, "special": self.settings.chance_special,
                   "bad": self.settings.chance_bad}
        kinds = [k for k in chances if chances[k] > 0 and self.effects[k]] or ["reward"]
        self.boxes = []
        for kind in kinds + [self.rng.choice(kinds) for _ in range(3 - len(kinds))]:
            effect = self._draw(kind)
            if effect.action == "mystery" and any(e.action != "mystery" for e in self.effects[kind]):
                effect = self._draw(kind)
                while effect.action == "mystery":
                    effect = self._draw(kind)
            self.boxes.append(effect)
        self.rng.shuffle(self.boxes)

    def open_box(self, index: int) -> Outcome:
        effect = self.boxes[index]
        if effect.action == "mystery":       # no box inside a box
            effect = replace(effect, action="auto")
        return self.resolve(effect, mystery=False)

    def _outcome(self) -> Outcome:
        s = self.settings
        weights = {"reward": s.chance_reward, "special": s.chance_special, "bad": s.chance_bad}
        kinds = [k for k in weights if weights[k] > 0 and self.effects[k]] or ["reward"]
        effect = self._draw(self.rng.choices(kinds, [weights[k] or 1 for k in kinds])[0])
        return self.resolve(effect)

    def resolve(self, effect: Effect, mystery: bool = True) -> Outcome:
        """Work out an effect.  In Jeopardy it changes the scores, unless a team must be chosen first."""
        action = effect.action
        possible = sorted(set(SPECIAL_ACTIONS) - {"auto"})
        if not mystery:
            possible.remove("mystery")
        if self.jeopardy and self.teams[self.answering].score <= 0:
            possible.remove("double")
        if action == "auto" or (effect.kind == "special" and action not in possible):
            action = self.rng.choice(possible)
        top = self.settings.max_points
        if self.jeopardy:
            top = max(top, 1)
        number = effect.amount or (top if action == "battle" else self.rng.randint(min(1, top), top))
        effect = replace(effect, action=action)
        if action == "mystery":
            self._fill_boxes()
        if not self.jeopardy:
            return Outcome(effect, number, describe(action, number), [], done=action != "mystery")

        amount = number * self.unit
        me, team = self.answering, self.teams[self.answering]
        others = [i for i in range(len(self.teams)) if i != me]
        name, pts, choices = team.name, points(amount), []
        if action == "gain":            # the points of the tile were given already
            amount = self.tile.value
            text = tr("{name} gets {points}!", name=name, points=points(amount))
        elif action == "everyone":
            for i in range(len(self.teams)):
                self.add(i, amount)
            text = tr("Every team gets {points}!", points=pts)
        elif action == "again":
            self.add(me, amount)
            self.again = True
            text = tr("{name} gets {points} more and another turn!", name=name, points=pts)
        elif action == "double":
            self.add(me, team.score)
            text = tr("{name}'s points are doubled!", name=name)
        elif action == "mystery":
            text = tr("{name}, pick a mystery box!", name=name)
        elif action == "swap":
            text, choices = tr("{name} swaps points with which team?", name=name), others
        elif action == "steal":
            text, choices = tr("{name} steals {points}. From which team?", name=name, points=pts), others
        elif action == "blast":
            text, choices = tr("{name} takes {points} off a team. Which team?", name=name, points=pts), others
        elif action == "battle":
            text = tr("Battle! Rock, paper, scissors against another team. Who won {points}?", points=pts)
            choices = list(range(len(self.teams)))
        elif action == "all_lose":
            for i in range(len(self.teams)):
                self.add(i, -amount)
            text = tr("Oh no! All teams lose {points}!", points=pts)
        elif action == "half":
            if team.score > 0:
                self.add(me, -(team.score - team.score // 2))
            text = tr("Oh no! {name} loses half the points!", name=name)
        elif action == "zero":
            if team.score > 0:
                self.add(me, -team.score)
            text = tr("Oh no! {name} loses all points!", name=name)
        elif action == "skip":
            team.skip += 1
            text = tr("Oh no! {name} misses the next turn!", name=name)
        else:
            self.add(me, -amount)
            text = tr("Oh no! {name} loses {points}!", name=name, points=pts)
        return Outcome(effect, amount, text, choices, done=not choices and action != "mystery")

    def choose(self, outcome: Outcome, target: int) -> None:
        """Finish an effect that needed a team."""
        if outcome.done or target not in outcome.choices:
            return
        me, them = self.teams[self.answering], self.teams[target]
        action = outcome.effect.action
        pts = points(outcome.amount)
        if action == "swap":
            me.score, them.score = them.score, me.score
            outcome.text = tr("{name} and {other} swapped points!", name=me.name, other=them.name)
        elif action == "steal":
            self.add(target, -outcome.amount)
            self.add(self.answering, outcome.amount)
            outcome.text = tr("{name} stole {points} from {other}!", name=me.name, points=pts, other=them.name)
        elif action == "blast":
            self.add(target, -outcome.amount)
            outcome.text = tr("{name} loses {points}!", name=them.name, points=pts)
        elif action == "battle":
            self.add(target, outcome.amount)
            outcome.text = tr("{name} wins the battle and gets {points}!", name=them.name, points=pts)
        outcome.done, outcome.choices = True, []


class StudentPicker:
    """Picks names at random.  Nobody is picked twice before everybody had a turn."""

    def __init__(self, names: list[str], rng: random.Random | None = None):
        self.names = list(dict.fromkeys(n.strip() for n in names if n.strip()))
        self.rng = rng or random.Random()
        self.waiting = list(self.names)

    def wheel(self) -> list[str]:
        """The names that can come up now."""
        if not self.waiting:
            self.waiting = list(self.names)
        return list(self.waiting)

    def pick(self) -> str:
        name = self.rng.choice(self.wheel())
        self.waiting.remove(name)
        return name
