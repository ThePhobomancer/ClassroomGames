"""The rules of a running game.  No GUI code in here.

Only Jeopardy has teams and scores.  Letter and number games show the same
rewards and effects, but the teacher keeps the score.
"""

from __future__ import annotations

import random
import string
from dataclasses import dataclass, replace

from .library import JEOPARDY_POINTS, SPECIAL_ACTIONS, Effect, GameFolder, Picture

MAX_LETTERS, MAX_NUMBERS = 26, 60
AUTO_NUMBERS = 30
CATEGORIES = 6


@dataclass
class Tile:
    label: str
    question: str
    picture: Picture
    value: int = 0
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
    return f"{n} point" + ("" if n == 1 else "s")


def describe(action: str, n: int) -> str:
    """The instruction for a game in which the teacher keeps the score."""
    some = points(n) if n else "points"
    return {
        "gain": f"{points(n)}!" if n else "",
        "swap": "Swap points with another team!",
        "steal": f"Steal {some} from another team!",
        "blast": f"Take {some} off another team!",
        "battle": "Battle! Rock, paper, scissors against another team. " + (f"The winner gets {some}!" if n else ""),
        "double": "Double your points!",
        "everyone": f"Every team gets {some}!",
        "again": (f"{points(n)} and another turn!" if n else "Have another turn!"),
        "mystery": "Pick a mystery box!",
        "lose": f"Oh no! Lose {some}!",
        "all_lose": f"Oh no! All teams lose {some}!",
        "half": "Oh no! Lose half your points!",
        "zero": "Oh no! Lose all your points!",
        "skip": "Oh no! Miss your next turn!",
    }[action]


