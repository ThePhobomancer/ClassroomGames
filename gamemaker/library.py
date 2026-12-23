"""Reading and writing games on disk.  No GUI code in here.

A game is an ordinary folder.  New games keep their questions in a text file, see textgame.py.
Games made before version 0.3 use the names of folders and files, and still work:

    My Game/
        Questions/
            How do you go to school/     <- the question, shown exactly like this
                by bus.png               <- picture or short video; its name is a possible answer
            by bus.mp3               <- optional recording that goes with "by bus"
            question.mp3             <- optional recording of the question
            by bus.txt               <- optional choices for "by bus", see choices.py
        Rewards/            Coin 3.png        (a number sets the points)
        Special Effects/    Steal 2.png       (a key word sets the effect)
        Bad Effects/        Bomb 3.png
        game.json           <- options saved by the app
        background.jpg      <- optional
        questionicon/       <- optional pictures for the letters and numbers
        A.png               replaces the letter A
        default.png         the button for all other letters and numbers
    mysterybox/         <- optional pictures for the closed mystery boxes
        default.png         all three boxes
        1.png               only the first box
    soundeffect/        <- optional sounds instead of the built-in ones
        correct.mp3         see SOUND_EVENTS for the names
        wrong 1.mp3         of several with a number, one is picked at random
        wrong 2.mp3

In a Jeopardy game each question folder is a category, and the pictures are in
folders named after their points:

        Questions/
            What animal is this/
                200/tiger.png
                400/penguin.png
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import unicodedata
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from .choices import CHOICE_EXT, Choice, choices_from, read_choices, write_choices
from .i18n import pictures as pictures_text
from .i18n import text_questions, tr

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg", ".tif", ".tiff"}
VIDEO_EXTS = {".mp4", ".m4v", ".mov", ".webm", ".mkv", ".avi", ".wmv", ".mpg", ".mpeg", ".ogv"}
SOUND_EXTS = {".mp3", ".wav", ".ogg", ".m4a", ".aac", ".flac", ".opus", ".wma"}
UNSUPPORTED_EXTS = {".heic", ".heif", ".avif", ".wmf", ".emf"}
SETTINGS_FILE = "game.json"
PROGRESS_FILE = ".unfinished-game.json"
PICTURE_LIBRARY = "Picture library"

QUESTIONS, REWARDS, SPECIAL, BAD = "Questions", "Rewards", "Special Effects", "Bad Effects"
ICONS = "questionicon"
BOXES = "mysterybox"
EFFECT_SOUNDS = "soundeffect"
DEFAULT_ICON = "default"
BOX_LABELS = ("1", "2", "3", DEFAULT_ICON)
_ALIASES = {
    QUESTIONS: {"questions", "question", "question images"},
    REWARDS: {"rewards", "reward", "reward images"},
    SPECIAL: {"special effects", "special effect", "special", "special effect images"},
    ICONS: {"questionicon", "questionicons", "question icon", "question icons"},
    BOXES: {"mysterybox", "mysteryboxes", "mystery box", "mystery boxes"},
    EFFECT_SOUNDS: {"soundeffect", "soundeffects", "sound effect", "sound effects"},
    BAD: {"bad effects", "bad effect", "bad", "bad effect images"},
}
KIND_FOLDER = {"reward": REWARDS, "special": SPECIAL, "bad": BAD}

KOREAN = "ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎㅏㅑㅓㅕㅗㅛㅜㅠㅡㅣ"     # the 24 basic letters
SYLLABLES = "가나다라마바사아자차카타파하"
KOREAN_KEYS = dict(zip("RSEFAQTDWCZXVGKIJUHYNBML", KOREAN))      # where they are on a Korean keyboard
# Some programs store a letter as the first or the middle part of a syllable, which looks the same.
_KOREAN_PARTS = {unicodedata.normalize("NFKC", c): c for c in KOREAN}

BOARDS = {"letters": "Letters  A B C", "korean": "Korean letters  ㄱ ㄴ ㄷ",
          "syllables": "Korean syllables  가 나 다",
          "numbers": "Numbers  1 2 3", "jeopardy": "Jeopardy categories"}

JEOPARDY_POINTS = (200, 400, 600, 800, 1000)

# Ready-made options.  "normal" is what a new game has anyway.
STYLES = {
    "quick": {"scramble": False, "after_correct": "effect", "final_round": False, "winner_screen": False,
              "chance_reward": 100, "chance_special": 0, "chance_bad": 0, "max_points": 3},
    "normal": {"scramble": False, "after_correct": "boxes", "final_round": True, "winner_screen": True,
               "chance_reward": 60, "chance_special": 25, "chance_bad": 15, "max_points": 5},
    "party": {"scramble": True, "after_correct": "boxes", "final_round": True, "winner_screen": True,
              "chance_reward": 40, "chance_special": 35, "chance_bad": 25, "max_points": 10},
}

# what comes after a correct answer -> label shown to the teacher
AFTER_CORRECT = {"boxes": "Three mystery boxes", "effect": "One reward or effect", "board": "Straight back to the board"}

# name of a file in the folder soundeffect -> label shown to the teacher
SOUND_EVENTS = {
    "open": "A tile opens",
    "correct": "Correct answer",
    "wrong": "Wrong answer",
    "reward": "Reward",
    "special": "Special effect",
    "bad": "Bad effect",
    "tick": "Timer, every second",
    "time": "Time is up",
    "student": "A student is picked",
    "win": "End of the game",
}

# action -> label shown to the teacher
SPECIAL_ACTIONS = {
    "auto": "Surprise (random effect)",
    "swap": "Swap points with a team",
    "steal": "Steal points from a team",
    "blast": "Take points off a team",
    "battle": "Battle: winner gets points",
    "double": "Double the team's points",
    "everyone": "Every team gets points",
    "again": "Points and another turn",
    "mystery": "Pick a mystery box",
}
BAD_ACTIONS = {
    "lose": "Lose points",
    "all_lose": "All teams lose points",
    "half": "Lose half the points",
    "zero": "Lose all points",
    "skip": "Miss the next turn",
}
_KEYWORDS = {
    "special": [
        ("swap", r"swap|switch|trade|change"), ("steal", r"steal|rob|thief"),
        ("blast", r"blast|attack|shoot|shell"), ("battle", r"battle|fight|duel|versus|vs"),
        ("double", r"double|x2|2x"), ("mystery", r"mystery|choose|pick"),
        ("again", r"again|extra turn|bonus turn"), ("everyone", r"everyone|everybody|all"),
    ],
    "bad": [
        ("all_lose", r"everyone|everybody|all teams|all"), ("half", r"half|halve"),
        ("zero", r"zero|reset|lose all|bankrupt"), ("skip", r"skip|miss|freeze"),
    ],
}


def is_known_folder(name: str) -> bool:
    """True for the folders of a game, such as 'Questions' and 'Rewards'."""
    return any(name.replace("_", " ").casefold() in names for names in _ALIASES.values())


# ---------------------------------------------------------------- file names

def natural_key(text: str):
    return [(0, int(p), "") if p.isdecimal() else (1, 0, p.casefold())
            for p in re.split(r"(\d+)", text) if p]


def is_image(path: Path) -> bool:
    return path.suffix.lower() in IMAGE_EXTS and not path.name.startswith(".") and path.is_file()


def is_video(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_EXTS and not path.name.startswith(".") and path.is_file()


def is_media(path: Path) -> bool:
    return is_image(path) or is_video(path)


def is_sound(path: Path) -> bool:
    return path.suffix.lower() in SOUND_EXTS and not path.name.startswith(".") and path.is_file()


def fold(name: str) -> str:
    """For comparing names.  Korean, or é, can be stored in two ways that look the same."""
    return unicodedata.normalize("NFC", name).casefold()


def sound_for(path: Path | None, name: str = "") -> Path | None:
    """The recording with the same name as a picture, such as cat.mp3 for cat.png.

    With a name, the recording with that name in the folder 'path'.
    """
    if path is None:
        return None
    folder, stem = (path, name) if name else (path.parent, path.stem)
    return _companion(folder, stem, is_sound)


def is_choice_file(path: Path) -> bool:
    return path.suffix.lower() == CHOICE_EXT and not path.name.startswith(".") and path.is_file()


def choices_for(picture: Path) -> Path | None:
    """The text file with the same name as a picture, such as cat.txt for cat.png.

    Also cat.png.txt, which is what Notepad makes when Windows hides the ends of file names.
    """
    return _companion(picture.parent, picture.stem, is_choice_file) \
        or _companion(picture.parent, picture.name, is_choice_file)


def _companion(folder: Path, stem: str, fits) -> Path | None:
    if not folder.is_dir():
        return None
    return next((p for p in sorted(folder.iterdir()) if fold(p.stem) == fold(stem) and fits(p)), None)


def list_media(folder: Path | None) -> list[Path]:
    """Pictures and videos, in the order a person expects (2 before 10)."""
    if not folder or not folder.is_dir():
        return []
    return sorted((p for p in folder.iterdir() if is_media(p)), key=lambda p: natural_key(p.name))


def files_in(folder: Path | None) -> list[Path]:
    """The files in a folder, and then those in the folders inside it.  Hidden ones and links to folders are left out."""
    out, todo = [], [folder] if folder and folder.is_dir() else []
    while todo:
        for p in sorted(todo.pop(0).iterdir(), key=lambda p: natural_key(p.name)):
            if p.name.startswith("."):
                continue
            if not p.is_dir():
                out.append(p)
            elif not p.is_symlink():
                todo.append(p)
    return out


def samples_folder() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "samples"


def question_folders_in(folder: Path) -> list[Path]:
    """The folder itself when it has pictures, and otherwise the folders with pictures inside it."""
    def has_pictures(d: Path) -> bool:
        return any(is_media(p) or (p.is_dir() and points_of(p.name)) for p in d.iterdir())
    if has_pictures(folder):
        return [folder]
    return sorted((p for p in folder.iterdir() if p.is_dir() and has_pictures(p)), key=lambda p: natural_key(p.name))


def list_images(folder: Path | None) -> list[Path]:
    return [p for p in list_media(folder) if is_image(p)]


def looks_automatic(stem: str) -> bool:
    """True for names made by cameras, phones and web sites, which are not answers."""
    s = stem.strip()
    return bool(
        re.fullmatch(r"(?i)(img|dsc|dscn|dscf|pxl|p|image|photo|picture|pic|screenshot|screen shot"
                     r"|download|images|unnamed|untitled|wx_camera|mmexport)[\s_-]*[\d\s_().,:-]*"
                     r"(at)?[\d\s_().,:-]*", s)
        or re.fullmatch(r"\d{5,}[\d_-]*", s)
        or re.fullmatch(r"(?i)[0-9a-f]{8}(-?[0-9a-f]{4}){3}-?[0-9a-f]{12}", s)
        or re.fullmatch(r"(?i)(?=.*\d)(?=.*[a-f])[0-9a-f]{12,}", s)
    )


_COPY = re.compile(r"(?i)(\s*\(\d+\)|\s+-\s+copy|\s+copy)+$")

def answer_text(stem: str, siblings: list[str] | None = None) -> str:
    """File name -> answer, or '' when the name is not something a person typed."""
    if len(stem.strip()) > 1 and looks_automatic(stem):
        return ""
    text = _COPY.sub("", unicodedata.normalize("NFC", stem))
    numbered = re.fullmatch(r"(.*?[^\W\d])[_-]?\d+", text)  # cat1, cat2 / cat_1, cat_2
    if numbered and siblings:
        base = numbered[1].casefold()
        same = [s for s in siblings
                if (m := re.fullmatch(r"(.*?[^\W\d])[_-]?\d+", _COPY.sub("", s)))
                and m[1].casefold() == base]
        if len(same) > 1:
            text = numbered[1]
    text = re.sub(r"^\d+\s*[._)\-]\s*(?=\D)", "", text)  # "1. cat", "02 - cat"
    return " ".join(text.replace("_", " ").split())


def hint_text(answer: str, step: int) -> str:
    """The answer with only the first letters of each word: step 1 'a t _ _ _ _', step 2 'a t i _ _ _'.

    The last letter of a word is never given away.  A word of one letter stays hidden, except 'a' and 'I'.
    """
    words = []
    for word in answer.split():
        letters = [i for i, c in enumerate(word) if c.isalnum()]
        shown = set(letters[:min(step, len(letters) - 1)])
        if word in ("a", "A", "I"):
            shown = set(letters)
        words.append("\u00a0".join(c if i in shown or not c.isalnum() else "_" for i, c in enumerate(word)))
    return "   ".join(words)


def fill_sentence(sentence: str, answer: str) -> str:
    """'It is ___.' + 'a tiger' -> 'It is a tiger.'  Without an answer the gap stays open."""
    gap = re.search(r"_{2,}", sentence)
    if gap and len(answer.split()) > 1:
        start, end = sentence[:gap.start()].strip(), sentence[gap.end():].strip(" .!?")
        if (start or end) and re.fullmatch(rf"{re.escape(start)}\b.*{re.escape(end)}[ .!?]*", answer, re.IGNORECASE):
            return answer       # it is the whole sentence already
    if not gap:
        return f"{sentence} {answer}".strip()
    return sentence[:gap.start()] + (answer or "_____") + sentence[gap.end():]


def icon_label(path: Path) -> str:
    """'a.png' -> 'A', 'ㄱ.png' -> 'ㄱ', '07.png' -> '7', 'Default.png' -> 'default', and '' for any other name."""
    stem = path.stem.strip()
    if stem.casefold() == DEFAULT_ICON:
        return DEFAULT_ICON
    if re.fullmatch(r"[A-Za-z]", stem):
        return stem.upper()
    stem = unicodedata.normalize("NFC", stem)
    stem = _KOREAN_PARTS.get(stem, stem)
    if len(stem) == 1 and stem in KOREAN + SYLLABLES:
        return stem
    return str(int(stem)) if re.fullmatch(r"0*[1-9][0-9]?", stem) else ""


def sound_event(path: Path) -> str:
    """'correct.mp3', 'Correct 2.wav' -> 'correct', and '' for a name that is not used."""
    m = re.fullmatch(r"([a-z]+)[\s_-]*(\d*|\(\d+\))", path.stem.strip().casefold())
    return m[1] if m and m[1] in SOUND_EVENTS else ""


def points_of(folder_name: str) -> int:
    """'200', '$200' or '200 points' -> 200; anything else -> 0."""
    m = re.fullmatch(r"(?i)\s*\$?\s*(\d{1,5})\s*(points?|pts)?\s*", folder_name)
    return int(m[1]) if m else 0


def safe_name(text: str) -> str:
    """A name that both Windows and Linux accept."""
    name = re.sub(r'[?*"<>]', "", text)
    name = " ".join(re.sub(r"[:/\\|\x00-\x1f]", " - ", name).split())[:100].strip(" .")
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name):
        name += "_"
    return name or tr("Untitled")


def free_path(folder: Path, name: str) -> Path:
    """A path in folder that does not exist yet: 'name', 'name (2)', ..."""
    target = folder / name
    stem, suffix, n = target.stem, target.suffix, 2
    if target.name != stem + suffix or suffix.lower() not in IMAGE_EXTS | VIDEO_EXTS:
        stem, suffix = name, ""
    while target.exists():
        target = folder / f"{stem} ({n}){suffix}"
        n += 1
    return target


# --------------------------------------------------------------------- data

@dataclass
class Settings:
    board: str = "letters"
    tiles: int = 0                 # 0 = one per picture
    scramble: bool = False         # mix up the labels on the board
    fixed_order: bool = False      # the questions as they are in the list, and not at random
    teams: list[str] = field(default_factory=lambda: ["Team 1", "Team 2"])
    chance_reward: int = 60
    chance_special: int = 25
    chance_bad: int = 15
    max_points: int = 5            # for effects without a number; 0 = show no points
    wrong_loses: bool = True       # Jeopardy only
    timer: int = 10
    theme: str = "Sky"
    sound: bool = True
    icon_labels: bool = False      # write the letter on pictures that replace one, such as A.png
    box_labels: bool = False       # write "?" on the pictures of the mystery boxes
    choices: bool = True           # multiple choice, where a picture has a text file
    hints: bool = True             # the Hint button
    sentences: bool = True         # sentence practice, where a question has a sentence
    recordings: bool = True        # play recordings by themselves; the buttons are always there
    after_correct: str = "boxes"   # see AFTER_CORRECT
    final_round: bool = True       # Jeopardy only
    winner_screen: bool = True     # Jeopardy only: podium and confetti
    group: str = ""                # on the list of games, such as "Grade 3"
    student_class: str = ""        # class list for the student picker, "" = no picker
    questions: dict = field(default_factory=dict)  # folder -> {"text", "sentence", "use", "choices"}
    answers: dict = field(default_factory=dict)    # "folder/file" -> str
    effects: dict = field(default_factory=dict)    # "kind/file" -> {"action": str, "amount": int}

    @classmethod
    def from_dict(cls, data) -> "Settings":
        """Accept anything found in game.json; ignore what makes no sense."""
        out = cls()
        if not isinstance(data, dict):
            return out
        for f in fields(cls):
            value, default = data.get(f.name), getattr(out, f.name)
            if type(value) is type(default):
                setattr(out, f.name, value)
        if out.after_correct not in AFTER_CORRECT or "after_correct" not in data:
            out.after_correct = "effect" if data.get("mystery") is False else "boxes"     # as version 0.1.0 saved it
        if out.board not in BOARDS:
            out.board = "letters"
        out.tiles = min(max(out.tiles, 0), 60)
        out.max_points = min(max(out.max_points, 0), 100)
        out.timer = min(max(out.timer, 3), 300)
        for name in ("chance_reward", "chance_special", "chance_bad"):
            setattr(out, name, min(max(getattr(out, name), 0), 100))
        out.teams = [t for t in out.teams if isinstance(t, str) and t.strip()][:6]
        out.teams += [f"Team {i}" for i in range(len(out.teams) + 1, 3)]     # at least two
        out.questions = {k: v for k, v in out.questions.items() if isinstance(v, dict)}
        out.effects = {k: v for k, v in out.effects.items() if isinstance(v, dict)}
        out.answers = {k: v for k, v in out.answers.items() if isinstance(v, str)}
        return out


def style_of(settings: Settings) -> str:
    """The ready-made style these options are the same as, or '' for the teacher's own mix."""
    return next((name for name, options in STYLES.items()
                 if all(getattr(settings, k) == v for k, v in options.items())), "")


