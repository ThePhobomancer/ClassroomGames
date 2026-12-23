import zipfile
from pathlib import Path

import pytest
from PySide6.QtCore import QFile
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QInputDialog, QMessageBox

from gamemaker.editor import CheckDialog, EditorScreen
from gamemaker.engine import Game
from gamemaker.guide import NewGameGuide
from gamemaker.library import Library, open_game
from gamemaker.library_dialog import LibraryDialog, RowsDialog, sheet_dialog
from gamemaker.picture_library import GROUPS, PictureLibrary, as_file, plain
from gamemaker.questions_file import parse, write
from gamemaker.sharing import ShareError, open_shared, save_game
from gamemaker.textgame import KEEP_BACKUPS
from gamemaker.word_rows import (SheetError, find_pictures, read_sheet, rows_from_sheet, rows_from_words,
                                 write_example)
from tests.test_screens import beep, play, window    # noqa: F401


@pytest.fixture
def library(tmp_path):
    return Library(tmp_path / "games", tmp_path / "config.json")


@pytest.fixture
def pictures(library, make_game, tmp_path):
    """An own zebra with a recording, and a tiger in a game."""
    source = make_game({"More": ["Zebra.png"]}, "Source").path / "More"
    beep(source / "zebra.wav")
    game = library.create("Older")
    q = game.new_question("Q")
    tiger = make_game({"x": ["IMG_0001.png"]}, "Source").path / "x/IMG_0001.png"
    game.add_pictures(game.questions()[q], [tiger])
    game.edit_answer(game.questions()[q].pictures[0], "a tiger")
    out = PictureLibrary(library)
    assert out.add([source]) == 1
    return out


# ------------------------------------------------------------ the library

def test_finding(library, pictures):
    def found(word):
        e = pictures.find(word)
        return e and (e.name, e.where)
    assert found("the ZEBRAS") == ("Zebra", "mine") and pictures.find("zebra").sound
    assert found("tiger") == ("a tiger", "games")
    assert [found(w)[0] for w in ("apple", "Bananas", "Happy", "buses", "고양이", "빨강")] == [
        "apple", "banana", "happy", "bus", "cat", "red"]
    assert found("Xylograph") is None and found("") is None
    assert [e.name for e in pictures.search("zeb")][:2] == ["Zebra", "zebra"]
    assert "banana" in [e.name for e in pictures.search("food")] and not pictures.search("qqqq")
    assert plain("The Ice-Cream!") == "ice cream"
    pictures.show(emojis=False, games=False)
    assert [e.name for e in pictures.entries] == ["Zebra"] and found("tiger") is None
    assert not Library(library.root, library.config_file).use_emojis
    assert [g.name for g in library.games()] == ["Older"]                 # the folder of the library is not a game
    assert library.create("picture library").name == "picture library (2)"


def test_removed_emojis_stay_away_until_they_come_back(library, pictures):
    pictures.remove_emojis([pictures.find("banana")])
    again = PictureLibrary(Library(library.root, library.config_file))
    assert again.find("banana") is None and again.find("apple")
    again.restore_emojis()
    assert again.find("banana")


def test_every_emoji_can_be_drawn(app, pictures):
    from gamemaker.picture_library import emoji_image
    emojis = [e for e in pictures.entries if e.emoji]
    assert len(emojis) > 250 and {e.group for e in emojis} == set(GROUPS)
    empty = [e.emoji for e in emojis if not any(emoji_image(e, 16).constBits())]
    assert not empty


def test_kinds_of_emojis(app, library, pictures):
    d = LibraryDialog(pictures)
    d.group.setCurrentIndex(d.group.findData("shapes"))
    assert "circle" in [e.name for e in d.model.entries] and {e.group for e in d.model.entries} == {"shapes"}
    d.search.setText("tiger")
    assert not d.model.entries
    for names in ("red orange blue", "apple orange pear", "pig chicken cow", "pizza chicken rice"):     # two meanings
        rows = rows_from_words(names.replace(" ", "\n"), "Q")
        find_pictures(rows, pictures)
        assert len({r.entry.group for r in rows}) == 1
    library.removed_emojis = {"an-emoji-of-an-earlier-version"}
    assert pictures.removed() == 0


