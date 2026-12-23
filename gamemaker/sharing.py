"""Save a game as one zip file, and open such a file from somebody else.  No GUI code in here."""

from __future__ import annotations

import json
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from .choices import CHOICE_EXT
from .i18n import tr
from .library import (IMAGE_EXTS, KIND_FOLDER, SETTINGS_FILE, SOUND_EXTS, VIDEO_EXTS, GameFolder, Library, Settings,
                      fold, free_path, is_known_folder, is_too_new, open_game, safe_name)
from .textgame import TEXT_FILE, TextGame

ALLOWED = IMAGE_EXTS | VIDEO_EXTS | SOUND_EXTS
MEDIA = IMAGE_EXTS | VIDEO_EXTS
TEXT_FILES = (TEXT_FILE, TEXT_FILE + ".txt")
MAX_FILES, MAX_BYTES = 20_000, 4 * 1024 ** 3


class ShareError(Exception):
    """The message is shown to the teacher."""


def _pictures(files) -> set:
    """Folder and name of every picture, to find the text files that belong to one.  Other text files are private."""
    return {(p.parent, fold(name)) for p in files if p.suffix.lower() in MEDIA for name in (p.stem, p.name)}


def _wanted(path, pictures: set) -> bool:
    kind = path.suffix.lower()
    return kind in ALLOWED or (kind == CHOICE_EXT and (path.parent, fold(path.stem)) in pictures)


def save_game(game: GameFolder, target: Path) -> None:
    """Write the whole game to a zip file.  Class lists are not part of a game, so no names go along."""
    settings = game.saved_settings() | {"student_class": "", "group": ""}
    handle, name = tempfile.mkstemp(prefix=".sharing-", suffix=".zip", dir=target.parent)
    temp = Path(name)
    try:
        with open(handle, "wb") as stream, zipfile.ZipFile(stream, "w", zipfile.ZIP_STORED) as z:
            z.writestr(f"{game.name}/{SETTINGS_FILE}", json.dumps(settings, indent=2, ensure_ascii=False))
            files = sorted(game.path.rglob("*"))
            pictures = _pictures(files)
            for p in files:
                inside = p.relative_to(game.path)
                if p.is_file() and (_wanted(p, pictures) or p == game.text_file) and p.resolve() != target.resolve() \
                        and not any(part.startswith(".") for part in inside.parts):
                    z.write(p, f"{game.name}/{inside.as_posix()}")
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


class _Names:
    """Gives every file and folder a name that Windows accepts too, without two becoming the same."""

    def __init__(self):
        self._new: dict[tuple[str, ...], str] = {}
        self._taken: set[tuple[str, ...]] = set()

    def path(self, parts: tuple[str, ...]) -> tuple[str, ...]:
        out: tuple[str, ...] = ()
        for i, part in enumerate(parts):
            key = parts[:i + 1]
            if key not in self._new:
                p = PurePosixPath(part)
                suffix = p.suffix if p.suffix.lower() in ALLOWED | {CHOICE_EXT} else ""
                stem = safe_name(part[:len(part) - len(suffix)])
                name, n = stem + suffix, 2
                while (*out, name.casefold()) in self._taken:
                    name, n = f"{stem} ({n}){suffix}", n + 1
                self._new[key] = name
                self._taken.add((*out, name.casefold()))
            out += (self._new[key],)
        return out


def _parts(name: str) -> tuple[str, ...]:
    return tuple(p for p in name.replace("\\", "/").split("/") if p not in ("", ".", ".."))


def open_shared(library: Library, source: Path) -> GameFolder:
    """Unpack a shared game into the library.  Only pictures, videos, sounds, choices and the options are taken."""
    try:
        with zipfile.ZipFile(source) as z:
            return _unpack(library, z, source.stem)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, NotImplementedError, RuntimeError, EOFError) as err:
        raise ShareError(tr("This file is damaged, or it is not a shared game.")) from err


