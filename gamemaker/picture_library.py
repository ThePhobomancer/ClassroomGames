"""Pictures to choose from for every game: the teacher's own, those in the games, and emojis.

The own ones are ordinary files in the folder 'Picture library' beside the games, with recordings of the same name
beside them.  The emojis are inside the program.  Removed ones are only remembered in config.json, so they can come back.
"""

from __future__ import annotations

import gzip
import json
import re
import shutil
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .library import Library, answer_text, fold, free_path, is_media, is_sound, natural_key, safe_name, sound_for

EMOJI_FILE = Path(__file__).resolve().parent / "emojis" / "emojis.json.gz"
EMOJI_SIZE = 512
MINE, GAMES, EMOJIS = "mine", "games", "emojis"
GROUPS = {"animals": "Animals", "feelings": "Feelings", "body parts": "Body parts", "colours": "Colours",
          "shapes": "Shapes", "food": "Food", "simple objects": "Things"}


@dataclass(eq=False)
class Entry:
    name: str
    where: str                       # MINE, GAMES or EMOJIS
    path: Path | None = None
    sound: Path | None = None
    emoji: str = ""                  # its name in the emoji file
    svg: str = ""
    group: str = ""                  # of an emoji, see GROUPS
    names: list[str] = field(default_factory=list)      # from the best one to the loosest
    tags: list[str] = field(default_factory=list)       # only for searching


def plain(text: str) -> str:
    """'The Cats!' -> 'cats'"""
    words = re.sub(r"[^\w\s'&+-]", " ", fold(text).replace("’", "'").replace("_", " ").replace("-", " ")).split()
    while len(words) > 1 and words[0] in ("a", "an", "the", "to", "some"):
        words = words[1:]
    return " ".join(words)


def _singular(text: str) -> str:
    for end, new in (("buses", "bus"), ("ies", "y"), ("oes", "o"), ("ches", "ch"), ("shes", "sh"), ("sses", "ss"), ("xes", "x"), ("s", "")):
        if text.endswith(end) and (len(text) > len(end) + 2 or text == end) and not text.endswith(("ss", "us", "is")):
            return text[:-len(end)] + new
    return text


@lru_cache(1)
def _all_emojis() -> tuple[Entry, ...]:
    try:
        data = json.loads(gzip.decompress(EMOJI_FILE.read_bytes()))
    except (OSError, ValueError, EOFError):
        return ()
    return tuple(Entry(e["name"], EMOJIS, emoji=e["id"], svg=e["svg"], group=e["group"],
                       names=[e["name"], e["ko"], *e["also"]],
                       tags=e["tags"]) for e in data)


