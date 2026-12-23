"""Reading and writing questions.txt, the text file with the questions of a game.  No GUI code in here.

    # A note: the program does not read this line.
    Question: What animal is this?
    Sentence: It is ___.
    tiger.png = a tiger
    lion.png = a lion

    Question: Where is the cat?
    Picture: cat1.png
    * in the box
    - on the box
    - under the box

    Question: What is the capital of France?
    Answer: Paris

A question does not need a picture.  Choices, 'Sound' and 'Answer' belong to the picture above them, or to all pictures of the question when they come
before the first one.  For Jeopardy, 'Points' counts for the pictures below it, and 'Category' for the questions
below it.  Empty lines have no meaning.

A line that makes no sense is reported with its number, and is still there when the program writes the file again.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

from .choices import Choice, parse_choices
from .i18n import tr
from .library import IMAGE_EXTS, VIDEO_EXTS, points_of

_WORDS = {
    "question": {"question", "질문", "문제"},
    "category": {"category", "분류", "카테고리"},
    "sentence": {"sentence", "문장"},
    "picture": {"picture", "image", "video", "그림", "사진", "동영상"},
    "answer": {"answer", "정답", "답"},
    "points": {"points", "point", "점수"},
    "sound": {"sound", "recording", "audio", "소리", "녹음"},
    "choices": {"choices", "보기"},
    "use": {"use", "사용"},
}
_KEYS = {word: key for key, words in _WORDS.items() for word in words}
_NO = {"no", "off", "false", "아니요", "아니오"}
_CHOICE = re.compile(r"([*\-–—•])\s*(.*)")
_KEY = re.compile(r"([^\W\d_]+)\s*[:：]\s*(.*)")
OTHER_ANSWERS = "other answers"


@dataclass(eq=False)
class Item:
    """One picture of a question."""
    name: str
    answer: str | None = None      # None: the one of the question, if that has one
    points: int = 0
    sound: str = ""
    choices: list[str] = field(default_factory=list)      # as written, with a star in front of the right ones
    unread: list[str] = field(default_factory=list)       # lines that make no sense, and notes
    line: int = 0


@dataclass(eq=False)
class Block:
    """One question with its pictures."""
    text: str
    category: str = ""
    sentence: str = ""
    sound: str = ""
    answer: str = ""
    use: bool = True
    other_answers: bool = False    # choices from the answers of the other pictures
    choices: list[str] = field(default_factory=list)
    items: list[Item] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)        # above the question
    unread: list[str] = field(default_factory=list)
    points: int = 0                # of a question that has no pictures
    line: int = 0

    def answer_of(self, item: Item | None) -> str:
        return self.answer if item is None or item.answer is None else item.answer

    def choices_of(self, item: Item | None) -> list[Choice]:
        """Without a picture: those of the question itself."""
        return parse_choices("\n".join(item and item.choices or self.choices), self.answer_of(item))


@dataclass
class Document:
    blocks: list[Block] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)        # below the last question
    problems: list[str] = field(default_factory=list)
    problem_lines: list[int] = field(default_factory=list)      # where each one is


def _is_media_name(name: str) -> bool:
    return bool(re.search(r"\.\w+$", name)) and "." + name.rsplit(".", 1)[1].lower() in IMAGE_EXTS | VIDEO_EXTS


def _split(line: str) -> tuple[str, str | None]:
    """'tiger.png = a tiger' -> ('tiger.png', 'a tiger').  Both sides may have a '=' of their own."""
    parts = line.split("=")
    at = next((i for i in range(1, len(parts)) if _is_media_name("=".join(parts[:i]).strip())), 1)
    name = "=".join(parts[:at]).strip().strip('"“”').strip()
    return name, "=".join(parts[at:]).strip() if len(parts) > at else None


def parse(text: str) -> Document:
    doc = Document()
    block: Block | None = None
    item: Item | None = None
    category, points, points_used = "", 0, True
    notes: list[str] = []

    def problem(number: int, message: str) -> None:
        doc.problems.append(tr("Line {n}", n=number) + ": " + message)
        doc.problem_lines.append(number)

    def finish() -> None:
        """'Points' may also come after the only picture of a question."""
        if block and points and not points_used:
            for one in block.items or [block]:
                one.points = one.points or points

    gap = False            # an empty line just before
    for number, raw in enumerate(text.replace("\0", "").splitlines(), 1):
        line = " ".join(raw.split())
        after_gap, gap = gap, not line
        if not line:
            continue
        if line.startswith("#"):
            notes.append(raw.rstrip())
            continue
        choice, key = _CHOICE.fullmatch(line), _KEY.fullmatch(line)
        word = _KEYS.get(key[1].casefold()) if key else None
        value = key[2] if key else ""
        name, answer = _split(line)

        if word == "question":
            finish()
            points, points_used = 0, True
            block, item = Block(value, category, notes=notes, line=number), None
            doc.blocks.append(block)
            notes = []
            if not value:
                problem(number, tr("Write the question after “Question:”."))
            continue
        if word == "category":
            if block and (after_gap or block.items or block.choices or block.answer):    # a heading for the next questions
                finish()
                block, item, points, points_used = None, None, 0, True
            category = value
            if block:
                block.category = value
            continue
        if block is None:
            problem(number, tr("Start with a line such as “Question: What is this?”"))
            notes.append(raw.rstrip())
            continue
        if notes:          # a note inside a question stays where it is
            (item or block).unread += notes
            notes = []
        owner = item or block
        if choice:
            if choice[2]:
                owner.choices.append(("*" if choice[1] == "*" else "") + choice[2].lstrip("* "))
        elif word == "picture" or (word is None and (answer is not None or _is_media_name(line))):
            if word == "picture":
                name, answer = _split(value)
            if name:
                item = Item(name, answer, points, line=number)
                block.items.append(item)
                points_used = True
            else:
                problem(number, tr("Write the name of a picture file here."))
        elif word == "sentence":
            block.sentence = value
        elif word == "answer":
            owner.answer = value
        elif word == "sound":
            owner.sound = value.strip('"“”')
        elif word == "use":
            block.use = value.casefold() not in _NO
        elif word == "choices":
            block.other_answers = bool(value) and value.casefold() not in _NO
        elif word == "points":
            points, points_used = points_of(value), False
            if not points and value.strip("0"):
                problem(number, tr("Points must be a number, such as 200."))
                owner.unread.append(raw.rstrip())
        else:
            close = difflib.get_close_matches(key[1].casefold(), _KEYS, 1, .7) if key else []
            problem(number, tr("“{word}” is not a word this file knows. Did you mean “{other}”?", word=key[1] + ":",
                               other=close[0].capitalize() + ":") if close else
                    tr("“{line}” is not clear. Write a picture as “tiger.png = a tiger”, and start a choice "
                       "with * or -.", line=line[:60]))
            owner.unread.append(raw.rstrip())
    finish()
    doc.notes = notes
    for block in doc.blocks:
        for owner in (block, *block.items):
            if not owner.choices:
                continue
            asked = [None] if not block.items else [i for i in block.items if not i.choices] if owner is block else [owner]
            if any(not any(c.right for c in block.choices_of(i)) for i in asked):
                problem(owner.line, tr("The choices need two lines or more, with a * in front of the right one."))
    return doc


def _picture_line(item: Item) -> str:
    if item.answer is None:
        return f"Picture: {item.name}"
    line = f"{item.name} = {item.answer}".rstrip()
    return line if not re.match(r"[#*\-–—•]", line) and not _KEY.match(line) else "Picture: " + line


def _choice_lines(choices: list[str]) -> list[str]:
    return ["* " + c[1:].strip() if c.startswith("*") else "- " + c for c in choices]


def write(doc: Document) -> str:
    out, category = [], ""
    for block in doc.blocks:
        out += block.notes + ([""] if block.notes and block is doc.blocks[0] else [])
        if block.category != category:
            category = block.category
            out += [f"Category: {category}".rstrip()]
        out.append(f"Question: {block.text}".rstrip())
        out += [] if block.use else ["Use: no"]
        out += [f"{word}: {value}" for word, value in (
            ("Sentence", block.sentence), ("Sound", block.sound), ("Answer", block.answer),
            ("Choices", OTHER_ANSWERS if block.other_answers else ""),
            ("Points", block.points if not block.items else "")) if value]
        out += _choice_lines(block.choices) + block.unread
        points = 0
        for item in block.items:
            if item.points != points:
                points = item.points
                out.append(f"Points: {points}")
            out.append(_picture_line(item))
            out += ([f"Sound: {item.sound}"] if item.sound else []) + _choice_lines(item.choices) + item.unread
        out.append("")
    return "\n".join(out + doc.notes).rstrip() + "\n"
