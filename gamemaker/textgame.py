"""A game with its questions in a text file, and its files sorted by kind.  No GUI code in here.

    My Game/
        questions.txt           <- questions and answers, see questions_file.py
        game.json               <- options saved by the app
        images/
            questions/          the pictures that questions.txt names
            rewards/            Coin 3.png        (a number sets the points)
            special effects/    Steal 2.png       (a key word sets the effect)
            bad effects/        Bomb 3.png
            icons/              default.png  A.png   optional pictures for the letters and numbers
            mystery boxes/      default.png  1.png   optional pictures for the closed boxes
            background.jpg      optional, just as cover.jpg
        sounds/
            effects/            correct.mp3  win.mp3   optional sounds instead of the built-in ones
            recordings/         tiger.mp3 goes with tiger.png
        videos/                 short videos that questions.txt names
            rewards/  special effects/  bad effects/      optional
        backups/                earlier versions of questions.txt

All of these can have folders inside them, such as images/questions/animals/ or sounds/recordings/animals/.
"""

from __future__ import annotations

import difflib
import os
import shutil
import tempfile
import time
from copy import deepcopy
from datetime import datetime
from pathlib import Path

from .choices import Choice, decode, read_choices
from .i18n import tr
from .library import (BAD, BOXES, EFFECT_SOUNDS, ICONS, KIND_FOLDER, QUESTIONS, REWARDS, SPECIAL,
                      UNSUPPORTED_EXTS, SOUND_EVENTS, GameFolder, Picture, QuestionFolder, answer_text, choices_for, files_in, fold, free_path,
                      is_image, is_media, is_sound, is_video, natural_key,
                      read_question_folder, safe_name, sound_for, use_other_answers)
from .questions_file import Block, Document, Item, parse, write

TEXT_FILE = "questions.txt"
IMAGES, SOUNDS, VIDEOS = "images", "sounds", "videos"
RECORDINGS = "recordings"
MAX_BYTES = 4 * 1024 * 1024
MAX_PROBLEMS = 6
BACKUPS, KEEP_BACKUPS, BACKUP_EVERY = "backups", 10, 600         # seconds

# which folder -> its place, and other names that are understood
_PLACES = {
    QUESTIONS: (IMAGES, "questions", {"question"}),
    REWARDS: (IMAGES, "rewards", {"reward"}),
    SPECIAL: (IMAGES, "special effects", {"special effect", "special"}),
    BAD: (IMAGES, "bad effects", {"bad effect", "bad"}),
    ICONS: (IMAGES, "icons", {"icon", "question icons", "questionicon"}),
    BOXES: (IMAGES, "mystery boxes", {"mystery box", "mysterybox"}),
    EFFECT_SOUNDS: (SOUNDS, "effects", {"effect", "sound effects", "soundeffect"}),
    RECORDINGS: (SOUNDS, "recordings", {"recording"}),
}
_TOP = {IMAGES: {"image", "pictures"}, SOUNDS: {"sound", "audio"}, VIDEOS: {"video"}}


class FileChanged(OSError):
    pass


def text_file_in(folder: Path) -> Path | None:
    """questions.txt, also as questions.txt.txt, which Notepad makes when Windows hides the ends of file names."""
    if not folder.is_dir():
        return None
    names = {p.name.casefold(): p for p in folder.iterdir() if p.is_file()}
    return names.get(TEXT_FILE) or names.get(TEXT_FILE + ".txt")


def _inside(folder: Path | None, name: str, others: set[str]) -> Path | None:
    """A folder by its name.  Capitals and '_' for a space make no difference."""
    if not folder or not folder.is_dir():
        return None
    found = [p for p in folder.iterdir() if p.is_dir() and p.name.replace("_", " ").casefold() in {name} | others]
    return min(found, key=lambda p: (p.name != name, p.name)) if found else None


def _same_name(name: str) -> str:
    return fold(" ".join(name.replace("\\", "/").split()))