def _unpack(library: Library, z: zipfile.ZipFile, name: str) -> GameFolder:
    entries = []
    pictures = _pictures(PurePosixPath(*_parts(i.filename)) for i in z.infolist())
    for info in z.infolist():
        parts = _parts(info.filename)
        if info.is_dir() or not parts or any(p.startswith((".", "__MACOSX")) for p in parts):
            continue
        if _wanted(PurePosixPath(*parts), pictures) or parts[-1] == SETTINGS_FILE \
                or (len(parts) < 3 and parts[-1].casefold() in TEXT_FILES):
            entries.append((parts, info))
    if len(entries) > MAX_FILES or sum(i.file_size for _, i in entries) > MAX_BYTES:
        raise ShareError(tr("This file is too large to be a game."))
    tops = {parts[0] for parts, _ in entries}
    if len(tops) == 1 and all(len(parts) > 1 for parts, _ in entries) and not is_known_folder(next(iter(tops))):
        name = tops.pop()
        entries = [(parts[1:], info) for parts, info in entries]

    library.root.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix=".opening-", dir=library.root))
    try:
        names, settings = _Names(), Settings()
        for parts, info in entries:
            if parts == (SETTINGS_FILE,):
                try:
                    data = json.loads(z.read(info).decode("utf-8-sig"))
                    settings = Settings.from_dict(data)
                except ValueError:
                    continue            # the pictures are still useful
                if is_too_new(data):
                    raise ShareError(tr("This game was made with a newer version of the program. Update the program to "
                                        "open it."))
            elif parts[-1] != SETTINGS_FILE:
                target = temp.joinpath(*names.path(parts))
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
        game = open_game(temp)
        rename = _renamed_text_game if isinstance(game, TextGame) else _renamed
        game.settings = rename(settings, game, entries, names)
        if not any(q.pictures for q in game.questions()):
            raise ShareError(tr("There is no game in this file. A game needs questions with pictures."))
        game.save()
        temp.chmod(0o755)               # mkdtemp makes it private
        final = free_path(library.root, safe_name(name))
        temp.rename(final)
        return open_game(final)
    finally:
        shutil.rmtree(temp, ignore_errors=True)


def _renamed(settings: Settings, game: GameFolder, entries, names: _Names) -> Settings:
    """Let the options point to the new names, and keep the question text as it was written."""
    root = game.path if game.folder("Questions") is None else game.folder("Questions")
    skip = len(root.relative_to(game.path).parts)
    questions, answers, effects = {}, {}, {}
    kinds = {game.folder(folder): kind for kind, folder in KIND_FOLDER.items() if game.folder(folder)}
    for parts, _ in entries:
        new = names.path(parts)
        kind = kinds.get(game.path / new[0])
        if kind and len(parts) > 1:
            old = settings.effects.get("/".join((kind, *parts[1:])))
            if old:
                effects["/".join((kind, *new[1:]))] = old
        elif len(parts) > skip + 1 and (game.path.joinpath(*new[:skip]) == root):
            before, after = parts[skip:], new[skip:]
            saved = dict(settings.questions.get(before[0], {}))
            if before[0] != after[0]:
                saved.setdefault("text", before[0])
            if saved:
                questions[after[0]] = saved
            old_key = "/".join(before)
            if old_key in settings.answers:
                answers["/".join(after)] = settings.answers[old_key]
    settings.questions, settings.answers, settings.effects = questions, answers, effects
    settings.student_class = ""
    return settings


def _renamed_text_game(settings: Settings, game: TextGame, entries, names: _Names) -> Settings:
    """Let questions.txt and the options point to the new names."""
    files, effects = {}, {}
    for parts, _ in entries:
        new = names.path(parts)
        kind = game.kind_of(game.path.joinpath(*new))
        key = game.effect_key(kind, game.path.joinpath(*new)) if kind else ""
        old = "/".join((kind, *parts[-key.count("/"):])) if kind else ""
        if old in settings.effects:
            effects[key] = settings.effects[old]
        elif new != parts:
            for i in range(1, len(parts)):
                files["/".join(parts[i:])] = "/".join(new[i:])
    if files:
        game.rename_files(files)
    settings.questions, settings.answers, settings.effects = {}, {}, effects
    settings.student_class = ""
    return settings
