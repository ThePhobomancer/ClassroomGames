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

Click **New game** and drag in your pictures. Each game is a folder with a text file for the questions, and one folder
for each kind of file:

```
Unit 4 Transport/
    questions.txt           the questions and answers
    images/
        questions/          tiger.png  cat1.png
        rewards/            Coin 3.png     a number sets the points
        special effects/    Steal 2.png    a word such as steal, swap, battle or double sets the effect
        bad effects/        Bomb 3.png
        icons/              default.png  A.png   optional pictures for the letters and numbers
        mystery boxes/      default.png  1.png   optional pictures for the three mystery boxes
        background.jpg      optional
    sounds/
        effects/            correct.mp3  wrong.mp3   optional sounds instead of the built-in ones
        recordings/         tiger.mp3      optional, goes with tiger.png
    videos/                 by bus.mp4     short videos for the questions
```

The program makes these folders for every new game. **Open the folder** in the editor also puts back the ones that are
missing, and `What goes where.txt` in the game explains them. To make them in an empty folder of your own, choose that
folder with **Open a game folder** on the list of games.

**Folders inside folders** work everywhere, such as `images/animals/` or `images/rewards/gold/`. Put a whole folder of
pictures into `images`, then click **Add many at once** and **Use pictures that are in the game folder** to make a
question with them. In `questions.txt` the name of the file is enough. When two folders have a file with the same name,
write the folder too: `animals/duck.png = a duck`.

`questions.txt` looks like this. The editor reads and writes it for you, and you can also open it in Notepad:

```
Question: What animal is this?
Sentence: It is ___.
tiger.png = a tiger
lion.png = a lion

Question: Where is the cat?
Picture: cat1.png
* in the box
- on the box
- under the box
```

- The first question has several pictures, each with its answer. Every new game picks from them at random.
- The second one has one picture and multiple choice answers, with a `*` in front of the right one.
- The same picture can be in several questions, and a question can have any letters and signs, also `?`.
- When a line has a mistake, such as a picture name that does not exist, the editor shows its number. The other
  questions can still be played.

| Line | What it does |
| --- | --- |
| `Question: ...` | starts a question |
| `tiger.png = a tiger` | a picture or video with its answer |
| `Picture: tiger.png` | a picture without an answer, or with choices below it |
| `* ...` and `- ...` | a right and a wrong choice. Before the first picture, they are for all pictures of the question |
| `Sentence: It is ___.` | practice sentence; the answer goes into the gap |
| `Sound: tiger.mp3` | a recording for the picture above it, or for the question when it comes before the pictures |
| `Choices: other answers` | the answers of the other pictures become the choices |
| `Category: Animals` | for Jeopardy: the column of the questions below it |
| `Points: 200` | for Jeopardy: the points of the pictures below it |
| `Use: no` | leaves the question out of the game |
| `# ...` | a note for yourself |

The words can also be Korean: 질문, 문장, 그림, 정답, 분류, 점수, 녹음, 보기, 사용.

### Questions without a picture

A question without a picture shows only its text, in large letters. It can have an answer, multiple choice, or neither.
Questions with and without pictures can be in the same game:

```
Question: What is the capital of France?
* Paris
- London
- Rome

Question: How many days are in a week?
Answer: seven
```

![The question "What is the capital of France?" with four choices](docs/images/text-question.png)

### Many questions at once

In the editor click **Add many at once**, or use the same buttons in the guide for a new game. All of this works without
internet.

- **Paste a word list:** type one question, and paste your words, one on each line. The program looks for a picture for
  each word. Double-click a line to choose another picture.
- **Import a spreadsheet:** save it from Excel or Google Sheets as `.xlsx` or `.csv`. The first line has the names of the
  columns: Question, Answer, Choices, Picture, Category, Points, Sentence. You only need the ones you use. Several
  choices in one cell are separated by `;`. Picture is the name of a file beside the spreadsheet, or a word such as
  `tiger`. Without that column, the answers find the pictures.

![A word list on the left, and the pictures that were found for it on the right](docs/images/word-list.png)

### Picture library

**Picture library** on the list of games has the pictures that all your games can use: your own ones, the ones that are
in your games already, and about 300 emojis for the first words that children and language learners get. They
have simple names in English and Korean, and come in seven kinds: animals, feelings, body parts, colours, shapes, food
and things. Choose a kind beside the search box to see only those. Untick **Emojis** to hide them all, or
choose some and click **Remove**. Removed emojis can be brought back. A game always gets its own copy of a picture, so it
also works on another computer.

Your own pictures are in the folder `Picture library`, beside your games. A recording with the same name goes along.

![The picture library, showing the food](docs/images/picture-library.png)

### The order of the questions