class TextGame(GameFolder):
    format = 2

    def __init__(self, path):
        super().__init__(path)
        self.text_file = text_file_in(self.path) or self.path / TEXT_FILE
        self._data: bytes | None = None
        self._doc = Document()
        self._unreadable = False
        self._last_backup = float("-inf")

    @classmethod
    def make(cls, path: Path) -> "TextGame":
        path.mkdir(parents=True, exist_ok=True)
        game = cls(path)
        game.make_folders()
        game._doc.notes = ["# " + line for line in tr(
            "The questions of this game. The program does not read lines that start with #.\n"
            "You can change this file here or in the program. An example:\n"
            "\n"
            "Question: What animal is this?\n"
            "Sentence: It is ___.\n"
            "tiger.png = a tiger\n"
            "lion.png = a lion\n"
            "\n"
            "Question: Where is the cat?\n"
            "Picture: cat.png\n"
            "* in the box\n"
            "- on the box\n"
            "- under the box\n"
            "\n"
            "Question: What is the capital of France?\n"
            "Answer: Paris").split("\n")]
        game._write()
        return game

    def make_folders(self) -> None:
        """All folders that are not there yet, and a note that says what goes where."""
        self._allow_changes()
        for which in _PLACES:
            self.ensure_folder(which)
        videos = self._top(VIDEOS)
        videos.mkdir(exist_ok=True)
        note = self.path / (safe_name(tr("What goes where")) + ".txt")
        if not note.exists():
            places = [
                (self.text_file, tr("The questions and answers. You can change them here or in the program.")),
                (self.folder_path(QUESTIONS), tr("Pictures for the questions. Folders inside it are fine, such as “animals”.")),
                (self.folder_path(REWARDS), tr("Shown after a correct answer. “Star 3.png” gives 3 points.")),
                (self.folder_path(SPECIAL), tr("Surprises, such as “Steal 2.png” or “Swap.png”.")),
                (self.folder_path(BAD), tr("Bad luck, such as “Bomb 3.png”.")),
                (self.folder_path(ICONS), tr("Your own look for the tiles: “default.png” for all of them, “A.png” or “7.png” for one.")),
                (self.folder_path(BOXES), tr("Your own mystery boxes: “default.png”, or “1.png”, “2.png” and “3.png”.")),
                (self._top(IMAGES), tr("“background.jpg” is behind the board, and “cover.jpg” is on the list of games.")),
                (videos, tr("Short videos for the questions.")),
                (self.folder_path(EFFECT_SOUNDS), tr("Your own sound effects: {names}", names=", ".join(SOUND_EVENTS))),
                (self.folder_path(RECORDINGS), tr("Your voice: “tiger.mp3” goes with “tiger.png”."))]
            lines = [tr("What goes where"), tr("Every folder is optional. The program works without them too."), ""]
            for place, text in places:
                lines += [place.relative_to(self.path).as_posix(), "    " + text, ""]
            note.write_bytes("\r\n".join(lines).encode("utf-8-sig"))

    # -- the text file
    def document(self) -> Document:
        """The questions as they are in the file now.  The same objects again when nothing has changed."""
        try:
            with open(self.text_file, "rb") as stream:
                data = stream.read(MAX_BYTES)
        except FileNotFoundError:
            data = b""
        except OSError as err:
            self._unreadable, self._data = True, None
            self._doc = Document(problems=[tr("questions.txt could not be read: {error}", error=err)])
            return self._doc
        self._unreadable = False
        if data != self._data:
            if self._data:                 # somebody changed it in another program
                self._backup()
            self._doc, self._data = parse(decode(data)), data
        return self._doc

    def changed_outside(self) -> bool:
        before = self._data
        self.document()
        return before != self._data

    def _write(self, big_change: bool = False) -> None:
        try:
            self._replace_file(big_change)
        except OSError:
            self._data = None              # forget the change, and read the file again
            raise

    def _replace_file(self, big_change: bool) -> None:
        if self._unreadable:
            raise OSError(self._doc.problems[0])
        self._allow_changes()
        if big_change or time.monotonic() - self._last_backup > BACKUP_EVERY:
            self._backup()
        text = write(self._doc)
        data = text.replace("\n", "\r\n").encode("utf-8-sig")       # for old versions of Notepad
        temp = self.path / ".questions.tmp"
        temp.write_bytes(data)
        os.replace(temp, self.text_file)
        self._data = data
        fresh = parse(text)               # the lines have new numbers
        self._doc.problems, self._doc.problem_lines = fresh.problems, fresh.problem_lines
        for old, new in zip(self._doc.blocks, fresh.blocks):
            old.line = new.line
            for a, b in zip(old.items, new.items):
                a.line = b.line

    # -- earlier versions
    def backups(self) -> list[Path]:
        """Earlier versions of questions.txt, the newest first."""
        folder = self.path / BACKUPS
        return sorted((p for p in folder.glob("questions *.txt")), reverse=True) if folder.is_dir() else []

    def _backup(self) -> None:
        """Keep the version that is about to be replaced."""
        if not self._data:
            return
        self._last_backup = time.monotonic()
        try:
            before = self.backups()
            if before and before[0].read_bytes() == self._data:
                return
            folder = self.path / BACKUPS
            folder.mkdir(exist_ok=True)
            now = f"{datetime.now():%Y-%m-%d %H.%M.%S.%f}"[:-3]
            (folder / f"questions {now}.txt").write_bytes(self._data)
            for old in before[KEEP_BACKUPS - 1:]:
                old.unlink()
        except OSError:
            pass                           # the change itself matters more

    def restore(self, backup: Path) -> None:
        """Go back to an earlier version.  The present one becomes a backup too."""
        self._allow_changes()
        data = backup.read_bytes()
        self.document()
        self._backup()
        temp = self.path / ".questions.tmp"
        temp.write_bytes(data)
        os.replace(temp, self.text_file)
        self._data = None
        self.document()

    def _still_there(self, *sources) -> None:
        """Never write over changes that somebody made in another program."""
        doc = self.document()
        known = {id(x) for b in doc.blocks for x in (b, *b.items)}
        if any(id(s) not in known for s in sources):
            raise FileChanged(tr("questions.txt was changed in another program. The new questions are here now. "
                                 "Please make your change again."))

    # -- folders
    def _top(self, name: str) -> Path:
        return _inside(self.path, name, _TOP[name]) or self.path / name

    def folder(self, which: str) -> Path | None:
        top, name, others = _PLACES[which]
        return _inside(self._top(top), name, others)

    def folder_path(self, which: str) -> Path:
        top, name, _ = _PLACES[which]
        return self.folder(which) or self._top(top) / name

    def ensure_folder(self, which: str) -> Path:
        folder = self.folder_path(which)
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def extra_folder(self) -> Path:
        return self._top(IMAGES)

    def _video_folder(self, kind: str) -> Path | None:
        _, name, others = _PLACES[KIND_FOLDER[kind]]
        return _inside(self._top(VIDEOS), name, others)

    def effect_folders(self, kind: str) -> list[Path]:
        return super().effect_folders(kind) + [f for f in (self._video_folder(kind),) if f]

    def effect_media(self, kind: str) -> list[Path]:
        return sorted((p for f in self.effect_folders(kind) for p in files_in(f) if is_media(p)),
                      key=lambda p: natural_key(p.name))

    def add_effects(self, kind: str, files) -> int:
        count = 0
        for f in map(Path, files):
            if is_media(f):
                folder = self.ensure_folder(KIND_FOLDER[kind])
                if is_video(f):
                    folder = self._video_folder(kind) or self._top(VIDEOS) / _PLACES[KIND_FOLDER[kind]][1]
                    folder.mkdir(parents=True, exist_ok=True)
                target = free_path(folder, f.name)
                shutil.copy2(f, target)
                if sound_for(f):
                    self.set_effect_recording(target, sound_for(f))
                count += 1
        for f in map(Path, files):           # a recording for a picture that is here already
            owner = next((p for p in self.effect_media(kind) if fold(p.stem) == fold(f.stem)), None)
            if is_sound(f) and owner and not self.effect_recording(owner):
                self.set_effect_recording(owner, f)
                count += 1
        return count

    # -- files that questions.txt names
    def _search(self, folder: Path | None, fits) -> dict[str, Path]:
        """Files by name, by name without the end, and with the folder they are in."""
        found: dict[str, Path] = {}
        own = {self.folder(w) for w in (REWARDS, SPECIAL, BAD, ICONS, BOXES)} | {
            self._video_folder(kind) for kind in KIND_FOLDER}
        stems: dict[str, list[Path]] = {}
        for p in files_in(folder):
            if fits(p) and own.isdisjoint(p.parents):
                inside = p.relative_to(folder)
                for name in (p.name, *(Path(*inside.parts[i:]).as_posix() for i in range(len(inside.parts) - 1))):
                    found.setdefault(_same_name(name), p)
                stems.setdefault(_same_name(p.stem), []).append(p)
        for stem, files in stems.items():
            if len(files) == 1:
                found.setdefault(stem, files[0])
        return found

    def _media(self) -> dict[str, Path]:
        return self._search(self._top(VIDEOS), is_media) | self._search(self._top(IMAGES), is_media) \
            | self._search(self.folder(QUESTIONS), is_media)

    def _recordings(self) -> dict[str, Path]:
        return self._search(self._top(SOUNDS), is_sound) | self._search(self.folder(RECORDINGS), is_sound)

    def _recording_for(self, picture: Path, by_name: dict[str, Path], effects: set[str]) -> Path | None:
        """The recording with the name of a question picture.  One in a folder with the same name goes first."""
        folder = self.folder(RECORDINGS)
        if not folder:
            return None
        place = next((p for p in (self.folder(QUESTIONS), self._top(IMAGES), self._top(VIDEOS))
                      if p and p in picture.parents), picture.parent)
        inside = picture.parent.relative_to(place)
        if inside.parts and (sound := sound_for(folder / inside, picture.stem)):
            return sound
        if _same_name(picture.stem) in effects:
            return None
        return sound_for(folder, picture.stem) or by_name.get(_same_name(picture.stem))

    def effect_recording(self, picture: Path | None) -> Path | None:
        folder = self.folder(RECORDINGS)
        if not picture or not folder:
            return None
        return sound_for(folder / picture.parent.name, picture.stem) or sound_for(folder, picture.stem)

    def set_effect_recording(self, picture: Path, source: Path) -> None:
        """In a folder of its own when a recording with this name belongs to something else."""
        old = self.effect_recording(picture)
        folder = self.ensure_folder(RECORDINGS)
        twins = sum(fold(p.stem) == fold(picture.stem) for kind in KIND_FOLDER for p in self.effect_media(kind)) > 1
        if twins or old in self._named_recordings():
            folder = folder / picture.parent.name
        elif old:
            folder = old.parent
        self.set_sound(folder, picture.stem, source)

    def _named_recordings(self) -> set[Path]:
        """The recordings that questions.txt uses."""
        return {s for q in self.questions() for s in (q.sound, *(p.sound for p in q.pictures)) if s}

    # -- contents
    def questions(self) -> list[QuestionFolder]:
        media, sounds = self._media(), self._recordings()
        effects = {_same_name(p.stem) for kind in KIND_FOLDER for p in self.effect_media(kind)}
        by_name = self._search(self.folder(RECORDINGS), is_sound)
        out, seen = [], {}
        for block in self.document().blocks:
            pictures = []
            for item in block.items:
                path = media.get(_same_name(item.name))
                if not path:
                    continue
                sound = sounds.get(_same_name(item.sound)) if item.sound else \
                    self._recording_for(path, by_name, effects)
                key = f"{block.text}/{item.name}"
                seen[key] = seen.get(key, 0) + 1
                pictures.append(Picture(path, block.answer_of(item), sound, item.points, block.choices_of(item),
                                        key=key if seen[key] == 1 else f"{key}/{seen[key]}", source=item))
            if not block.items:            # only text
                key = f"{block.text}/"
                seen[key] = seen.get(key, 0) + 1
                pictures.append(Picture(None, block.answer, None, block.points, block.choices_of(None),
                                        key=f"{key}{seen[key]}", source=block))
            for pic in pictures if block.other_answers else []:
                if not pic.choices:
                    use_other_answers(pic, pictures)
            out.append(QuestionFolder(self.text_file, block.text or "?", block.use, pictures, block.sentence,
                                      sounds.get(_same_name(block.sound)) if block.sound else None,
                                      block.other_answers, block.category, block))
        return out

    def _nothing_to_play(self) -> str:
        return tr("Add at least one question before playing.")

    def question_dirs(self) -> list[Path]:
        return []

    def _picture_folders(self) -> list[Path]:
        own = [f for kind in KIND_FOLDER for f in self.effect_folders(kind)] + [self.folder(ICONS), self.folder(BOXES)]
        top = self._top(IMAGES)
        return [p for p in top.iterdir() if p.is_dir() and p not in own] if top.is_dir() else []

    def _file_problems(self, questions: list[QuestionFolder]) -> list[str]:
        doc = self.document()
        media, sounds = self._media(), self._recordings()
        twins = self._twins(media)
        # a file that cannot be read has a problem without a line
        out = list(zip(doc.problem_lines or [0] * len(doc.problems), doc.problems))

        def missing(line: int, name: str, files: dict[str, Path], text: str) -> None:
            close = difflib.get_close_matches(_same_name(name), files, 1, .7)
            where = tr("Line {n}", n=line) + ": " + text
            out.append((line, where + (" " + tr("Did you mean “{name}”?", name=files[close[0]].name) if close else "")))

        for block in doc.blocks:
            if block.sound and _same_name(block.sound) not in sounds:
                missing(block.line, block.sound, sounds, tr("there is no recording “{name}”.", name=block.sound))
            for item in block.items:
                if _same_name(item.name) not in media:
                    text = tr("the picture “{name}” cannot be shown. Save it as JPG or PNG.", name=item.name) \
                        if Path(item.name).suffix.lower() in UNSUPPORTED_EXTS else \
                        tr("there is no picture “{name}”.", name=item.name)
                    missing(item.line, item.name, media, text)
                elif _same_name(item.name) in twins:
                    path = media[_same_name(item.name)]
                    out.append((item.line, tr("Line {n}", n=item.line) + ": " + tr(
                        "several folders have a “{name}”. Write the folder too, such as “{example}”.",
                        name=item.name, example=f"{path.parent.name}/{path.name}")))
                if item.sound and _same_name(item.sound) not in sounds:
                    missing(item.line, item.sound, sounds, tr("there is no recording “{name}”.", name=item.sound))
        lines = [text for _, text in sorted(out, key=lambda one: one[0])]
        if lines:
            more = len(lines) - MAX_PROBLEMS
            lines = [tr("Some lines in questions.txt need a look. The other questions can be played.")] \
                + lines[:MAX_PROBLEMS] + ([tr("… and {n} more", n=more)] if more > 0 else [])
        unused = self.unused_pictures()
        if unused:
            lines.append(tr("Not used in questions.txt yet: {names}",
                            names=", ".join(p.name for p in unused[:5]) + (" ..." if len(unused) > 5 else "")))
        return lines

    def unused_recordings(self) -> list[Path]:
        used = self._named_recordings() | {self.effect_recording(p) for k in KIND_FOLDER for p in self.effect_media(k)}
        return [p for p in files_in(self.folder(RECORDINGS)) if is_sound(p) and p not in used]

    def unused_pictures(self) -> list[Path]:
        media = self._media()
        used = {media.get(_same_name(i.name)) for b in self.document().blocks for i in b.items}
        used |= {self.extra_image("background"), self.extra_image("cover")}
        return sorted({p for p in media.values() if p not in used}, key=lambda p: natural_key(p.name))

    def waiting_folders(self) -> list[tuple[str, list[Path]]]:
        """Pictures that no question uses, by the folder they are in: ('animals', [...])."""
        found: dict[Path, list[Path]] = {}
        for p in self.unused_pictures():
            found.setdefault(p.parent, []).append(p)
        return sorted(((folder.relative_to(self.path).as_posix(), files) for folder, files in found.items()),
                      key=lambda one: natural_key(one[0]))

    def _twins(self, media: dict[str, Path]) -> set[str]:
        """Names of files that are in several folders, while none is in the folder for question pictures itself."""
        names: dict[str, set[Path]] = {}
        for p in media.values():
            names.setdefault(_same_name(p.name), set()).add(p)
        plain = (self.folder(QUESTIONS), self._top(IMAGES), self._top(VIDEOS))
        return {name for name, files in names.items() if len(files) > 1 and not any(p.parent in plain for p in files)}

    # -- changes
    def _add_block(self, block: Block) -> int:
        doc = self.document()
        if not doc.blocks:                 # the example at the top stays there
            block.notes, doc.notes = doc.notes, []
        doc.blocks.append(block)
        self._write()
        return len(doc.blocks) - 1

    def new_question(self, text: str) -> int:
        return self._add_block(Block(" ".join(text.split())))

    def import_question(self, source: Path) -> int:
        return self.take(read_question_folder(source, {}, {}))

    def take(self, q: QuestionFolder, own_choices: bool = False) -> int:
        """Copy a question of an older game, or of a folder with pictures, into this one."""
        block = Block(" ".join(q.text.split()), q.category, q.sentence, use=q.use, other_answers=q.make_choices)
        if q.sound:
            block.sound = self._copy_recording(q.sound, safe_name(q.text))
        media = self._media()
        for pic in q.pictures:
            item = self._copy_picture(media, pic.path, pic.answer, pic.points)
            item.choices = _written([] if pic.from_others else pic.choices)
            if pic.sound:
                item.sound = self._copy_recording(pic.sound, Path(item.name).stem)
            block.items.append(item)
        return self._add_block(block)

    def add_rows(self, rows, text_questions: bool = False) -> int:
        """Questions from a word list or a spreadsheet, see word_rows.py.

        A row without a picture becomes a question of its own that is only text, or is left out.

        Rows with the same question go together, also with a question that is here already.
        """
        from .picture_library import as_file
        doc, media, items = self.document(), self._media(), {}
        blocks = {(fold(b.text), fold(b.category)): b for b in reversed(doc.blocks)}
        added, before = 0, len(doc.blocks)
        with tempfile.TemporaryDirectory(prefix="gamemaker-") as temp:
            for row in rows:
                if not row.entry:
                    if text_questions and row.question:
                        doc.blocks.append(Block(row.question, row.category, row.sentence, answer=row.answer,
                                                choices=list(row.choices), points=row.points))
                        added += 1
                    continue
                key = (fold(row.question), fold(row.category))
                block = blocks.get(key)
                if block is None:
                    block = blocks[key] = Block(row.question, row.category, row.sentence)
                    doc.blocks.append(block)
                block.sentence = block.sentence or row.sentence
                known = items.get(row.entry)
                if known:                       # the same picture again
                    item = Item(known.name, row.answer, row.points, known.sound)
                else:
                    file = as_file(row.entry, Path(temp), row.answer if row.entry.sound else "")
                    item = items[row.entry] = self._copy_picture(media, file, row.answer, row.points)
                    if row.entry.sound:
                        item.sound = self._copy_recording(row.entry.sound, Path(item.name).stem)
                item.choices = list(row.choices)
                block.items.append(item)
                added += 1
        if added:
            if len(doc.blocks) > before == 0:
                doc.blocks[0].notes, doc.notes = doc.notes, []
            self._write(big_change=True)
        return added

    def _copy_picture(self, media: dict[str, Path], source: Path, answer: str, points: int) -> Item:
        if source in media.values():       # it is in the images folder already
            path = source
        else:
            folder = self._top(VIDEOS) if is_video(source) else self.ensure_folder(QUESTIONS)
            folder.mkdir(parents=True, exist_ok=True)
            path = free_path(folder, " ".join(source.name.split()))
            shutil.copy2(source, path)
        name = path.name
        if media.setdefault(_same_name(name), path) != path or _same_name(name) in self._twins(media):
            # another picture has the same name
            name = path.relative_to(self.path).as_posix().split("/", 1)[1]
            media[_same_name(name)] = path
        return Item(name, answer, points)

    def _copy_recording(self, source: Path, name: str) -> str:
        folder = self.ensure_folder(RECORDINGS)
        stem, n = name, 2
        while sound_for(folder, stem):
            stem, n = f"{name} ({n})", n + 1
        target = folder / (stem + source.suffix.lower())
        shutil.copy2(source, target)
        return target.name

    def edit_question(self, q: QuestionFolder, name: str, value) -> None:
        self._still_there(q.source)
        value = " ".join(value.split()) if isinstance(value, str) else value
        setattr(q.source, "other_answers" if name == "choices" else name, value)
        self._write()

    def edit_answer(self, picture: Picture, text: str) -> None:
        self._still_there(picture.source)
        picture.source.answer = " ".join(text.split())
        self._write()

    def edit_choices(self, picture: Picture, choices: list[Choice]) -> None:
        self._still_there(picture.source)
        block = next(b for b in self._doc.blocks if picture.source in (b, *b.items))
        if picture.path and block.choices and not picture.source.choices:         # these were for all pictures of the question
            for item in block.items:
                item.choices = item.choices or list(block.choices)
            block.choices = []
        picture.source.choices = _written(choices)
        self._write()

    def move_question(self, q: QuestionFolder, step: int) -> None:
        """Up (-1) or down (1) in the list."""
        self._still_there(q.source)
        blocks = self._doc.blocks
        at = blocks.index(q.source)
        to = min(max(at + step, 0), len(blocks) - 1)
        first = blocks[0]
        blocks.insert(to, blocks.pop(at))
        if blocks[0] is not first:         # the example stays at the top
            blocks[0].notes, first.notes = first.notes + blocks[0].notes, []
        self._write()

    def move_picture(self, picture: Picture, step: int) -> None:
        self._still_there(picture.source)
        items = next(b.items for b in self._doc.blocks if any(i is picture.source for i in b.items))
        at = next(n for n, i in enumerate(items) if i is picture.source)
        items.insert(min(max(at + step, 0), len(items) - 1), items.pop(at))
        self._write()

    def choice_file(self, picture: Picture) -> None:
        return None

    def import_choices(self, picture: Picture, source: Path) -> None:
        self.edit_choices(picture, read_choices(source, picture.answer))

    def set_points(self, question: QuestionFolder, picture: Picture, points: int) -> None:
        self._still_there(picture.source)
        picture.source.points = points
        self._write()

    def record(self, q: QuestionFolder, picture: Picture | None, source: Path) -> None:
        owner, old = (picture or q).source, (picture or q).sound
        self._still_there(owner)
        name = picture.path.stem if picture else safe_name(q.text)
        users = sum(old in (one.sound for one in (p, *p.pictures)) for p in self.questions()) if old else 0
        if old and users == 1:              # replace it
            self.set_sound(old.parent, old.stem, source)
            owner.sound = sound_for(old.parent, old.stem).name
        else:
            owner.sound = self._copy_recording(source, name)
        self._write()

    def forget_recording(self, sound: Path) -> None:
        doc, gone, sounds = self.document(), _same_name(sound.name), self._recordings()
        changed = False
        for owner in (x for b in doc.blocks for x in (b, *b.items)):
            if owner.sound and _same_name(owner.sound) not in sounds \
                    and _same_name(owner.sound) in (gone, _same_name(sound.stem)):
                owner.sound, changed = "", True
        if changed:
            self._write()

    def add_pictures(self, q: QuestionFolder, files, points: int = 0) -> int:
        self._still_there(q.source)
        files = [f for f in map(Path, files) if is_media(f)]
        stems = [f.stem for f in files]
        items, media = [], self._media()
        for f in files:
            answer = answer_text(f.stem, stems)
            item = self._copy_picture(media, f, answer, points)
            item.choices = _written(read_choices(choices_for(f), answer))
            if sound_for(f):
                item.sound = self._copy_recording(sound_for(f), Path(item.name).stem)
            items.append(item)
        if items:
            if not q.source.items:         # it was only text
                q.source.points = 0
            q.source.items += items
            self._write()
        return len(items)

    def paste_picture(self, q: QuestionFolder, points: int, answer: str, save) -> None:
        self._still_there(q.source)
        answer = " ".join(answer.split())
        path = free_path(self.ensure_folder(QUESTIONS), safe_name(answer or "picture") + ".png")
        save(path)
        if not q.source.items:
            q.source.points = 0
        q.source.items.append(Item(path.name, answer, points))
        self._write()

    def files_of(self, picture: Picture) -> list[Path]:
        return self._only_used_by([picture], None)

    def files_of_question(self, q: QuestionFolder) -> list[Path]:
        return self._only_used_by(q.pictures, q)

    def _only_used_by(self, pictures: list[Picture], q: QuestionFolder | None) -> list[Path]:
        mine = {p.source for p in pictures} | ({q.source} if q else set())
        used = {f for other in self.questions() for one in (other, *other.pictures) if one.source not in mine
                for f in (one.sound, one.path if one is not other else None) if f}
        files = [f for p in pictures for f in (p.path, p.sound)] + ([q.sound] if q else [])
        return [f for f in dict.fromkeys(files) if f and f not in used]

    def forget_picture(self, picture: Picture) -> None:
        self._still_there(picture.source)
        block = next(b for b in self._doc.blocks if picture.source in b.items)
        block.items.remove(picture.source)
        self._write()

    def forget_question(self, q: QuestionFolder) -> None:
        self._still_there(q.source)
        doc = self._doc
        at = doc.blocks.index(q.source)
        if at == 0:                        # keeps the example at the top
            if len(doc.blocks) > 1:
                doc.blocks[1].notes[:0] = q.source.notes
            else:
                doc.notes[:0] = q.source.notes
        doc.blocks.remove(q.source)
        self._write(big_change=True)

    def kind_of(self, file: Path) -> str | None:
        """'reward' for a file in one of the folders with rewards."""
        return next((k for k in KIND_FOLDER if any(f in file.parents for f in self.effect_folders(k))), None)

    def rename_files(self, names: dict[str, str]) -> None:
        """After opening a shared game: some names had letters that Windows does not accept."""
        doc = self.document()
        for owner in (x for b in doc.blocks for x in (b, *b.items)):
            for field in ("name", "sound"):
                new = names.get(getattr(owner, field, ""))
                if new:
                    setattr(owner, field, new)
        self._write()


