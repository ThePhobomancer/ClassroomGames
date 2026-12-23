"""Many questions at once, from a pasted word list or a saved spreadsheet.  No GUI code in here, and no internet."""

from __future__ import annotations

import csv
import io
import re
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from .choices import decode
from .i18n import tr
from .library import fold, is_media, points_of
from .picture_library import MINE, Entry, PictureLibrary, plain

MAX_ROWS = 2000
MAX_SHEET_BYTES = 40 * 1024 * 1024
SHEET_EXTS = {".xlsx", ".xlsm", ".csv", ".tsv", ".txt"}

_COLUMNS = {
    "question": {"question", "questions", "질문", "문제"},
    "answer": {"answer", "answers", "correct answer", "right answer", "word", "words", "정답", "답", "단어", "낱말"},
    "choices": {"choice", "choices", "option", "options", "wrong", "wrong answer", "wrong answers", "보기", "오답"},
    "picture": {"picture", "pictures", "image", "images", "video", "file", "그림", "사진", "이미지"},
    "category": {"category", "categories", "topic", "분류", "카테고리"},
    "points": {"points", "point", "score", "점수"},
    "sentence": {"sentence", "practice sentence", "문장"},
}
_NAMES = {name: column for column, names in _COLUMNS.items() for name in names}
_WITHOUT_NAMES = ("question", "answer", "choices", "picture")


class SheetError(Exception):
    """The message is shown to the teacher."""


@dataclass(eq=False)
class Row:
    """One picture of a question."""
    question: str
    answer: str
    word: str = ""                   # what to look for in the picture library; the answer when empty
    choices: list[str] = field(default_factory=list)      # as in questions.txt, with a star at the right one
    category: str = ""
    points: int = 0
    sentence: str = ""
    text_only: bool = False          # the spreadsheet has a column for pictures, and nothing in it here
    entry: Entry | None = None

    @property
    def looks_for(self) -> str:
        return self.word or self.answer


# ------------------------------------------------------------ a word list

def rows_from_words(text: str, question: str, sentence: str = "") -> list[Row]:
    """One word on each line.  'tiger = It is a tiger' looks for a tiger, and has the other part as the answer."""
    out, seen = [], set()
    lines = text.splitlines()
    if len([line for line in lines if line.strip()]) == 1:       # cat, dog, bird
        lines = re.split(r"[,;、，]", text)
    for line in lines:
        line = " ".join(re.sub(r"^\s*(?:[•*\-–]|\d+\s*[.)])\s+", "", line).split())
        word, _, answer = (part.strip() for part in re.split(r"(=)", line, maxsplit=1)) if "=" in line else (line, "", "")
        if word and (fold(word), fold(answer)) not in seen:
            seen.add((fold(word), fold(answer)))
            out.append(Row(" ".join(question.split()), answer or word, word if answer else "",
                           sentence=" ".join(sentence.split())))
    return out[:MAX_ROWS]


# ----------------------------------------------------------- a spreadsheet

def _xlsx(file: Path) -> list[list[str]]:
    """The first sheet of an Excel file, as text."""
    main = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    link = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"

    with zipfile.ZipFile(file) as z:
        def xml(name: str):
            if z.getinfo(name).file_size > MAX_SHEET_BYTES:
                raise SheetError(tr("This file is too large."))
            return ElementTree.fromstring(z.read(name))

        def text(node) -> str:         # without the reading aids of Japanese texts
            return "".join(t.text or "" for part in node if part.tag != main + "rPh"
                           for t in ([part] if part.tag == main + "t" else part.iter(main + "t")))
        shared = [text(si) for si in xml("xl/sharedStrings.xml").iter(main + "si")] \
            if "xl/sharedStrings.xml" in z.namelist() else []
        first = next(xml("xl/workbook.xml").iter(main + "sheet")).get(link)
        target = next(r.get("Target") for r in xml("xl/_rels/workbook.xml.rels") if r.get("Id") == first)
        sheet = xml(target.lstrip("/") if target.startswith("/") else "xl/" + target)
    rows = []
    for row in sheet.iter(main + "row"):
        cells: dict[int, str] = {}
        for at, cell in enumerate(row.iter(main + "c")):
            letters = re.match(r"[A-Z]{1,3}", cell.get("r") or "")
            column = 0
            for letter in letters[0] if letters else "":
                column = column * 26 + ord(letter) - 64
            column = column - 1 if letters else at
            value, kind = cell.findtext(main + "v") or "", cell.get("t")
            if kind == "s":
                value = shared[int(value)] if value else ""
            elif kind == "inlineStr":
                value = "".join(text(part) for part in cell.iter(main + "is"))
            elif kind == "b":
                value = "TRUE" if value == "1" else "FALSE"
            elif kind == "e":
                value = ""
            elif kind in (None, "n") and re.fullmatch(r"-?\d+\.\d+(E-?\d+)?", value):
                value = f"{float(value):.10g}"
            if column < 100:
                cells[column] = value
        rows.append([cells.get(i, "") for i in range(max(cells, default=-1) + 1)])
        if len(rows) > MAX_ROWS:
            break
    return rows


def _csv(file: Path) -> list[list[str]]:
    with open(file, "rb") as stream:
        text = decode(stream.read(MAX_SHEET_BYTES)).replace("\0", "")
    first = text.split("\n", 1)[0]
    if match := re.fullmatch(r"sep=(.)\s*", first):              # a hint for Excel
        text, mark = text.split("\n", 1)[1] if "\n" in text else "", match[1]
    else:
        mark = max("\t;,", key=first.count)
    rows = csv.reader(io.StringIO(text, newline=""), delimiter=mark)
    return [row for _, row in zip(range(MAX_ROWS + 1), rows)]