def test_game_has_its_own_copy(app, library, pictures, tmp_path):
    game = library.create("New")
    rows = rows_from_words("zebra\ntiger\nbanana\nXylograph", "What is it?")
    find_pictures(rows, pictures)
    assert game.add_rows(rows) == 3
    for file in pictures.folder.iterdir():
        file.unlink()
    pics = open_game(game.path).questions()[0].pictures
    assert [(p.answer, p.path.parent.parent.parent == game.path) for p in pics] == [
        ("zebra", True), ("tiger", True), ("banana", True)]
    assert pics[0].sound.name == "zebra.wav" and pics[0].path.exists()
    assert QImage(str(pics[2].path)).width() == 512 and pics[2].path.name == "banana.png"


def test_window(app, library, pictures, monkeypatch):
    d = LibraryDialog(pictures, choose="many", search="banana")
    assert d.selection()[0].name == "banana"
    d._use()
    assert d.result() and d.chosen[0].emoji == "banana"
    d.remove()
    assert "banana" not in [e.emoji for e in d.model.entries] and not d.restore_button.isHidden()
    d._restore()
    assert d.model.entries and d.restore_button.isHidden()
    d.emojis.setChecked(False)
    d.search.setText("zebra")
    trash = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    monkeypatch.setattr(QFile, "moveToTrash", lambda f: trash.append(Path(f).name) or Path(f).unlink() or True)
    d.remove()
    assert trash == ["Zebra.png", "Zebra.wav"] and not d.model.entries
    d.search.setText("tiger")
    d.view.setCurrentIndex(d.model.index(0))
    assert not d.remove_button.isEnabled()                    # it belongs to a game


# --------------------------------------------------------------- word lists

@pytest.mark.parametrize("text,answers", [
    ("cat\n\n cat \ndog", ["cat", "dog"]), ("cat, dog; bird", ["cat", "dog", "bird"]),
    ("1. cat\n2) dog\n- bird", ["cat", "dog", "bird"]), ("7 up\nbus = I go by bus", ["7 up", "I go by bus"]), ("", [])])
def test_word_lists(text, answers):
    assert [r.answer for r in rows_from_words(text, "Q")] == answers


def test_word_list_in_the_editor(app, library, pictures, monkeypatch):
    game = library.create("New")
    editor = EditorScreen(game, None, library)

    def use(dialog):
        dialog.question.setText("What animal is it?")
        dialog.sentence.setText("It is ___.")
        dialog.words.setPlainText("zebra\nXylograph\nXebec\na lion")
        dialog._read_words()
        assert "2 found, 2 without" in dialog.summary.text() or editor.questions
        dialog.table.selectRow(1)
        dialog._set_picture(dialog.pictures.find("banana"))
        dialog.words.appendPlainText("tiger")
        dialog._read_words()                                  # what was chosen by hand stays
        assert [bool(r.entry) for r in dialog.rows] == [True, True, False, True, True]
        dialog._finish()
        return True
    monkeypatch.setattr(RowsDialog, "exec", use)
    editor.paste_words()
    q = editor._current()
    assert (q.text, q.sentence, [p.answer for p in q.pictures]) == (
        "What animal is it?", "It is ___.", ["zebra", "Xylograph", "a lion", "tiger"])
    editor.paste_words()
    assert len(editor.questions) == 1 and len(editor.questions[0].pictures) == 8       # added to the same question
    assert len(list((game.path / "images/questions").iterdir())) == 5      # only the one with a recording is copied again


def test_library_in_the_editor(app, library, pictures, monkeypatch):
    game = library.create("New")
    game.new_question("Q")
    editor = EditorScreen(game, None, library)

    def use(dialog):
        dialog.chosen = [dialog.pictures.find("zebra"), dialog.pictures.find("banana")]
        return True
    monkeypatch.setattr(LibraryDialog, "exec", use)
    editor.add_from_library()
    editor._from_library(lambda files: editor._add_effects("reward", files))
    assert [(p.answer, bool(p.sound)) for p in editor.questions[0].pictures] == [("Zebra", True), ("banana", False)]
    assert [e.path.name for e in game.effects("reward")] == ["banana.png", "Zebra.png"]
    assert game.effect_recording(game.effects("reward")[1].path)


# ------------------------------------------------------------- spreadsheets

