# Classroom Game Maker

Turns folders of pictures and short videos into classroom games. It runs on Windows and Linux.

## Start

- **Windows:** double-click `ClassroomGameMaker.exe`. Nothing needs to be installed. The first time, Windows
  may show "Windows protected your PC", because the program is not signed. Click **More info**, then **Run anyway**.
- **Linux:** double-click `ClassroomGameMaker`. If nothing happens, open its properties and allow it to run as a
  program (or use `chmod +x ClassroomGameMaker`).
- **From the source code:** `pip install -r requirements.txt`, then `python run.py`.

Three sample games are made at the first start. Games are kept in `Documents/Classroom Games`. Each game is an
ordinary folder, so you can copy it to a USB stick or share it.

## Make a game

Click **New game** and drag in your pictures, or make the folders yourself:

```
Unit 4 Transport/
    Questions/
        How do you go to school/       the question, shown exactly like this
            by bus.png                 the file name is the possible answer
            by train.mp4
        Are you a boy or a girl/
    Rewards/            Coin 3.png     a number sets the points
    Special Effects/    Steal 2.png    a word such as steal, swap, battle or double sets the effect
    Bad Effects/        Bomb 3.png
    questionicon/       A.png  B.png   optional pictures for the letters and numbers
```

A picture in `questionicon` named after a letter or number (`A.png`, `7.png`) replaces it on the board. A picture
with any other name (`ball.png`) becomes the button for the other tiles, with the letter or number written on it.

For **Jeopardy**, each folder is a category, with a folder for each number of points:

```
    Questions/
        What animal is this/
            200/    tiger.png  pig.png  lion.png      one is picked at random
            400/    penguin.png
```

- Every new game picks pictures at random. When there are more folders than the board needs, it picks folders too.
- Pictures: JPG, PNG, GIF, WEBP, BMP, SVG, TIFF. Animated GIF and WEBP files move.
- Videos: MP4, MOV, WEBM, MKV, AVI, WMV, MPG. Click a video to pause it or play it again.
- Windows does not allow `?` in folder names. To show one, type it in the question box in the editor. A folder
  made on Linux with `?` in its name cannot be copied to Windows.
- Answers and effects can also be changed in the editor, without renaming files.

## Play

| | Letters and numbers | Jeopardy |
|---|---|---|
| Teams | none | 2 to 6, with names you choose |
| Points | shown, but the teacher keeps the score | added and taken away automatically |
| Wrong answer | back to the board | the team loses the points and the next team may try |

Keys: a letter or number opens that tile, `Space` shows the answer, `C` correct, `X` wrong, `T` timer,
`Ctrl+Z` undo, `F11` full screen.

## For developers

- `gamemaker/library.py` reads game folders, `engine.py` has the rules; neither needs a screen.
  `play.py` and `editor.py` are the screens.
- Tests: `pip install pytest pillow`, then `python -m pytest`.
- Build the double-click program: `pip install pyinstaller`, then `python tools/build.py` on the system you
  want it for.

The sample pictures are Fluent Emoji by Microsoft, MIT License.