def read_sheet(file: Path) -> list[list[str]]:
    if file.suffix.lower() not in SHEET_EXTS:
        raise SheetError(tr("Save the spreadsheet as .xlsx or .csv first. In Google Sheets, choose File, Download."))
    try:
        return _csv(file) if file.suffix.lower() in (".csv", ".tsv", ".txt") else _xlsx(file)
    except (zipfile.BadZipFile, KeyError, IndexError, StopIteration, ValueError, RuntimeError, NotImplementedError,
            EOFError, ElementTree.ParseError, csv.Error) as err:
        raise SheetError(tr("This spreadsheet could not be read. Save it again as .xlsx or .csv.")) from err


def _column(name: str) -> str | None:
    """'Choice 2' -> 'choices'"""
    name = " ".join(fold(name).replace("_", " ").split()).rstrip(":")
    return _NAMES.get(name) or _NAMES.get(re.sub(r"\s*(\d+|\b[a-h])$", "", name))


def _choices(cells: list[str], answer: str) -> tuple[list[str], str]:
    """The choices with a star at the right one, and the answer.  One cell may hold several choices."""
    parts: list[str] = []
    for cell in cells:
        mark = next((m for m in ("\n", ";", "|", ",") if m in cell), None) if len(cells) == 1 else None
        parts += [" ".join(p.split()) for p in (cell.split(mark) if mark else [cell])]
    parts = [p for p in parts if p.strip("* ")]
    if not parts:
        return [], answer
    if not answer:
        answer = next((p.lstrip("* ") for p in parts if p.startswith("*")), "")
    words = list(dict.fromkeys(p.lstrip("* ") for p in parts))
    if answer and fold(answer) not in map(fold, words):
        words.insert(0, answer)
    starred = {fold(p.lstrip("* ")) for p in parts if p.startswith("*")} | {fold(answer)}
    return [("*" if fold(w) in starred else "") + w for w in words] if len(words) > 1 else [], answer


def rows_from_sheet(table: list[list[str]]) -> list[Row]:
    """The first line has the names of the columns.  Without names: question, answer, choices, picture."""
    table = [[" ".join(c.split()) if "\n" not in c.strip() else c.strip() for c in row] for row in table]
    table = [row for row in table if any(row)]
    if not table:
        raise SheetError(tr("There is nothing in this spreadsheet."))
    names = [_column(c) for c in table[0]]
    if any(names):
        table = table[1:]
    else:
        width = max(map(len, table))
        names = ["answer"] if width == 1 else list(_WITHOUT_NAMES[:width])
    if not {"answer", "choices", "picture"} & set(names):
        raise SheetError(tr("The first line needs the names of the columns, such as: Question, Answer, Choices, Picture."))
    out: list[Row] = []
    for line in table[:MAX_ROWS]:
        cells: dict[str, list[str]] = {}
        for name, cell in zip(names, line):
            if name and cell:
                cells.setdefault(name, []).append(cell)

        def one(name: str) -> str:
            return " ".join(cells.get(name, [""])[0].split())
        last = out[-1] if out and not one("question") else None      # an empty question is the one above it
        choices, answer = _choices(cells.get("choices", []), one("answer"))
        if not answer and not one("picture"):
            continue
        out.append(Row(one("question") or (last.question if last else ""), answer, one("picture"), choices,
                       one("category") or (last.category if last else ""), points_of(one("points")),
                       one("sentence") or (last.sentence if last else ""),
                       "picture" in names and not one("picture")))
    if not out:
        raise SheetError(tr("There are no answers or pictures in this spreadsheet."))
    return out


# ---------------------------------------------------------- the pictures

def _files_beside(sheet: Path) -> dict[str, Path]:
    folders = [sheet.parent] + [p for p in sheet.parent.iterdir()
                                if p.is_dir() and p.name.casefold() in ("images", "pictures", "videos", "그림")]
    files = sorted(p for folder in reversed(folders) for p in folder.iterdir() if is_media(p))
    return {fold(p.stem): p for p in files} | {fold(p.name): p for p in files}


def find_pictures(rows: list[Row], pictures: PictureLibrary, sheet: Path | None = None) -> None:
    """Files beside the spreadsheet come first, and then the picture library."""
    try:
        beside = _files_beside(sheet) if sheet else {}
    except OSError:
        beside = {}
    found: list[tuple[Row, str]] = []
    for row in rows:
        for word in dict.fromkeys(filter(None, (row.word, row.answer))) if not row.text_only else ():
            name = Path(word.replace("\\", "/")).name
            file = beside.get(fold(name)) or beside.get(plain(word))
            stem = Path(name).stem if Path(name).suffix.lower() in (".png", ".jpg", ".jpeg", ".gif", ".webp") else name
            row.entry = Entry(file.stem, MINE, file) if file else pictures.find(stem)
            if row.entry:
                found += [(row, stem)] if row.entry.group else []
                break
    # "orange" among colours is the colour, and among fruit the fruit
    groups = Counter(row.entry.group for row, _ in found)
    for row, word in found:
        row.entry = pictures.find(word, groups.most_common(1)[0][0])


EXAMPLE = (("Question", "Answer", "Choices", "Picture", "Category", "Points", "Sentence"),
           ("What animal is this?", "a tiger", "", "tiger", "Animals", "200", "It is ___."),
           ("", "a penguin", "", "penguin", "Animals", "400", ""),
           ("How do you go to school?", "by bus", "by bus; by car; by train", "bus", "Transport", "200", ""))


def write_example(file: Path) -> None:
    text = io.StringIO(newline="")
    csv.writer(text).writerows(EXAMPLE)
    file.write_bytes(text.getvalue().encode("utf-8-sig"))      # so that Excel shows Korean letters
