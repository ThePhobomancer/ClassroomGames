# Classroom Game Maker

Turns folders of pictures and short videos into classroom games. It runs on Windows and Linux.

| Letters | Numbers | Jeopardy |
|---|---|---|
| ![Board with the letters A to S](docs/images/letters.png) | ![Board with numbers on balloons](docs/images/numbers.png) | ![Jeopardy board with five categories and three teams](docs/images/jeopardy.png) |

## Start

- **Windows:** double-click `ClassroomGameMaker.exe`. Nothing needs to be installed. The first time, Windows
  may show "Windows protected your PC", because the program is not signed. Click **More info**, then **Run anyway**.
- **Linux:** double-click `ClassroomGameMaker`. If nothing happens, open its properties and allow it to run as a
  program (or use `chmod +x ClassroomGameMaker`).
- **From the source code:** `pip install -r requirements.txt`, then `python run.py`.

Three sample games are made at the first start. Games are kept in `Documents/Classroom Games`. Each game is an
ordinary folder, so you can copy it to a USB stick or share it.

## Make a game

![The editor, with a category, its pictures, answers and points](docs/images/editor.png)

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
    questionicon/       default.png  A.png   optional pictures for the letters and numbers
    mysterybox/         default.png  1.png   optional pictures for the three mystery boxes
```

Recordings are optional sound files (MP3, WAV, M4A, OGG) beside the pictures: `by bus.mp3` goes with `by bus.png`,
and `question.mp3` in a question folder is the question itself. A recording beside a reward or effect picture
replaces its sound.

In `questionicon`, the picture named `default` is the normal look of every tile, with the letter or number written
on it. A picture named after a letter or number (`A.png`, `7.png`) replaces that one. An option on the Question
Icons page writes the letter or number on those pictures too.

In `mysterybox`, the picture named `default` is used for all three closed boxes. `1.png`, `2.png` and `3.png` give
each box its own picture.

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

| Question, with a hint | Bad effect |
|---|---|
| ![A tiger under the question "What animal is this", with the hint "It is a t i _ _ _"](docs/images/question.png) | ![A bomb with the text "Oh no! Lose 3 points!"](docs/images/effect.png) |

| | Letters and numbers | Jeopardy |
|---|---|---|
| Teams | none | 2 to 6, with names you choose |
| Points | shown, but the teacher keeps the score | added and taken away automatically |
| Wrong answer | back to the board | the team loses the points and the next team may try |

Extras, each with its own switch under Options:

- **Hints** show the answer letter by letter.
- **Practice sentences:** write `It is ___.` for a question, and the answer goes into the gap.
- **Mystery boxes:** after a correct answer the team opens one of three boxes. They hide a reward, a special effect
  and a bad effect.
- **Final round** (Jeopardy): every team bets points on one last question, which was not on the board. A team that is
  behind can still bet as much as the best tile.

**Student picker:** add a class under **Class lists**, choose it on the start screen, and press **Pick a student**.
Nobody is picked twice before everybody had a turn. The names stay on your computer.

| Mystery boxes | Final round | Student picker |
|---|---|---|
| ![Three mystery boxes with their own pictures: a diamond, a gift and a crown](docs/images/mystery.png) | ![Three teams place their bets](docs/images/final-round.png) | ![A wheel with the names of students](docs/images/student-picker.png) |

Keys: a letter or number opens that tile, `Space` shows the answer, `C` correct, `X` wrong, `T` timer, `H` hint, `F2` pick a student,
`Ctrl+Z` undo, `F11` full screen.

## For developers

- `gamemaker/library.py` reads game folders, `engine.py` has the rules; neither needs a screen.
  `play.py` and `editor.py` are the screens.
- Tests: `pip install pytest pillow`, then `python -m pytest`.
- Build the double-click program: `pip install pyinstaller`, then `python tools/build.py` on the system you
  want it for.

The sample pictures are Fluent Emoji by Microsoft, MIT License.