Every new game picks and mixes the questions at random. To keep your own order, tick **Keep the questions in the order
of the list** under **Options** in the editor. A or 1 is then always the first question. The buttons **Up** and **Down**
move a question, and the small arrows on a picture move that picture. A Jeopardy board then always shows the first
question for each number of points, and the first six categories.

### Before class

- **Check** in the editor lists mistakes, questions without an answer, and files that are not used.
- **Earlier versions:** the program keeps the last 10 versions of `questions.txt`, in the folder `backups` of the game.
  Click **questions.txt** in the editor, then **Go back to an earlier version**.
- **Groups:** choose **More**, then **Put in a group**, such as "Grade 3". The list of games can then show one group, and
  has a search box.

### Recordings, multiple choice and more

Recordings are optional sound files (MP3, WAV, M4A, OGG). To make one with your microphone, click **+ Recording** under
a picture and choose **Record now**. The recording of a reward or effect picture replaces its sound.

**Older games** keep their questions in the names of folders and files. They still work and can still be edited. To
move one to the new folders, choose **More**, then **Make a copy with the new folders** on the list of games.

**Multiple choice:** type the choices under **+ Choices** in the editor, or in `questions.txt`.

The game mixes the choices, and shows up to six of them. Click a choice to see if it is right; you still press
**Correct** or **Wrong**. **Show answer** marks the right one, and a hint takes a wrong one away. Without a `*`, the
line that is the same as the answer of the picture is right.

For a whole question at once, tick **Multiple choice, with the answers of the other pictures as choices** in the
editor. Each picture then gets its own answer and up to three answers of other pictures. This
goes well with a practice sentence: the choices are above it, and the right one goes into the gap.

![A tiger with four choices below it](docs/images/multiple-choice.png)

In `images/icons`, the picture named `default` is the normal look of every tile, with the letter or number written
on it. A picture named after a letter or number (`A.png`, `7.png`) replaces that one. An option on the Question
Icons page writes the letter or number on those pictures too.

**Korean:** choose **Korean letters** (ㄱ to ㅎ, then ㅏ to ㅣ) or **Korean syllables** (가 to 하) as the board. Name your
own pictures `ㄱ.png` or `가.png`. The keys of a Korean keyboard open the tiles, whether it is set to Korean or English.

![Boards with Korean letters and with Korean syllables](docs/images/korean.png)

In `images/mystery boxes`, the picture named `default` is used for all three closed boxes. `1.png`, `2.png` and `3.png` give
each box its own picture.

**Your own sound effects:** put sound files (MP3, WAV, M4A, OGG) in `sounds/effects`, or add them on the **Sounds** page of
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
picks one at random. The recording of a reward or effect picture still goes before these sounds.

![The Sounds page of the editor](docs/images/sounds.png)

For **Jeopardy**, each question is a column, unless you give several questions the same category. Each picture has points:

```
Category: Animals

Question: What animal is this?
Points: 200
tiger.png = a tiger
lion.png = a lion
Points: 400
penguin.png = a penguin

Question: Is it a cat or a dog?
Points: 600
dog.png = a dog
```

- Every new game picks pictures at random, here the tiger or the lion for 200 points. When there are more questions than
  the board needs, it picks questions too. A [fixed order](#the-order-of-the-questions) switches this off.
- Pictures: JPG, PNG, GIF, WEBP, BMP, SVG, TIFF. Animated GIF and WEBP files move.
- Videos: MP4, MOV, WEBM, MKV, AVI, WMV, MPG. Click a video to pause it or play it again.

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

- `gamemaker/questions_file.py` reads and writes `questions.txt`, `textgame.py` has the folders around it, and
  `library.py` reads the older games. `picture_library.py` finds pictures, `word_rows.py` reads word lists and
  spreadsheets. `engine.py` has the rules; none of them needs a screen.
  `play.py` and `editor.py` are the screens.
- Texts of the screens go through `tr()`; the Korean ones are in `korean.py`, and a test finds missing ones.
- Tests: `pip install pytest pillow`, then `python -m pytest`.
- Build the double-click program: `pip install pyinstaller`, then `python tools/build.py` on the system you
  want it for. `tools/linux.Dockerfile` does it on Ubuntu 20.04, so that the result also runs on older systems.
- GitHub tests and builds both programs after every change, and starts them. To publish a version, change
  `__version__` and publish a release on GitHub with a new tag such as `v0.2.0`. The programs are added to it a few
  minutes later. For an older release without programs: **Actions**, **Build**, **Run workflow**, and type its tag.

## License

Free to use, change and share under the [MIT License](LICENSE).

Work by others is listed in [THIRD_PARTY.md](THIRD_PARTY.md). The sample pictures and the emojis are Fluent Emoji by Microsoft, MIT License. The Korean font is NanumGothic by
Naver, SIL Open Font License; it is only used where the computer has no Korean font.