class Game:
    def __init__(self, folder: GameFolder, seed=None):
        self.rng = random.Random(seed)
        self.settings = folder.settings
        self.jeopardy = self.settings.board == "jeopardy"
        self.teams = [Team(n) for n in self.settings.teams] if self.jeopardy else []
        self.categories: list[str] = []
        self.tiles = self._deal(folder)
        self.effects = {k: folder.effects(k) for k in ("reward", "special", "bad")}
        self._bags: dict[str, list[Effect]] = {}
        self.current = 0          # whose turn it is
        self.answering = 0        # who is answering now
        self.tried: set[int] = set()
        self.tile: Tile | None = None
        self.again = False
        self._history: list[tuple] = []

    # -- board
    def _deal(self, folder: GameFolder) -> list[Tile]:
        """Choose folders and pictures at random, so that every new game is different."""
        groups = [(q.text, list(q.pictures)) for q in folder.questions() if q.use and q.pictures]
        for _, pictures in groups:
            self.rng.shuffle(pictures)
        if self.jeopardy:
            if len(groups) > CATEGORIES:
                groups = [groups[i] for i in sorted(self.rng.sample(range(len(groups)), CATEGORIES))]
            self.categories = [text for text, _ in groups]
            cells = [self._cells(pictures) for _, pictures in groups]
            rows = sorted({points for c in cells for points in c})
            return [Tile(str(points), groups[c][0], cells[c][points], points, c, rows.index(points))
                    for c in range(len(cells)) for points in sorted(cells[c])]

        # One picture from every folder, then a second one, and so on until the board is full.
        self.rng.shuffle(groups)
        longest = max((len(p) for _, p in groups), default=0)
        cards = [(text, pics[i]) for i in range(longest) for text, pics in groups if i < len(pics)]
        if not cards:
            return []
        letters = self.settings.board == "letters"
        limit = MAX_LETTERS if letters else MAX_NUMBERS
        count = min(self.settings.tiles or min(len(cards), limit if letters else AUTO_NUMBERS), limit)
        cards = [cards[i % len(cards)] for i in range(count)]
        self.rng.shuffle(cards)
        labels = list(string.ascii_uppercase[:count]) if letters else [str(i + 1) for i in range(count)]
        if self.settings.scramble:
            self.rng.shuffle(labels)
        return [Tile(label, text, pic) for label, (text, pic) in zip(labels, cards)]

    def _cells(self, pictures: list[Picture]) -> dict[int, Picture]:
        """points -> picture for one category.  Pictures are in random order already,
        so of several with the same points a random one is used."""
        cells: dict[int, Picture] = {}
        for pic in pictures:
            if pic.points:
                cells.setdefault(pic.points, pic)
        # A category without any points folder can still be played.
        return cells or dict(zip(JEOPARDY_POINTS, pictures))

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
        self._history.append(([replace(t) for t in self.teams], self.current, [t.used for t in self.tiles]))
        del self._history[:-50]

    @property
    def can_undo(self) -> bool:
        return bool(self._history)

    def undo(self) -> None:
        """Back to the board as it was before the last question or score change."""
        if self._history:
            self.teams, self.current, used = self._history.pop()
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

    def correct(self) -> Outcome:
        """A correct answer.  In Jeopardy it always earns the points of the tile."""
        if self.jeopardy:
            self.add(self.answering, self.tile.value)
        return self._outcome(mystery=True)

    def open_mystery(self) -> Outcome:
        return self._outcome(mystery=False)

    def _outcome(self, mystery: bool) -> Outcome:
        s = self.settings
        weights = {"reward": s.chance_reward, "special": s.chance_special, "bad": s.chance_bad}
        kinds = [k for k in weights if weights[k] > 0 and self.effects[k]] or ["reward"]
        effect = self._draw(self.rng.choices(kinds, [weights[k] or 1 for k in kinds])[0])
        return self.resolve(effect, mystery)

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
        if not self.jeopardy:
            return Outcome(effect, number, describe(action, number), [], done=action != "mystery")

        amount = number * self.unit
        me, team = self.answering, self.teams[self.answering]
        others = [i for i in range(len(self.teams)) if i != me]
        name, pts, choices = team.name, points(amount), []
        if action == "gain":            # the points of the tile were given already
            amount = self.tile.value
            text = f"{name} gets {points(amount)}!"
        elif action == "everyone":
            for i in range(len(self.teams)):
                self.add(i, amount)
            text = f"Every team gets {pts}!"
        elif action == "again":
            self.add(me, amount)
            self.again = True
            text = f"{name} gets {pts} more and another turn!"
        elif action == "double":
            self.add(me, team.score)
            text = f"{name}'s points are doubled!"
        elif action == "mystery":
            text = f"{name}, pick a mystery box!"
        elif action == "swap":
            text, choices = f"{name} swaps points with which team?", others
        elif action == "steal":
            text, choices = f"{name} steals {pts}. From which team?", others
        elif action == "blast":
            text, choices = f"{name} takes {pts} off a team. Which team?", others
        elif action == "battle":
            text = f"Battle! Rock, paper, scissors against another team. Who won {pts}?"
            choices = list(range(len(self.teams)))
        elif action == "all_lose":
            for i in range(len(self.teams)):
                self.add(i, -amount)
            text = f"Oh no! All teams lose {pts}!"
        elif action == "half":
            if team.score > 0:
                self.add(me, -(team.score - team.score // 2))
            text = f"Oh no! {name} loses half the points!"
        elif action == "zero":
            if team.score > 0:
                self.add(me, -team.score)
            text = f"Oh no! {name} loses all points!"
        elif action == "skip":
            team.skip += 1
            text = f"Oh no! {name} misses the next turn!"
        else:
            self.add(me, -amount)
            text = f"Oh no! {name} loses {pts}!"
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
            outcome.text = f"{me.name} and {them.name} swapped points!"
        elif action == "steal":
            self.add(target, -outcome.amount)
            self.add(self.answering, outcome.amount)
            outcome.text = f"{me.name} stole {pts} from {them.name}!"
        elif action == "blast":
            self.add(target, -outcome.amount)
            outcome.text = f"{them.name} loses {pts}!"
        elif action == "battle":
            self.add(target, outcome.amount)
            outcome.text = f"{them.name} wins the battle and gets {pts}!"
        outcome.done, outcome.choices = True, []