def xlsx(path, rows):
    """As Excel writes it: texts apart from the sheet, numbers in it, and empty cells left out."""
    texts, cells = [], []
    for r, row in enumerate(rows, 1):
        line = ""
        for c, value in enumerate(row):
            if isinstance(value, str) and value:
                line += f'<c r="{chr(65 + c)}{r}" t="s"><v>{len(texts)}</v></c>'
                texts.append(value.replace("&", "&amp;"))
            elif value != "":
                line += f'<c r="{chr(65 + c)}{r}"><v>{value}</v></c>'
        cells.append(f'<row r="{r}">{line}</row>')
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {ns} xmlns:r="{rel}"><sheets><sheet name="A" sheetId="1" r:id="rId3"/>'
                                      '</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                                                 'relationships"><Relationship Id="rId3" Target="worksheets/s.xml"/></Relationships>')
        z.writestr("xl/worksheets/s.xml", f"<worksheet {ns}><sheetData>{''.join(cells)}</sheetData></worksheet>")
        z.writestr("xl/sharedStrings.xml", f"<sst {ns}>" + "".join(
            f"<si><r><t>{t[:2]}</t></r><r><t>{t[2:]}</t></r></si>" for t in texts) + "</sst>")
    return path


SHEET = [["Question", "Answer", "Wrong 1", "Wrong 2", "Picture", "Points", "Category"],
         ["What is it?", "a zebra", "a cow", "a dog", "my photo.png", 200, "Animals & co"],
         ["", "a lion", "", "", "lion", 400, ""],
         ["", "", "", "", "", "", ""],
         ["2 + 2 = ?", 4, 3, 5.5, "", 200, "Maths"]]


def described(rows):
    return [(r.question, r.answer, r.choices, r.word, r.points, r.category) for r in rows]


def test_excel_and_csv(tmp_path, make_game):
    rows = rows_from_sheet(read_sheet(xlsx(tmp_path / "a.xlsx", SHEET)))
    assert described(rows) == [
        ("What is it?", "a zebra", ["*a zebra", "a cow", "a dog"], "my photo.png", 200, "Animals & co"),
        ("What is it?", "a lion", [], "lion", 400, "Animals & co"),
        ("2 + 2 = ?", "4", ["*4", "3", "5.5"], "", 200, "Maths")]
    for mark, encoding in ((",", "utf-8-sig"), (";", "cp949"), ("\t", "utf-16")):
        text = "\r\n".join(mark.join(str(c) for c in row) for row in SHEET)
        (tmp_path / "a.csv").write_bytes(text.encode(encoding))
        assert described(rows_from_sheet(read_sheet(tmp_path / "a.csv"))) == described(rows)


@pytest.mark.parametrize("table,rows", [
    ([["질문", "정답", "보기"], ["뭐예요?", "사과", "사과; 배"]], [("뭐예요?", "사과", ["*사과", "배"], "", 0, "")]),
    ([["Q?", "a", "a, b, c", "pic"]], [("Q?", "a", ["*a", "b", "c"], "pic", 0, "")]),               # no names
    ([["question", "choices"], ["Q?", "a\n*b, c\nd"]], [("Q?", "b, c", ["a", "*b, c", "d"], "", 0, "")]),
    ([["cat"], ["dog"]], [("", "cat", [], "", 0, ""), ("", "dog", [], "", 0, "")])])
def test_other_tables(table, rows):
    assert described(rows_from_sheet(table)) == rows


def test_bad_spreadsheets(tmp_path):
    (tmp_path / "a.xlsx").write_bytes(b"nothing")
    (tmp_path / "b.xls").write_bytes(b"old")
    with zipfile.ZipFile(tmp_path / "c.xlsx", "w") as z:
        z.writestr("xl/workbook.xml", "<a")
    for name in ("a.xlsx", "b.xls", "c.xlsx"):
        with pytest.raises(SheetError):
            read_sheet(tmp_path / name)
    for table in ([], [["", ""]], [["Question"], ["x"]], [["Question", "Answer"]]):
        with pytest.raises(SheetError):
            rows_from_sheet(table)