class PictureLibrary:
    def __init__(self, library: Library):
        self.library = library
        self.folder = library.pictures_folder
        self.refresh()

    def refresh(self) -> None:
        self.entries = self._mine() + (self._from_games() if self.library.use_games else []) + (
            [e for e in _all_emojis() if e.emoji not in self.library.removed_emojis] if self.library.use_emojis else [])
        self._index: dict[str, list[tuple[int, int, Entry]]] = {}
        for i, e in enumerate(self.entries):
            base = {MINE: 0, GAMES: 10, EMOJIS: 20}[e.where]
            for n, name in enumerate(e.names):
                for loose, key in enumerate(dict.fromkeys((plain(name), _singular(plain(name))))):
                    if key:
                        self._index.setdefault(key, []).append((base + min(n, 2) * 2 + loose, i, e))

    def _mine(self) -> list[Entry]:
        if not self.folder.is_dir():
            return []
        files = sorted((p for p in self.folder.rglob("*") if is_media(p)), key=lambda p: natural_key(p.name))
        return [Entry(p.stem, MINE, p, sound_for(p), names=[p.stem, answer_text(p.stem)]) for p in files]

    def _from_games(self) -> list[Entry]:
        out, seen = [], set()
        for game in self.library.games():
            try:
                for q in game.questions():
                    for pic in q.pictures:
                        if not pic.path:
                            continue
                        name = pic.answer or pic.solution
                        size = pic.path.stat().st_size
                        if name and (plain(name), size) not in seen:      # the same one in another game
                            seen.add((plain(name), size))
                            out.append(Entry(name, GAMES, pic.path, pic.sound, names=[name, answer_text(pic.path.stem)]))
            except OSError:
                continue
        return out

    # -- finding
    def find(self, word: str, group: str = "") -> Entry | None:
        """The picture for a word: an own one, then one from a game, then an emoji.

        "orange" is a fruit and a colour: of emojis that fit as well, the one in the group is taken.
        """
        key = plain(word)
        found = self._index.get(key) or self._index.get(_singular(key)) or []
        if key.isdecimal():                # "4" is an answer, and not the emoji of a key
            found = [f for f in found if not f[2].emoji]
        return min(found, key=lambda f: (f[0], f[2].group != group, f[1]))[2] if found else None

    def search(self, text: str, group: str = "") -> list[Entry]:
        """For browsing.  The best ones come first, and every part of the text must be somewhere."""
        key = plain(text)
        entries = [e for e in self.entries if not group or e.group == group]
        if not key:
            return entries
        out = []
        for i, e in enumerate(entries):
            names, tags = [plain(n) for n in e.names], [plain(t) for t in e.tags]
            if key in names or _singular(key) in names:
                rank = 0
            elif any(n.startswith(key) or f" {key}" in n for n in names):
                rank = 1
            elif key in tags:
                rank = 2
            elif all(any(part in n for n in names + tags) for part in key.split()):
                rank = 3
            else:
                continue
            out.append((rank, i, e))
        return [e for _, _, e in sorted(out, key=lambda f: f[:2])]

    # -- changes
    def add(self, files) -> int:
        """Copy pictures, with the recordings of the same name, into the own ones."""
        count = 0
        self.folder.mkdir(parents=True, exist_ok=True)
        files = [Path(f) for f in files]
        files = [g for f in files for g in (sorted(f.rglob("*")) if f.is_dir() else [f])]
        for f in files:
            if is_media(f) and self.folder not in f.parents:
                target = free_path(self.folder, f.name)
                shutil.copy2(f, target)
                if sound_for(f):
                    shutil.copy2(sound_for(f), target.with_suffix(sound_for(f).suffix.lower()))
                count += 1
        for f in files:                      # a recording for a picture that is here already
            owner = next((e for e in self._mine() if fold(e.path.stem) == fold(f.stem)), None) if is_sound(f) else None
            if owner and not owner.sound:
                shutil.copy2(f, owner.path.with_suffix(f.suffix.lower()))
                count += 1
        self.refresh()
        return count

    def removed(self) -> int:
        """How many emojis can come back."""
        return sum(e.emoji in self.library.removed_emojis for e in _all_emojis())

    def remove_emojis(self, entries: list[Entry]) -> None:
        self.library.removed_emojis |= {e.emoji for e in entries if e.emoji}
        self.library.save()
        self.refresh()

    def restore_emojis(self) -> None:
        self.library.removed_emojis = set()
        self.library.save()
        self.refresh()

    def show(self, emojis: bool, games: bool) -> None:
        self.library.use_emojis, self.library.use_games = emojis, games
        self.library.save()
        self.refresh()


def emoji_image(entry: Entry, size: int = EMOJI_SIZE):
    from PySide6.QtCore import QByteArray, Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" ' \
          f'viewBox="0 0 32 32">{entry.svg}</svg>'
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    return image


def as_file(entry: Entry, folder: Path, name: str = "") -> Path:
    """A picture to copy into a game.  Emojis become a file in 'folder', and get a name that people can read.

    A picture that goes along with a recording is put there too, so that both have the same name.
    """
    name = safe_name(name or entry.name)
    if entry.path and not entry.sound:
        return entry.path
    target = free_path(folder, name + (entry.path.suffix.lower() if entry.path else ".png"))
    if entry.path:
        shutil.copy2(entry.path, target)
        shutil.copy2(entry.sound, target.with_suffix(entry.sound.suffix.lower()))
    elif not emoji_image(entry).save(str(target), "PNG"):
        raise OSError(str(target))
    return target
