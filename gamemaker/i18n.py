"""The language of the app.  tr("English text") gives the text in the language that was chosen.

What the teacher wrote, and the names of folders such as "Rewards", are never translated.
"""

from __future__ import annotations

from .korean import KOREAN_TEXTS

LANGUAGES = {"en": "English", "ko": "한국어"}
_TEXTS = {"en": {}, "ko": KOREAN_TEXTS}
_current = "en"


def language() -> str:
    return _current


def set_language(code: str) -> None:
    global _current
    _current = code if code in LANGUAGES else "en"


def tr(text: str, **values) -> str:
    """The text in the chosen language, with the values in place of {name}."""
    text = _TEXTS[_current].get(text, text)
    return text.format(**values) if values else text


def pictures(n: int) -> str:
    return tr("{n} picture", n=n) if n == 1 else tr("{n} pictures", n=n)


def text_questions(n: int) -> str:
    return tr("{n} text question", n=n) if n == 1 else tr("{n} text questions", n=n)


def team_name(name: str, number: int) -> str:
    """'Team 1' in the language of the app, as long as the teacher gave it no other name."""
    return tr("Team {n}", n=number) if name in ("", f"Team {number}", f"{number}팀") else name