def test_import_a_spreadsheet(app, library, pictures, make_game, monkeypatch):
    folder = make_game({"sheet/images": ["my photo.png"]}, "Source").path / "sheet"
    monkeypatch.setattr(RowsDialog, "exec", lambda d: d._finish() or True)
    dialog = sheet_dialog(library, None, xlsx(folder / "a.xlsx", SHEET))
    game = library.create("New", "jeopardy")
    assert dialog.text_questions and game.add_rows(dialog.result_rows, True) == 3
    game = open_game(game.path)
    assert [(q.text, q.category, [(p.path and p.path.name, p.solution, p.points, len(p.choices)) for p in q.pictures])
            for q in game.questions()] == [
        ("What is it?", "Animals & co", [("my photo.png", "a zebra", 200, 3), ("lion.png", "a lion", 400, 0)]),
        ("2 + 2 = ?", "Maths", [(None, "4", 200, 3)])]
    assert Game(game, 1).categories == ["Animals & co", "Maths"] and not game.problems()


def test_example_spreadsheet(app, library, pictures, tmp_path):
    write_example(tmp_path / "e.csv")
    rows = rows_from_sheet(read_sheet(tmp_path / "e.csv"))
    find_pictures(rows, pictures)
    assert len(rows) == 3 and all(r.entry for r in rows)


def test_word_list_in_the_guide(app, library, pictures):
    guide = NewGameGuide(None, library)
    guide.name.setText("New")
    dialog = RowsDialog(library, guide, question="Q")
    dialog.words.setPlainText("zebra\napple\nXebec")
    dialog._finish()
    guide._add_rows(dialog)
    assert guide.list.item(0).text() == "Q  (2)"
    guide.fill(game := library.create("New"))
    assert [p.answer for p in game.questions()[0].pictures] == ["zebra", "apple"]


# --------------------------------------------------------- only text

TEXT = "Question: What is the capital of France?\nAnswer: Paris\n\nQuestion: 2 + 2\nPoints: 400\n* 4\n- 5\n\nQuestion: Tell a story\n"


@pytest.fixture
def text_game(library):
    game = library.create("Words")
    game.text_file.write_text(TEXT)
    return open_game(game.path)


def test_questions_without_pictures(window, text_game):    # noqa: F811
    assert not parse(TEXT).problems and parse(write(parse(TEXT))).blocks[1].points == 400
    assert [(p.path, p.solution, p.points) for q in text_game.questions() for p in q.pictures] == [
        (None, "Paris", 0), (None, "4", 400), (None, "", 0)]
    assert text_game.size_text() == "3 text questions" and text_game.cover() is None and not text_game.problems()
    s = play(window, text_game)
    assert len(s.game.tiles) == 3
    s._open(next(t for t in s.game.tiles if t.picture.solution == "4"))
    assert s.picture.isHidden() and len(s.choices) == 2 and s.question_label.biggest > 100
    s._wrong()
    s._show_review(0)
    assert s.review_picture.isHidden()
    again = Game(text_game, saved=s.game.state())
    assert sum(t.used for t in again.tiles) == 1


def test_text_question_in_the_editor(app, library, text_game, make_game):
    editor = EditorScreen(text_game, None, library)
    assert not editor.text_row.isHidden() and editor.text_answer.text() == "Paris" and not editor.picture_grid.cards
    editor.text_answer.setText("Paris!")
    editor._text_answer_changed()
    text_game.set_points(editor.questions[0], editor._text_question(), 600)
    assert open_game(text_game.path).questions()[0].pictures[0].solution == "Paris!"
    editor._copy_question(editor.questions[0], [make_game({"x": ["cat.png"]}, "Source").path / "x/cat.png"])
    assert editor.text_row.isHidden() and [p.answer for p in editor.questions[0].pictures] == ["cat"]
    assert "Points" not in text_game.text_file.read_text("utf-8-sig").split("Question: 2")[0].split("#")[-1]
    editor.list.setCurrentRow(1)
    text_game.edit_choices(editor._text_question(), [])
    editor.refresh()
    assert editor.text_choices.text() == "+ Choices"
    CheckDialog(text_game, editor)


# ------------------------------------------------- check, backups, format, groups

def test_check(text_game, make_game):
    g = text_game
    g.edit_question(g.questions()[1], "use", False)
    (g.path / "images/questions/x.png").write_bytes(b"1")
    beep(g.path / "sounds/recordings/lost.wav")
    found = dict(g.check())
    assert found == {"To repair or to look at": ["Not used in questions.txt yet: x.png"],
                     "Without an answer": ["Tell a story"], "Recordings that are not used": ["lost.wav"],
                     "Not ticked, so not in the game": ["2 + 2"]}
    old = make_game({"Questions/Q": ["cat.png"]})
    beep(old.path / "Questions/Q/lost.wav")
    beep(old.path / "Questions/Q/cat.wav")
    assert old.check() == [("Recordings that are not used", ["lost.wav"])]


