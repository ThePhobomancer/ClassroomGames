# Classroom Game Maker

Turns folders of pictures and short videos into classroom games. It runs on Windows and Linux.

| Letters | Numbers | Jeopardy |
|---|---|---|
| ![Board with the letters A to S](docs/images/letters.png) | ![Board with numbers on balloons](docs/images/numbers.png) | ![Jeopardy board with five categories and three teams](docs/images/jeopardy.png) |

## Start

Download the program for your computer from the
[latest release](https://github.com/ThePhobomancer/ClassroomGames/releases/latest).

- **Windows:** double-click `ClassroomGameMaker.exe`. Nothing needs to be installed. The first time, Windows
  may show "Windows protected your PC", because the program is not signed. Click **More info**, then **Run anyway**.
- **Linux:** one file, `ClassroomGameMaker-Linux`, for Ubuntu 20.04 or newer and other systems of that age (glibc
  2.31). After downloading, open its properties once and allow it to run as a program (or use
  `chmod +x ClassroomGameMaker-Linux`). Then double-click it.
- **From the source code:** `pip install -r requirements.txt`, then `python run.py`.

**한국어:** choose English or 한국어 at the top right of the list of games. The program remembers it. Your own questions
and answers stay as you wrote them, and a game can be shared between both languages.

![The list of games, a board and a question in Korean](docs/images/korean-interface.png)

**New game** opens a guide with three steps: pick a board, drop in folders of pictures, and play. The style sets the
options for you: **Quick** has only rewards, **Normal** has mystery boxes and a final round, and **Party** adds bigger
points and mixes the tiles. You can change the style, or every option by itself, under **Options** in the
editor. The guide can also put sample pictures for rewards and effects into the game.

![The three steps of the guide for a new game](docs/images/new-game.png)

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
    soundeffect/        correct.mp3  wrong.mp3   optional sounds instead of the built-in ones
```

Recordings are optional sound files (MP3, WAV, M4A, OGG) beside the pictures: `by bus.mp3` goes with `by bus.png`,
and `question.mp3` in a question folder is the question itself. A recording beside a reward or effect picture
replaces its sound. To make one with your microphone, click **+ Recording** under a picture and choose **Record now**.

**Multiple choice:** a text file with the name of a picture or video makes it a multiple choice question. For
`tiger.png` that is `tiger.txt`, with one choice on each line and a `*` in front of the right one:

```
a lion
*a tiger
a zebra
```

The game mixes the choices, and shows up to six of them. Click a choice to see if it is right; you still press
**Correct** or **Wrong**. **Show answer** marks the right one, and a hint takes a wrong one away. Without a `*`, the
line that is the same as the file name of the picture is right. You can also click **+ Choices** under a picture in the
editor and type them there.

For a whole question at once, tick **Multiple choice, with the answers of the other pictures as choices** in the
editor. Each picture then gets its own answer and up to three answers of other pictures, without any text files. This
goes well with a practice sentence: the choices are above it, and the right one goes into the gap.

![A tiger with four choices below it](docs/images/multiple-choice.png)

In `questionicon`, the picture named `default` is the normal look of every tile, with the letter or number written
on it. A picture named after a letter or number (`A.png`, `7.png`) replaces that one. An option on the Question
Icons page writes the letter or number on those pictures too.

**Korean:** choose **Korean letters** (ㄱ to ㅎ, then ㅏ to ㅣ) or **Korean syllables** (가 to 하) as the board. Name your
own pictures `ㄱ.png` or `가.png`. The keys of a Korean keyboard open the tiles, whether it is set to Korean or English.

![Boards with Korean letters and with Korean syllables](docs/images/korean.png)

In `mysterybox`, the picture named `default` is used for all three closed boxes. `1.png`, `2.png` and `3.png` give
each box its own picture.

**Your own sound effects:** put sound files (MP3, WAV, M4A, OGG) in `soundeffect`, or add them on the **Sounds** page of
the editor. The file name says when the sound plays:

| File name | When it plays |
| --- | --- |
| `open` | a tile opens |
| `correct`, `wrong` | a correct or a wrong answer |
| `reward`, `special`, `bad` | a reward, a special effect or a bad effect appears |
| `tick`, `time` | every second of the timer, and when the time is up |
| `student` | the student picker stops at a name |
| `win` | the winner screen at the end |

A sound without a file stays the built-in one. With several files, such as `correct 1.mp3` and `correct 2.mp3`, the game
picks one at random. A recording beside a reward or effect picture still goes before these sounds.

![The Sounds page of the editor](docs/images/sounds.png)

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

**Copied pictures** can be pasted into the editor with `Ctrl+V` or the **Paste picture** button.

## Share a game, or print it

- **Share:** on the list of games, choose **More**, then **Share as one file**. A colleague clicks **Open a shared
  game** and picks that file. Your class lists are not in it.
- **Print:** **Flashcards** in the editor makes a PDF with 2 to 12 pictures on each page: cards with the word below,
  cards with the word on the back, or a worksheet with a line to write on.

![Printed pages: a worksheet, and cards with pictures and words](docs/images/flashcards.png)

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

- **Hints** show the answer letter by letter, or take a wrong choice away.
- **Practice sentences:** write `It is ___.` for a question, and the answer goes into the gap.
- **Mystery boxes:** after a correct answer the team opens one of three boxes. They hide a reward, a special effect
  and a bad effect. Under **After a correct answer** you can also choose one reward or effect without boxes, or go
  straight back to the board. Jeopardy still adds the points of the tile.
- **Final round** (Jeopardy): every team bets points on one last question, which was not on the board. A team that is
  behind can still bet as much as the best tile.

**Winner screen** (Jeopardy): a podium with confetti, which can be switched off too.

A game that was not finished can be continued: the start screen then has a **Continue the last game** button. At
the end, **Review missed pictures** goes through the pictures that somebody got wrong.

**Student picker:** add a class under **Class lists**, choose it on the start screen, and press **Pick a student**.
Nobody is picked twice before everybody had a turn. The names stay on your computer.

| Mystery boxes | Final round | Student picker |
|---|---|---|
| ![Three mystery boxes with their own pictures: a diamond, a gift and a crown](docs/images/mystery.png) | ![Three teams place their bets](docs/images/final-round.png) | ![A wheel with the names of students](docs/images/student-picker.png) |

![The winner screen with a podium](docs/images/winner.png)

Keys: a letter or number opens that tile, `Space` shows the answer, `C` correct, `X` wrong, `T` timer, `H` hint, `F2` pick a student,
`Ctrl+Z` undo, `F11` full screen.

## For developers

- `gamemaker/library.py` reads game folders, `engine.py` has the rules; neither needs a screen.
  `play.py` and `editor.py` are the screens.
- Texts of the screens go through `tr()`; the Korean ones are in `korean.py`, and a test finds missing ones.
- Tests: `pip install pytest pillow`, then `python -m pytest`.
- Build the double-click program: `pip install pyinstaller`, then `python tools/build.py` on the system you
  want it for. `tools/linux.Dockerfile` does it on Ubuntu 20.04, so that the result also runs on older systems.
- GitHub tests and builds both programs after every change, and starts them. To publish a version, change
  `__version__` and publish a release on GitHub with a new tag such as `v0.2.0`. The programs are added to it a few
  minutes later. For an older release without programs: **Actions**, **Build**, **Run workflow**, and type its tag.

Work by others is listed in [THIRD_PARTY.md](THIRD_PARTY.md). The sample pictures are Fluent Emoji by Microsoft, MIT License. The Korean font is NanumGothic by
Naver, SIL Open Font License; it is only used where the computer has no Korean font.
