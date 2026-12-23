"""Rebuild the sample games from Microsoft's Fluent emoji pictures (MIT License).

Needs Pillow, ffmpeg, and the unpacked npm package @iconify-json/fluent-emoji-flat:
    python tools/make_samples.py path/to/package/icons.json
"""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PIL import Image
from PySide6.QtCore import QByteArray
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gamemaker.library import GameFolder
from gamemaker.textgame import convert

OUT = Path(__file__).resolve().parent.parent / "samples"

ANIMALS = {"a cat": "cat", "a dog": "dog", "a rabbit": "rabbit", "an elephant": "elephant", "a tiger": "tiger",
           "a penguin": "penguin", "a fish": "fish"}
FOOD = {"an apple": "red-apple", "a banana": "banana", "bread": "bread", "cheese": "cheese-wedge", "an egg": "egg",
        "pizza": "pizza"}
WEATHER = {"It is sunny": "sun", "It is raining": "cloud-with-rain", "It is snowing": "cloud-with-snow", "It is cloudy": "cloud",
           "It is windy": "wind-face", "There is a storm": "cloud-with-lightning-and-rain"}
TRANSPORT = {"I go by bus": "bus", "I go by car": "automobile", "I go by bike": "bicycle", "I go by train": "train",
             "I go by taxi": "taxi", "I walk": "person-walking"}
TRAVEL = {"by plane": "airplane", "by ship": "ship", "by helicopter": "helicopter", "by train": "high-speed-train"}
SPORTS = {"football": "soccer-ball", "basketball": "basketball", "tennis": "tennis", "swimming": "person-swimming", "table tennis": "ping-pong"}

REWARDS = {"Coin 1": "coin", "Star 2": "star", "Gift 3": "wrapped-gift", "Diamond 4": "gem-stone", "Trophy 5": "trophy",
           "Rocket 3": "rocket", "Crown 4": "crown"}
SPECIAL = {"Magic swap": "magic-wand", "Sneaky fox - steal 3": "fox", "Dragon battle 5": "dragon",
           "Double rainbow": "rainbow", "Party for everyone 2": "party-popper", "Mystery box": "wrapped-gift",
           "Lucky clover - go again 2": "four-leaf-clover", "Lightning blast 2": "high-voltage"}
BAD = {"Bomb 3": "bomb", "Ghost 2": "ghost", "Tornado - all teams 2": "tornado", "Hungry shark - half": "shark",
       "Sleepy sloth - skip a turn": "sloth"}

GAMES = {
    "Sample 1 - Letters": ({"board": "letters", "theme": "Sky",
                            "questions": {"What animal is this": {"sentence": "It is ___."},
                                          "What food is this": {"sentence": "It is ___."}}},
                           {"What animal is this": ANIMALS, "What food is this": FOOD,
                            "How is the weather": WEATHER}),
    "Sample 2 - Numbers": ({"board": "numbers", "theme": "Purple night"},
                           {"How do you go to school": TRANSPORT, "How do you go to Australia": TRAVEL}),
    "Sample 3 - Jeopardy": ({"board": "jeopardy", "theme": "Quiz show", "teams": ["Team 1", "Team 2", "Team 3"]},
                            {"What animal is this": ANIMALS, "What food is this": FOOD, "How is the weather": WEATHER,
                             "How do you go to school": TRANSPORT,
                             "What sport is this": SPORTS}),
}


def draw(icons, name, target, size=480):
    icon = icons["icons"].get(name) or icons["icons"][icons["aliases"][name]["parent"]]
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">{icon["body"]}</svg>'
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    image.save(str(target))


def animate(icons, work):
    """A bouncing ball as GIF, and a bus driving past as a short video."""
    draw(icons, "soccer-ball", work / "ball.png", 150)
    ball = Image.open(work / "ball.png")
    frames = []
    for i in range(20):
        frame = Image.new("RGBA", (400, 400), "white")
        y = int(240 - 220 * abs(math.sin(math.pi * i / 20)))
        turned = ball.rotate(-18 * i)
        frame.paste(turned, (125, y), turned)
        frames.append(frame.convert("P", palette=Image.ADAPTIVE, colors=32))
    frames[0].save(work / "football.gif", save_all=True, append_images=frames[1:], duration=50, loop=0)
    draw(icons, "bus", work / "bus.png", 240)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0xbfe6ff:s=640x360:r=25:d=4",
                    "-i", str(work / "bus.png"), "-f", "lavfi", "-i", "sine=frequency=110:duration=4",
                    "-filter_complex", "[0]drawbox=y=290:h=70:color=0x666666:t=fill[r];"
                    "[r][1]overlay=x=640-t*220:y=80+4*sin(t*20),format=yuv420p[v];[2]volume=0.3[a]",
                    "-map", "[v]", "-map", "[a]", "-c:v", "libvpx", "-b:v", "400k", "-c:a", "libvorbis",
                    "-shortest", str(work / "I go by bus.webm")], check=True)


CATEGORIES = {"What animal is this": "Animals", "What food is this": "Food", "How is the weather": "Weather",
              "How do you go to school": "Transport", "What sport is this": "Sports"}


def with_questions_file(path):
    """The games are drawn with the older folders, and get the new ones here."""
    old = path.with_name("old " + path.name)
    path.rename(old)
    game = convert(GameFolder(old), path)
    shutil.rmtree(old)
    for q in game.questions():
        if game.settings.board == "jeopardy":
            game.edit_question(q, "category", CATEGORIES[q.text])
        game.edit_question(q, "text", q.text + "?")
    for folder in path.rglob("*"):
        if folder.is_dir() and not any(folder.iterdir()):
            (folder / ".gitkeep").touch()       # git and the program file leave out empty folders


def main():
    app = QGuiApplication([])
    icons = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    shutil.rmtree(OUT, ignore_errors=True)
    for game, (settings, folders) in GAMES.items():
        groups = {f"Questions/{q}": pics for q, pics in folders.items()}
        groups |= {"Rewards": REWARDS, "Special Effects": SPECIAL, "Bad Effects": BAD}
        for folder, pics in groups.items():
            path = OUT / game / folder
            path.mkdir(parents=True)
            for i, (title, name) in enumerate(pics.items()):
                target = path
                if settings["board"] == "jeopardy" and folder.startswith("Questions"):
                    target = path / str(200 * (i % 5 + 1))
                    target.mkdir(exist_ok=True)
                draw(icons, name, target / f"{title}.png")
        (OUT / game / "questionicon").mkdir()
        (OUT / game / "mysterybox").mkdir()
        if settings["board"] == "numbers":
            draw(icons, "balloon", OUT / game / "questionicon/default.png")
            draw(icons, "wrapped-gift", OUT / game / "mysterybox/default.png")
        (OUT / game / "game.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        animate(icons, Path(tmp))
        sports = OUT / "Sample 3 - Jeopardy/Questions/What sport is this/200"
        (sports / "football.png").unlink()
        shutil.copy(Path(tmp) / "football.gif", sports)
        school = OUT / "Sample 2 - Numbers/Questions/How do you go to school"
        (school / "I go by bus.png").unlink()
        shutil.copy(Path(tmp) / "I go by bus.webm", school)
    for game in GAMES:
        with_questions_file(OUT / game)
    (OUT / "PICTURE CREDITS.txt").write_text(
        "The pictures in the sample games are Fluent Emoji, (c) Microsoft Corporation, MIT License.\n"
        "https://github.com/microsoft/fluentui-emoji\n", encoding="utf-8")
    del app


if __name__ == "__main__":
    main()