def _written(choices: list[Choice]) -> list[str]:
    return [("*" if c.right else "") + c.text for c in choices]


def convert(old: GameFolder, target: Path) -> TextGame:
    """Copy an older game into the new folders.  Nothing in the old game changes."""
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix=".converting-", dir=target.parent))
    try:
        game = TextGame.make(temp / "game")
        game.settings = deepcopy(old.settings)
        game.settings.questions, game.settings.answers = {}, {}
        for q in old.questions():
            game.take(q)
        for kind in KIND_FOLDER:
            game.add_effects(kind, old.effect_media(kind))
        for key, value in list(game.settings.effects.items()):         # those in folders have moved up
            game.settings.effects.setdefault(f"{key.split('/')[0]}/{key.split('/')[-1]}", value)
        for which, fits in ((ICONS, is_image), (BOXES, is_image), (EFFECT_SOUNDS, is_sound)):
            for f in files_in(old.folder(which)):
                if fits(f):
                    shutil.copy2(f, free_path(game.ensure_folder(which), f.name))
        for stem in ("background", "cover"):
            extra = old.extra_image(stem)
            if extra:
                shutil.copy2(extra, game.extra_folder() / extra.name)
        game.save()
        game.path.rename(target)
        return TextGame(target)
    finally:
        shutil.rmtree(temp, ignore_errors=True)
