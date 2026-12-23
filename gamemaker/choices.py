"""Multiple choice: a text file with the name of a picture, such as tiger.txt for tiger.png.  No GUI code in here.

Each line is a choice, and a star marks the right one:

    a lion
    *a tiger
    a zebra

Without a star, the line that is the same as the answer of the picture is right.
"""

from __future__ import annotations

import codecs
import random
import re
import string
import unicodedata
from dataclasses import dataclass
from pathlib import Path

CHOICE_EXT = ".txt"
MAX_SHOWN = 6            # of more choices, every game shows some of the wrong ones
MAX_OTHERS = 4           # of choices that come from the other pictures
MAX_BYTES = 64 * 1024


@dataclass
class Choice:
    text: str
    right: bool = False


def _decode(data: bytes) -> str:
    """Notepad has saved text in several ways over the years, on a Korean Windows also in its own Korean one."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", errors="replace")
    for encoding in ("utf-8-sig", "cp949"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            pass
    return data.decode("cp1252", errors="replace")


def _same(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).casefold().split()).rstrip(".!?")


def _without_labels(lines: list[str]) -> list[str]:
    """'A. lion', 'B. tiger' -> 'lion', 'tiger', because the game writes its own letters.

    Only when all lines are labelled in order, so that '3. March' alone stays as it is.
    """
    found = [re.fullmatch(r"(\w{1,2})[.)]\s*(.+)", line) for line in lines]
    if len(lines) > 1 and all(found):
        labels = [m[1].upper() for m in found]
        if labels in (list(string.ascii_uppercase[:len(lines)]), [str(i + 1) for i in range(len(lines))]):
            return [m[2] for m in found]
    return lines


def parse_choices(text: str, answer: str = "") -> list[Choice]:
    """The choices in a text, or an empty list when there are not at least two."""
    lines = [line.strip() for line in text.replace("\0", "").splitlines()]
    lines = [line for line in lines if line.strip("* ")]
    right = [line.startswith("*") for line in lines]
    texts = _without_labels([" ".join(line.lstrip("* ").split()) for line in lines])
    choices: dict[str, Choice] = {}
    for words, star in zip(texts, right):
        choice = choices.setdefault(unicodedata.normalize("NFC", words).casefold(), Choice(words))
        choice.right = choice.right or star
    out = list(choices.values())
    if not any(c.right for c in out) and answer:
        def bare(words):
            return re.sub(r"^(a|an|the) ", "", _same(words))
        match = next((c for c in out if _same(c.text) == _same(answer)), None) \
            or next((c for c in out if bare(c.text) == bare(answer)), None)
        if match:
            match.right = True
    return out if len(out) > 1 else []


def read_choices(file: Path | None, answer: str = "") -> list[Choice]:
    if file is None:
        return []
    try:
        with open(file, "rb") as stream:
            return parse_choices(_decode(stream.read(MAX_BYTES)), answer)
    except OSError:
        return []


def write_choices(file: Path, choices: list[Choice]) -> None:
    text = "".join(("*" if c.right else "") + c.text + "\r\n" for c in choices)
    file.write_bytes(text.encode("utf-8-sig"))       # old versions of Notepad need the mark at the start


def choices_from(answers: list[str], answer: str) -> list[Choice]:
    """The answer of a picture with those of the other pictures, or an empty list when there is no other answer."""
    different = {_same(a): a for a in reversed(answers) if _same(a)}
    out = [Choice(a, key == _same(answer)) for key, a in different.items()]
    return out if len(out) > 1 and _same(answer) else []


def pick_choices(choices: list[Choice], rng: random.Random, most: int = MAX_SHOWN) -> list[Choice]:
    """In random order, and not more than fit on the screen.  A right one is always there."""
    right, wrong = [c for c in choices if c.right], [c for c in choices if not c.right]
    right = rng.sample(right, min(len(right), most - bool(wrong)))
    out = right + rng.sample(wrong, min(len(wrong), most - len(right)))
    rng.shuffle(out)
    return out