def use_style(settings: Settings, name: str) -> None:
    for option, value in STYLES[name].items():
        setattr(settings, option, value)


@dataclass
class Picture:
    path: Path | None        # None in a question that is only text
    answer: str
    sound: Path | None = None
    points: int = 0          # 0 = none
    choices: list[Choice] = field(default_factory=list)
    from_others: bool = False    # the choices are the answers of the other pictures
    key: str = ""                # what the app calls it in game.json and in unfinished games
    source: object = None        # where it is in questions.txt

    @property
    def solution(self) -> str:
        """What the game shows as the answer: the right choice, or else the answer of the picture."""
        return next((c.text for c in self.choices if c.right), self.answer)


@dataclass
class QuestionFolder:
    path: Path
    text: str
    use: bool
    pictures: list[Picture]
    sentence: str = ""       # such as "It is ___."
    sound: Path | None = None
    make_choices: bool = False   # from the answers of the other pictures
    category: str = ""           # for Jeopardy; without one, the question is the category
    source: object = None        # where it is in questions.txt

    @property
    def heading(self) -> str:
        return self.category or self.text


@dataclass
class Effect:
    kind: str                # reward / special / bad
    path: Path | None
    title: str
    action: str
    amount: int | None       # None = the game picks a number


class GameFolder:
    """One game on disk, with the names of folders and files as questions and answers."""

    text_file: Path | None = None          # questions.txt, in a game that has one
    format = 1                             # goes up when the layout of a game changes

    def __init__(self, path):
        self.path = Path(path)
        self.settings_error = ""
        self.too_new = False           # made with a later version of the app, so nothing may be changed
        self.settings = self._load()

    @property
    def name(self) -> str:
        return self.path.name

    def _load(self) -> Settings:
        file = self.path / SETTINGS_FILE
        try:
            data = json.loads(file.read_text(encoding="utf-8-sig"))
            self.too_new = is_too_new(data)
            return Settings.from_dict(data)
        except FileNotFoundError:
            return Settings()
        except (OSError, ValueError) as err:
            self.settings_error = tr("game.json could not be read ({error}). Standard options are used.", error=err)
            return Settings()

    def saved_settings(self) -> dict:
        """What goes into game.json."""
        return {"format": self.format} | asdict(self.settings)

    def _allow_changes(self) -> None:
        if self.too_new:
            raise OSError(tr("This game was made with a newer version of the program. Update the program to change it."))

    def save(self) -> None:
        self._allow_changes()
        file = self.path / SETTINGS_FILE
        if self.settings_error and file.exists():  # keep the damaged file for the teacher
            shutil.copy2(file, free_path(self.path, "game.json.damaged"))
            self.settings_error = ""
        temp = file.with_suffix(".tmp")
        temp.write_text(json.dumps(self.saved_settings(), indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(temp, file)

    # -- an unfinished game
    def save_progress(self, state: dict | None) -> None:
        """Keep the state of a game for later; None forgets it.  A read-only folder is no problem."""
        file = self.path / PROGRESS_FILE
        try:
            if state is None:
                file.unlink(missing_ok=True)
            else:
                temp = file.with_suffix(".tmp")
                temp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
                os.replace(temp, file)
        except OSError:
            pass

    def load_progress(self) -> dict | None:
        try:
            state = json.loads((self.path / PROGRESS_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return state if isinstance(state, dict) else None

    # -- folders
    def folder(self, which: str) -> Path | None:
        if not self.path.is_dir():
            return None
        found = [p for p in self.path.iterdir()
                 if p.is_dir() and p.name.replace("_", " ").casefold() in _ALIASES[which]]
        return min(found, key=lambda p: (p.name != which, p.name)) if found else None

    def folder_path(self, which: str) -> Path:
        """Where the folder is, or will be."""
        return self.folder(which) or self.path / which

    def ensure_folder(self, which: str) -> Path:
        folder = self.folder(which)
        if folder is None:
            if which == QUESTIONS and self.question_dirs():
                return self.path   # questions sit directly in the game folder
            folder = self.path / which
            folder.mkdir(parents=True, exist_ok=True)
        return folder

    def question_dirs(self) -> list[Path]:
        root = self.folder(QUESTIONS)
        if root is None:
            effects = {self.folder(w) for w in (REWARDS, SPECIAL, BAD, ICONS, BOXES, EFFECT_SOUNDS)}
            dirs = [p for p in self.path.iterdir() if p.is_dir() and p not in effects] \
                if self.path.is_dir() else []
        else:
            dirs = [p for p in root.iterdir() if p.is_dir()]
        return sorted((d for d in dirs if not d.name.startswith((".", "__"))),
                      key=lambda p: natural_key(p.name))

    # -- contents
    def questions(self) -> list[QuestionFolder]:
        return [read_question_folder(d, self.settings.questions.get(d.name, {}), self.settings.answers)
                for d in self.question_dirs()]

    def key(self, picture: Path) -> str:
        """The name of a question picture in game.json: 'question/picture' or 'question/200/picture'."""
        root = self.folder(QUESTIONS) or self.path
        return picture.relative_to(root).as_posix()

    def effects(self, kind: str) -> list[Effect]:
        out = []
        for p in self.effect_media(kind):
            effect = parse_effect(kind, p)
            saved = self.settings.effects.get(self.effect_key(kind, p), {})
            allowed = {"reward": {"gain"}, "special": SPECIAL_ACTIONS, "bad": BAD_ACTIONS}[kind]
            if saved.get("action") in allowed:
                effect.action = saved["action"]
            if type(saved.get("amount")) is int:
                effect.amount = saved["amount"] if saved["amount"] > 0 else None
            out.append(effect)
        return out

    def extra_image(self, stem: str) -> Path | None:
        """background.* or cover.*"""
        return next((p for p in list_images(self.extra_folder()) if p.stem.casefold() == stem), None)

    def extra_folder(self) -> Path:
        return self.path

    def effect_media(self, kind: str) -> list[Path]:
        return sorted(filter(is_media, files_in(self.folder(KIND_FOLDER[kind]))), key=lambda p: natural_key(p.name))

    def effect_folders(self, kind: str) -> list[Path]:
        return [f for f in (self.folder(KIND_FOLDER[kind]),) if f]

    def effect_key(self, kind: str, picture: Path) -> str:
        """The name of a reward or effect in game.json: 'reward/Coin.png' or 'reward/gold/Coin.png'."""
        folder = next((f for f in self.effect_folders(kind) if f in picture.parents), picture.parent)
        return f"{kind}/{picture.relative_to(folder).as_posix()}"

    def effect_recording(self, picture: Path | None) -> Path | None:
        """The recording that goes with a reward or effect picture."""
        return sound_for(picture)

    def set_effect_recording(self, picture: Path, source: Path) -> None:
        self.set_sound(picture.parent, picture.stem, source)

    def icons(self, which: str = ICONS) -> tuple[dict[str, Path], list[Path]]:
        """Pictures by letter, number or 'default', and those with a name that is not used."""
        named, unused = {}, []
        for p in filter(is_image, files_in(self.folder(which))):
            label = icon_label(p)
            if label and (which == ICONS or label in BOX_LABELS):
                named.setdefault(label, p)
            else:
                unused.append(p)
        return named, unused

    def effect_sounds(self) -> tuple[dict[str, list[Path]], list[Path]]:
        """The teacher's own sound effects by name, and files with a name that is not used."""
        named, unused = {}, []
        for p in files_in(self.folder(EFFECT_SOUNDS)):
            if is_sound(p):
                event = sound_event(p)
                named.setdefault(event, []).append(p) if event else unused.append(p)
        return named, unused

    def make_default_icon(self, which: str, picture: Path) -> None:
        """Rename a picture to 'default'; an earlier default is kept under another name."""
        for old in filter(is_image, files_in(self.folder(which))):
            if icon_label(old) == DEFAULT_ICON and old != picture:
                old.rename(free_path(old.parent, "old default" + old.suffix))
        picture.rename(picture.with_name(DEFAULT_ICON + picture.suffix))

    def cover(self) -> Path | None:
        return self.extra_image("cover") or next(
            (pic.path for q in self.questions() for pic in q.pictures if pic.path and is_image(pic.path)), None)

    def picture_count(self) -> int:
        """How many things there are to ask, with or without a picture."""
        return sum(len(q.pictures) for q in self.questions() if q.use)

    def size_text(self) -> str:
        """'12 pictures, 3 text questions'"""
        found = [p for q in self.questions() if q.use for p in q.pictures]
        text = sum(p.path is None for p in found)
        parts = [pictures_text(len(found) - text)] if text < len(found) or not found else []
        return ", ".join(parts + ([text_questions(text)] if text else []))

    def problems(self) -> list[str]:
        out = [self.settings_error] if self.settings_error else []
        if self.too_new:
            out.append(tr("This game was made with a newer version of the program. Some things may be missing here."))
        questions = self.questions()
        if not any(q.pictures for q in questions if q.use):
            out.append(self._nothing_to_play())
        empty = [q.text for q in questions if q.use and not q.pictures]
        if empty and len(empty) < len(questions):
            out.append(tr("No pictures yet in: {names}", names=", ".join(empty)))
        out += self._file_problems(questions)
        alone = [q.text for q in questions if q.use and q.make_choices and self.settings.choices and q.pictures
                 and not any(p.choices for p in q.pictures)]
        if alone:
            out.append(tr("Choices from the other pictures need at least two different answers: {names}",
                          names=", ".join(alone)))
        if self.settings.board == "jeopardy":
            groups: dict[str, list[Picture]] = {}
            for q in questions:
                if q.use and q.pictures:
                    groups.setdefault(q.heading, []).extend(q.pictures)
            loose = [name for name, pictures in groups.items()
                     if any(p.points for p in pictures) and any(not p.points for p in pictures)]
            if loose:
                out.append(tr("Some pictures have no points and are left out of the Jeopardy board: {names}",
                              names=", ".join(loose)))
            if len(groups) > 6:
                out.append(tr("A Jeopardy board has room for 6 categories. Untick the ones you do not need, "
                           "or the game picks 6 for you."))
        skipped = [p.name for d in self._picture_folders() + [self.folder(w) for w in (REWARDS, SPECIAL, BAD)]
                   for p in files_in(d) if p.suffix.lower() in UNSUPPORTED_EXTS]
        if skipped:
            out.append(tr("These pictures cannot be shown. Save them as JPG or PNG: {names}",
                          names=", ".join(skipped[:5]) + (" ..." if len(skipped) > 5 else "")))
        return out

    def check(self) -> list[tuple[str, list[str]]]:
        """Everything to look at before class: titles, each with a list."""
        questions = self.questions()
        silent = [q.text + (f"  ({p.path.name})" if p.path else "") for q in questions if q.use
                  for p in q.pictures if not p.solution]
        found = [(tr("To repair or to look at"), self.problems()),
                 (tr("Without an answer"), silent),
                 (tr("Recordings that are not used"), [p.name for p in self.unused_recordings()]),
                 (tr("Not ticked, so not in the game"), [q.text for q in questions if not q.use])]
        return [(title, lines) for title, lines in found if lines]

    def unused_recordings(self) -> list[Path]:
        """Recordings that have the name of nothing."""
        out = []
        for d in self.question_dirs():
            for folder in [d] + [s for s in d.iterdir() if s.is_dir() and points_of(s.name)]:
                stems = {fold(p.stem) for p in list_media(folder)} | ({"question"} if folder == d else set())
                out += [p for p in sorted(folder.iterdir()) if is_sound(p) and fold(p.stem) not in stems]
        return out

    def _nothing_to_play(self) -> str:
        return tr("Add at least one question with a picture or video before playing.")

    def _picture_folders(self) -> list[Path]:
        return self.question_dirs()

    def _file_problems(self, questions: list[QuestionFolder]) -> list[str]:
        unclear = [p.path.stem + CHOICE_EXT for q in questions if q.use for p in q.pictures
                   if self.settings.choices and not any(c.right for c in p.choices) and choices_for(p.path)]
        if not unclear:
            return []
        return [tr("Multiple choice needs two lines or more, with a * in front of the right one: {names}",
                   names=", ".join(unclear[:5]) + (" ..." if len(unclear) > 5 else ""))]

    # -- changes that the editor makes.  A game with a questions.txt has its own version of all of these.
    def new_question(self, text: str) -> int:
        """Returns where the question is in questions()."""
        return self._position(self.add_question(text))

    def import_question(self, source: Path) -> int:
        """A folder of pictures becomes a question."""
        return self._position(self.import_question_folder(source))

    def _position(self, folder: Path) -> int:
        return self.question_dirs().index(folder)

    def edit_question(self, q: QuestionFolder, name: str, value) -> None:
        """name is 'text', 'sentence', 'use', 'category' or 'choices' (those of the other pictures)."""
        self.settings.questions.setdefault(q.path.name, {})[name] = value
        self.save()

    def edit_answer(self, picture: Picture, text: str) -> None:
        self.settings.answers[picture.key] = text
        self.save()

    def edit_choices(self, picture: Picture, choices: list[Choice]) -> None:
        self.set_choices(picture.path, choices)

    def choice_file(self, picture: Picture) -> Path | None:
        return choices_for(picture.path)

    def import_choices(self, picture: Picture, source: Path) -> None:
        self.add_choice_file(picture.path, source)

    def record(self, q: QuestionFolder, picture: Picture | None, source: Path) -> None:
        """Use a sound file as the recording of a picture, or of the question itself."""
        if picture:
            self.set_sound(picture.path.parent, picture.path.stem, source)
        else:
            self.set_sound(q.path, "question", source)

    def forget_recording(self, sound: Path) -> None:
        """The file is in the recycle bin."""

    def add_pictures(self, q: QuestionFolder, files, points: int = 0) -> int:
        return self.add_media(self._points_folder(q, points), files)

    def _points_folder(self, q: QuestionFolder, points: int) -> Path:
        if not points:
            return q.path
        folder = next((p.path.parent for p in q.pictures if p.points == points), q.path / str(points))
        folder.mkdir(exist_ok=True)
        return folder

    def paste_picture(self, q: QuestionFolder, points: int, answer: str, save) -> None:
        """save(path) writes the picture."""
        save(self.new_picture_path(self._points_folder(q, points), answer, True))
        self.save()

    def files_of(self, picture: Picture) -> list[Path]:
        """What goes to the recycle bin with a picture: the recording and the choices, unless another one uses them."""
        path = picture.path
        if any(is_media(p) and p != path and fold(p.stem) == fold(path.stem) for p in path.parent.iterdir()):
            return [path]
        return [p for p in (path, sound_for(path), choices_for(path)) if p]

    def files_of_question(self, q: QuestionFolder) -> list[Path]:
        return [q.path]

    def forget_picture(self, picture: Picture) -> None:
        """Its files are in the recycle bin."""

    def forget_question(self, q: QuestionFolder) -> None:
        """Its files are in the recycle bin."""

    # -- changes to the folders
    def add_question(self, text: str) -> Path:
        folder = free_path(self.ensure_folder(QUESTIONS), safe_name(text))
        folder.mkdir(parents=True)
        if self.settings.board == "jeopardy":
            for points in JEOPARDY_POINTS:
                (folder / str(points)).mkdir()
        if folder.name != text.strip():
            self.settings.questions.setdefault(folder.name, {})["text"] = text.strip()
            self.save()
        return folder

    def import_question_folder(self, source: Path) -> Path:
        folder = free_path(self.ensure_folder(QUESTIONS), source.name)
        folder.mkdir(parents=True)
        self.add_media(folder, list_media(source))
        recording = sound_for(source, "question")
        if recording:
            shutil.copy2(recording, folder / recording.name)
        for sub in source.iterdir():
            if sub.is_dir() and points_of(sub.name):
                (folder / sub.name).mkdir()
                self.add_media(folder / sub.name, list_media(sub))
        return folder

    def set_points(self, question: QuestionFolder, picture: Picture, points: int) -> None:
        """Move a picture to the folder for these points (0 = out of the points folders)."""
        target = question.path
        if points:
            target = next((s for s in sorted(question.path.iterdir())
                           if s.is_dir() and points_of(s.name) == points), question.path / str(points))
            target.mkdir(exist_ok=True)
        if picture.path.parent == target:
            return
        old_key = self.key(picture.path)
        new = free_path(target, picture.path.name)
        picture.path.rename(new)
        choices = choices_for(picture.path)
        if picture.sound:
            picture.sound = picture.sound.rename(new.with_suffix(picture.sound.suffix))
        if choices:
            choices.rename(new.with_suffix(CHOICE_EXT))
        picture.path, picture.points = new, points
        if old_key in self.settings.answers:
            self.settings.answers[self.key(new)] = self.settings.answers.pop(old_key)
            self.save()

    @staticmethod
    def add_media(folder: Path, files) -> int:
        """Copy pictures and videos together with their recordings and choices.  Returns how many files were taken."""
        files = [Path(f) for f in files]
        count, copied = 0, set()
        for f in files:
            if is_media(f):
                target = free_path(folder, f.name)
                shutil.copy2(f, target)
                recording = sound_for(f)
                if recording:
                    shutil.copy2(recording, target.with_suffix(recording.suffix))
                    copied.add(recording)
                choices = choices_for(f)
                if choices:
                    shutil.copy2(choices, target.with_suffix(CHOICE_EXT))
                count += 1
        for f in files:
            if is_sound(f) and f not in copied:   # a recording for a picture that is here already
                GameFolder.set_sound(folder, f.stem, f)
                count += 1
        return count

    def add_sample_effects(self) -> None:
        """Copy the rewards, special effects and bad effects of the Jeopardy sample."""
        sample = open_game(next(iter(sorted(samples_folder().glob("*Jeopardy"))), samples_folder()))
        for which in (REWARDS, SPECIAL, BAD):
            self.add_media(self.ensure_folder(which), list_media(sample.folder(which)))

    def add_effects(self, kind: str, files) -> int:
        return self.add_media(self.ensure_folder(KIND_FOLDER[kind]), files)

    def new_picture_path(self, folder: Path, name: str, question: bool) -> Path:
        """Where to save a picture that has no file yet.  Keeps an answer with letters a file cannot have."""
        name = " ".join(name.split()) or "picture"
        path = free_path(folder, safe_name(name) + ".png")
        if question and name != "picture" and answer_text(path.stem) != name:
            self.settings.answers[self.key(path)] = name
        return path

    @staticmethod
    def set_choices(picture: Path, choices: list[Choice]) -> None:
        write_choices(choices_for(picture) or picture.with_suffix(CHOICE_EXT), choices)

    @staticmethod
    def add_choice_file(picture: Path, source: Path) -> None:
        """Copy a text file as the choices of a picture, instead of earlier ones."""
        target = choices_for(picture) or picture.with_suffix(CHOICE_EXT)
        if not (target.exists() and target.samefile(source)):
            shutil.copy2(source, target)

    @staticmethod
    def set_sound(folder: Path, stem: str, source: Path) -> None:
        """Use a sound file as the recording with this name, instead of an earlier one."""
        folder.mkdir(parents=True, exist_ok=True)
        old, target = sound_for(folder, stem), folder / (stem + source.suffix.lower())
        if old and old.exists() and source.exists() and old.samefile(source):
            return
        shutil.copy2(source, target)
        if old and old.exists() and not old.samefile(target):
            old.unlink()


def read_question_folder(d: Path, saved: dict, all_answers: dict) -> QuestionFolder:
    """A folder of pictures, with its options and the answers that are not the same as the file names."""
    text = saved.get("text")
    folders = [(0, d)] + sorted(
        ((points_of(s.name), s) for s in d.iterdir() if s.is_dir() and points_of(s.name)),
        key=lambda item: (item[0], item[1].name))
    files = [(points, p) for points, f in folders for p in list_media(f)]
    stems = [p.stem for _, p in files]
    pictures = []
    for points, p in files:
        key = p.relative_to(d.parent).as_posix()
        answer = all_answers.get(key, answer_text(p.stem, stems))
        pictures.append(Picture(p, answer, sound_for(p), points, read_choices(choices_for(p), answer), key=key))
    make_choices = saved.get("choices") is True
    for pic in pictures if make_choices else []:
        if not choices_for(pic.path):
            use_other_answers(pic, pictures)
    return QuestionFolder(d, text if isinstance(text, str) and text else unicodedata.normalize("NFC", d.name),
                          saved.get("use") is not False, pictures,
                          saved["sentence"] if isinstance(saved.get("sentence"), str) else "",
                          sound_for(d, "question"), make_choices)


def use_other_answers(picture: Picture, pictures: list[Picture]) -> None:
    picture.choices = choices_from([p.answer for p in pictures], picture.answer)
    picture.from_others = bool(picture.choices)


def is_too_new(data) -> bool:
    """For what is in game.json."""
    from .textgame import TextGame
    return isinstance(data, dict) and type(data.get("format")) is int and data["format"] > TextGame.format


def open_game(path: Path) -> GameFolder:
    """A game of either kind."""
    from .textgame import TextGame, text_file_in
    return TextGame(path) if text_file_in(Path(path)) else GameFolder(path)


def parse_effect(kind: str, path: Path) -> Effect:
    default = {"reward": "gain", "special": "auto", "bad": "lose"}[kind]
    stem = _COPY.sub("", path.stem)
    if looks_automatic(path.stem):
        return Effect(kind, path, "", default, None)
    text = " ".join(stem.replace("_", " ").split())
    action = next((a for a, words in _KEYWORDS.get(kind, [])
                   if re.search(rf"(?i)(?<!\w)({words})(?!\w)", text)), default)
    unit = r"(?:\s*(?:xp|points?|pts?|coins?))?"
    number = re.search(rf"(?i)(?:^|\s)[+-]?(\d{{1,4}}){unit}(?=\s|$|!)", text)
    title = text
    if kind != "special":
        title = re.sub(rf"(?i)(?:^|\s|-)[+-]?\d{{1,4}}{unit}$", "", text).strip(" -") or text
    return Effect(kind, path, title, action, int(number[1]) if number and int(number[1]) else None)


# ------------------------------------------------------------- many games

class Library:
    """The folder that holds all games, plus games kept elsewhere."""

    def __init__(self, root: Path, config_file: Path):
        self.config_file = Path(config_file)
        try:
            data = json.loads(self.config_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        self.first_run = not data
        data = data if isinstance(data, dict) else {}
        self.root = Path(data["root"]) if isinstance(data.get("root"), str) else Path(root)
        self.linked = [Path(p) for p in data.get("linked", []) if isinstance(p, str)]
        self.language = data["language"] if isinstance(data.get("language"), str) else "en"
        self.use_emojis = data.get("emojis") is not False                  # in the picture library
        self.use_games = data.get("pictures_of_games") is not False
        removed = data.get("removed_emojis")
        self.removed_emojis = {n for n in (removed if isinstance(removed, list) else []) if isinstance(n, str)}
        lists = data.get("classes")
        self.classes: dict[str, list[str]] = {
            name: [s for s in students if isinstance(s, str)]
            for name, students in (lists if isinstance(lists, dict) else {}).items() if isinstance(students, list)}

    def save(self) -> None:
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        self.config_file.write_text(json.dumps({"root": str(self.root), "linked": [str(p) for p in self.linked],
                                                "classes": self.classes, "language": self.language,
                                                "emojis": self.use_emojis, "pictures_of_games": self.use_games,
                                                "removed_emojis": sorted(self.removed_emojis)},
                                               indent=2, ensure_ascii=False),
                                    encoding="utf-8")

    @property
    def pictures_folder(self) -> Path:
        """The teacher's own pictures for every game, see picture_library.py."""
        return self.root / PICTURE_LIBRARY

    def games(self) -> list[GameFolder]:
        inside = [p for p in self.root.iterdir() if p.is_dir() and not p.name.startswith(".")
                  and p.name != PICTURE_LIBRARY] if self.root.is_dir() else []
        paths = {p.resolve(): p for p in inside + [p for p in self.linked if p.is_dir()]}
        return [open_game(p) for p in sorted(paths.values(), key=lambda p: natural_key(p.name))]

    def create(self, name: str, board: str = "letters") -> GameFolder:
        from .textgame import TextGame
        game = TextGame.make(self._new_path(safe_name(name)))
        game.settings.board = board
        game.save()
        return game

    def _new_path(self, name: str) -> Path:
        return free_path(self.root, name + " (2)" if name.casefold() == PICTURE_LIBRARY.casefold() else name)

    def duplicate(self, game: GameFolder) -> GameFolder:
        target = free_path(self.root, tr("{name} copy", name=game.name))
        shutil.copytree(game.path, target, ignore=shutil.ignore_patterns(PROGRESS_FILE))
        return open_game(target)

    def convert(self, game: GameFolder) -> GameFolder:
        """A copy of an older game, with its questions in a text file.  The old one stays as it is."""
        from .textgame import convert
        return convert(game, self._new_path(tr("{name} (new)", name=game.name)))

    def link(self, path: Path) -> GameFolder:
        path = Path(path)
        if path.parent.resolve() != self.root.resolve() and path not in self.linked:
            self.linked.append(path)
            self.save()
        return open_game(path)

    def unlink(self, path: Path) -> None:
        self.linked = [p for p in self.linked if p != path]
        self.save()