def test_backups(text_game, monkeypatch):
    g = text_game
    first = g.text_file.read_bytes()
    g.edit_question(g.questions()[0], "text", "One")
    g.edit_question(g.questions()[0], "text", "Two")            # soon after: no other backup
    assert [b.read_bytes() for b in g.backups()] == [first]
    g.text_file.write_text("")                                  # a mistake in Notepad
    assert not g.questions() and len(g.backups()) == 2
    g.restore(g.backups()[0])
    assert g.questions()[0].text == "Two"
    g.forget_question(g.questions()[0])
    assert len(g.questions()) == 2 and "Two" in g.backups()[0].read_text("utf-8-sig")
    monkeypatch.setattr("gamemaker.textgame.BACKUP_EVERY", -1)
    for n in range(KEEP_BACKUPS + 5):
        g.edit_question(g.questions()[0], "text", f"Q{n}")
    assert len(g.backups()) == KEEP_BACKUPS and f"Q{n - 1}" in g.backups()[0].read_text("utf-8-sig")


def test_a_game_of_a_newer_version(library, text_game, tmp_path):
    g = text_game
    g.save()
    file = g.path / "game.json"
    assert '"format": 2' in file.read_text()
    file.write_text(file.read_text().replace('"format": 2', '"format": 3'))
    newer = open_game(g.path)
    before = newer.text_file.read_bytes(), file.read_bytes()
    for change in (newer.save, lambda: newer.new_question("x")):
        with pytest.raises(OSError, match="newer version"):
            change()
    assert before == (newer.text_file.read_bytes(), file.read_bytes())
    assert "newer version" in newer.problems()[0] and newer.picture_count() == 3
    save_game(newer, tmp_path / "a.zip")
    with zipfile.ZipFile(tmp_path / "a.zip") as z, zipfile.ZipFile(tmp_path / "b.zip", "w") as out:
        for name in z.namelist():
            out.writestr(name, z.read(name).replace(b'"format": 2', b'"format": 3'))
    with pytest.raises(ShareError, match="newer version"):
        open_shared(library, tmp_path / "b.zip")
    assert len(library.games()) == 1


def test_groups_and_search(window, monkeypatch, tmp_path):    # noqa: F811
    library, home = window.library, window.home
    for name in ("Food", "Animals", "Weather"):
        library.create(name).new_question("Q")
    home.refresh()
    assert home.search_row.isHidden()
    games = {g.name: g for g in library.games()}
    for name, group in (("Food", "Grade 10"), ("Weather", "Grade 3")):
        monkeypatch.setattr(QInputDialog, "getItem", lambda *a, g=group: (g, True))
        home.set_group(games[name])
    assert [g.name for g in home.shown_games()] == ["Weather", "Food", "Animals"] and not home.search_row.isHidden()
    home.groups.setCurrentIndex(home.groups.findData("Grade 3"))
    assert [g.name for g in home.shown_games()] == ["Weather"]
    home.groups.setCurrentIndex(home.groups.findData(""))
    assert [g.name for g in home.shown_games()] == ["Animals"]
    home.groups.setCurrentIndex(0)
    home.search.setText("grade foo")
    assert [g.name for g in home.shown_games()] == ["Food"]
    home.search.setText("nothing")
    home.refresh()
    save_game(open_game(library.root / "Food"), tmp_path / "x.zip")
    assert open_shared(library, tmp_path / "x.zip").settings.group == ""


def test_as_file_keeps_picture_and_recording_together(app, pictures, tmp_path):
    file = as_file(pictures.find("zebra"), tmp_path, "What: a zebra?")
    assert file.exists() and file.with_suffix(".wav").exists()


def test_a_spreadsheet_without_pictures(app, pictures):
    rows = rows_from_sheet([["Question", "Answer"], ["What is it?", "an apple"], ["3 + 1", "4"]])
    find_pictures(rows, pictures)
    assert [bool(r.entry) for r in rows] == [True, False]
    rows = rows_from_sheet([["Question", "Answer", "Picture"], ["What is red?", "an apple", ""], ["?", "x", "apple.png"]])
    find_pictures(rows, pictures)
    assert [bool(r.entry) for r in rows] == [False, True]
