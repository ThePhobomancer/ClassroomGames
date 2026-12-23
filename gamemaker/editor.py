"""The teacher's screens: the list of games and the game editor."""

from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import QFile, QSize, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication, QIcon, QKeySequence
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame,
                               QGridLayout, QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSpinBox,
                               QTabWidget, QToolButton, QVBoxLayout, QWidget)

from .choice_dialog import ChoiceDialog
from .library_dialog import LibraryDialog, RowsDialog, ask_sheet, ask_words
from .picture_library import PictureLibrary, as_file
from .i18n import LANGUAGES, language, pictures, tr
from .library import (AFTER_CORRECT, BAD, BAD_ACTIONS, BOARDS, BOXES, DEFAULT_ICON, EFFECT_SOUNDS, ICONS, IMAGE_EXTS, JEOPARDY_POINTS, KIND_FOLDER, QUESTIONS, REWARDS, SOUND_EVENTS, SOUND_EXTS, SPECIAL, SPECIAL_ACTIONS, STYLES, VIDEO_EXTS,
                      GameFolder, Library, fold, icon_label, is_choice_file, is_image,
                      is_sound, natural_key, question_folders_in, open_game, sound_event, style_of, use_style)
from .flashcards import CARD_STYLES, GRIDS, PAPERS, make_pdf, printable
from .recorder import RecordDialog
from .sharing import ShareError, open_shared, save_game
from .sound import Sounds
from .textgame import TextGame
from .guide import NewGameGuide, StyleChoice
from .widgets import THEMES, Recording, button, file_filter, thumbnail



def picture_filter() -> str:
    return file_filter(tr("Pictures"), IMAGE_EXTS)


ICONS_TAB, BOXES_TAB, SOUNDS_TAB, OPTIONS_TAB = "Question Icons", "Mystery Boxes", "Sounds", "Options"
BUILT_IN = {"correct": "special", "wrong": "bad", "student": "reward"}      # the others have their own
NO_AMOUNT = {"swap", "double", "mystery", "half", "zero", "skip"}


def clear(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            clear(item.layout())


def open_folder(path: Path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def open_game_folder(game: GameFolder) -> None:
    """With all folders in it, so that the teacher sees where files go."""
    if game.text_file:
        try:
            game.make_folders()
        except OSError:
            pass                           # it can still be looked at
    open_folder(game.path)


def to_trash(parent: QWidget, path: Path, what: str) -> bool:
    """Ask, then move to the recycle bin.  Never deletes for good."""
    if QMessageBox.question(parent, tr("Move to recycle bin"), tr("Move this to the recycle bin?\n{what}", what=what)) != QMessageBox.Yes:
        return False
    if QFile.moveToTrash(str(path)):
        return True
    QMessageBox.warning(parent, tr("Not removed"), tr(
        "This folder has no recycle bin, so nothing was removed. You can delete it yourself:\n{file}", file=path))
    return False


class PasteEdit(QLineEdit):
    """A text box that leaves a copied picture to the editor, which knows where to put it."""

    def keyPressEvent(self, event):
        data = QGuiApplication.clipboard().mimeData()
        if event.matches(QKeySequence.Paste) and data.hasImage() and not data.hasText():   # Excel copies both
            event.ignore()
        else:
            super().keyPressEvent(event)


def show_error(parent: QWidget, err: Exception) -> None:
    QMessageBox.warning(parent, tr("That did not work"), str(err))


# ----------------------------------------------------------------- home

class FlashcardDialog(QDialog):
    def __init__(self, game: GameFolder, parent=None):
        super().__init__(parent)
        self.game = game
        self.setWindowTitle(tr("Flashcards"))
        self.setMinimumWidth(480)
        form = QFormLayout(self)
        self.style_box, self.count, self.paper = QComboBox(), QComboBox(), QComboBox()
        for key, label in CARD_STYLES.items():
            self.style_box.addItem(tr(label), key)
        for n in GRIDS:
            self.count.addItem(str(n), n)
        self.count.setCurrentIndex(1)
        for paper in PAPERS:
            self.paper.addItem(tr(paper), paper)
        form.addRow(tr("Kind"), self.style_box)
        form.addRow(tr("On each page"), self.count)
        form.addRow(tr("Paper"), self.paper)
        self.list = QListWidget()
        self.questions = [q for q in game.questions() if q.pictures]
        for q in self.questions:
            item = QListWidgetItem(f"{q.text}  ({len(printable([q]))})")
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if q.use else Qt.Unchecked)
            self.list.addItem(item)
        form.addRow(tr("Questions"), self.list)
        self.info = QLabel()
        self.info.setObjectName("hint")
        self.info.setWordWrap(True)
        form.addRow(self.info)
        box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        self.save_button = box.button(QDialogButtonBox.Save)
        self.save_button.setText(tr("Save as PDF…"))
        box.accepted.connect(self._save)
        box.rejected.connect(self.reject)
        form.addRow(box)
        self.list.itemChanged.connect(self._count)
        self.style_box.currentIndexChanged.connect(self._count)
        self._count()

    def cards(self):
        return printable([q for i, q in enumerate(self.questions) if self.list.item(i).checkState() == Qt.Checked])

    def _count(self, *_):
        n = len(self.cards())
        text = tr("{pictures}. Videos are left out.", pictures=pictures(n))
        if self.style_box.currentData() == "two_sided":
            text += " " + tr("Print on both sides of the paper, and choose “flip on long edge”.")
        self.info.setText(text)
        self.save_button.setEnabled(n > 0)

    def _save(self):
        folder = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        file, _ = QFileDialog.getSaveFileName(self, tr("Save flashcards"),
                                              str(Path(folder) / (tr("{name} flashcards", name=self.game.name) + ".pdf")), "PDF (*.pdf)")
        if not file:
            return
        target = Path(file if file.lower().endswith(".pdf") else file + ".pdf")
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            make_pdf(self.cards(), target, self.style_box.currentData(), self.count.currentData(),
                     self.paper.currentData())
        except OSError as err:
            QGuiApplication.restoreOverrideCursor()
            return show_error(self, err)
        QGuiApplication.restoreOverrideCursor()
        open_folder(target)       # opens the PDF, to print it from there
        self.accept()


class ClassListDialog(QDialog):
    """Names of students for the student picker.  They stay on this computer."""

    def __init__(self, library: Library, parent=None):
        super().__init__(parent)
        self.library = library
        self.setWindowTitle(tr("Class lists"))
        self.resize(560, 440)
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        left = QVBoxLayout()
        self.list = QListWidget()
        left.addWidget(self.list)
        left.addWidget(button(tr("+ New class"), self._new))
        left.addWidget(button(tr("Remove class"), self._remove))
        row.addLayout(left, 1)
        right = QVBoxLayout()
        right.addWidget(QLabel(tr("Students, one name on each line")))
        self.names = QPlainTextEdit()
        right.addWidget(self.names)
        row.addLayout(right, 2)
        layout.addLayout(row)
        box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        box.accepted.connect(self._save)
        box.rejected.connect(self.reject)
        layout.addWidget(box)
        self.texts = {name: "\n".join(students) for name, students in library.classes.items()}
        self.list.addItems(list(self.texts))
        self.list.currentItemChanged.connect(self._show)
        self.names.textChanged.connect(self._typed)
        self.list.setCurrentRow(0)
        self._show()

    def current_name(self) -> str:
        item = self.list.currentItem()
        return item.text() if item else ""

    def _show(self, *_):
        name = self.current_name()
        self.names.setEnabled(bool(name))
        self.names.setPlainText(self.texts.get(name, ""))

    def _typed(self):
        if self.current_name():
            self.texts[self.current_name()] = self.names.toPlainText()

    def add_class(self, name: str):
        if name and name not in self.texts:
            self.texts[name] = ""
            self.list.addItem(name)
            self.list.setCurrentRow(self.list.count() - 1)
            self.names.setFocus()

    def _new(self):
        name, ok = QInputDialog.getText(self, tr("New class"), tr("Name of the class:"))
        if ok:
            self.add_class(name.strip())

    def _remove(self):
        name = self.current_name()
        if name and QMessageBox.question(self, tr("Remove class"), tr("Remove the list of “{name}”?", name=name)) == QMessageBox.Yes:
            self.list.takeItem(self.list.currentRow())
            del self.texts[name]
            self._show()

    def _save(self):
        self.library.classes = {name: [s.strip() for s in text.splitlines() if s.strip()]
                                for name, text in self.texts.items()}
        try:
            self.library.save()
        except OSError as err:
            return show_error(self, err)
        self.accept()


class CheckDialog(QDialog):
    """What to look at before class."""

    def __init__(self, game: GameFolder, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Check this game"))
        self.resize(620, 460)
        layout = QVBoxLayout(self)
        self.found = game.check()
        ready = game.picture_count() > 0
        head = QLabel((tr("Ready to play: {content}.", content=game.size_text()) if ready else
                       tr("This game cannot be played yet.")) + " " +
                      (tr("Some things to look at:") if self.found else tr("Nothing is missing.")))
        head.setObjectName("h2")
        head.setWordWrap(True)
        layout.addWidget(head)
        self.text = QPlainTextEdit(readOnly=True)
        self.text.setPlainText("\n\n".join("\n".join([title + ":"] + ["  • " + line for line in lines])
                                           for title, lines in self.found))
        self.text.setVisible(bool(self.found))
        layout.addWidget(self.text, 1)
        box = QDialogButtonBox(QDialogButtonBox.Close)
        box.rejected.connect(self.reject)
        layout.addWidget(box)


class HomeScreen(QWidget):
    play = Signal(object)
    edit = Signal(object)
    language_chosen = Signal(str)

    def __init__(self, library: Library):
        super().__init__()
        self.library = library
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 18)
        head = QHBoxLayout()
        title = QLabel(tr("My games"))
        title.setObjectName("h1")
        head.addWidget(title)
        head.addStretch()
        head.addWidget(button(tr("Class lists…"), lambda: ClassListDialog(self.library, self).exec(),
                              tip=tr("Names for the student picker")))
        head.addWidget(button(tr("Picture library…"), self.show_library,
                              tip=tr("Pictures and emojis for all your games")))
        head.addWidget(button(tr("Open a game folder…"), self.link, tip=tr("Use a game that is stored somewhere else, "
                                                                    "such as a USB stick")))
        head.addWidget(button(tr("Open a shared game…"), self.open_shared, tip=tr("A game that was saved as one file")))
        head.addWidget(button(tr("+ New game"), self.create, "primary"))
        layout.addLayout(head)
        self.where = QLabel()
        self.where.setTextFormat(Qt.PlainText)
        self.where.setObjectName("hint")
        row = QHBoxLayout()
        row.addWidget(self.where)
        row.addWidget(button(tr("Change…"), self.change_root, "link"))
        row.addStretch()
        self.languages = QComboBox()
        for code, name in LANGUAGES.items():
            self.languages.addItem(name, code)
        self.languages.setCurrentIndex(self.languages.findData(language()))
        self.languages.setAccessibleName(tr("Language"))
        self.languages.activated.connect(lambda _: self.language_chosen.emit(self.languages.currentData()))
        row.addWidget(self.languages)
        layout.addLayout(row)
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Search your games"))
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(320)
        self.groups = QComboBox()
        self.groups.setMinimumWidth(180)
        self.groups.setAccessibleName(tr("Group"))
        self.search.textChanged.connect(self._show_games)
        self.groups.activated.connect(self._show_games)
        row.addWidget(self.search, 1)
        row.addWidget(self.groups)
        row.addStretch()
        self.search_row = QWidget()
        self.search_row.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.search_row)
        area = QScrollArea(widgetResizable=True)
        area.setFrameShape(QFrame.NoFrame)
        host = QWidget()
        self.grid = QGridLayout(host)
        self.grid.setSpacing(16)
        self.grid.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        area.setWidget(host)
        layout.addWidget(area, 1)
        self.columns = 3
        self.setAcceptDrops(True)
        self.refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        columns = max(1, (self.width() - 60) // 306)
        if columns != self.columns:
            self.columns = columns
            self._show_games()

    def refresh(self) -> None:
        self.where.setText(tr("Games are kept in {folder}", folder=self.library.root))
        try:
            self.games = self.library.games()
        except OSError as err:
            self.games = []
            self.where.setText(tr("This folder cannot be read: {error}", error=err))
        names = sorted({g.settings.group for g in self.games if g.settings.group}, key=natural_key)
        keep = self.groups.currentData()
        self.groups.clear()
        self.groups.addItem(tr("All groups"), None)
        for name in names:
            self.groups.addItem(name, name)
        if names:
            self.groups.addItem(tr("Without a group"), "")
        self.groups.setCurrentIndex(max(0, self.groups.findData(keep) if keep is not None else 0))
        self.groups.setVisible(bool(names))
        self.search_row.setVisible(bool(names) or len(self.games) > 3)
        self._show_games()

    def shown_games(self) -> list[GameFolder]:
        """Those that fit the search and the group, sorted by group."""
        words, group = fold(self.search.text()).split(), self.groups.currentData()
        games = [g for g in self.games if group in (None, g.settings.group)
                 and all(w in fold(f"{g.name} {g.settings.group}") for w in words)]
        return sorted(games, key=lambda g: (not g.settings.group, natural_key(g.settings.group)))

    def _show_games(self, *_) -> None:
        clear(self.grid)
        row = column = 0
        heading = None
        for game in self.shown_games():
            group = game.settings.group
            if self.groups.count() > 1 and group != heading:
                heading, row, column = group, row + (column > 0), 0
                label = QLabel(group or tr("Without a group"))
                label.setTextFormat(Qt.PlainText)
                label.setObjectName("h2")
                self.grid.addWidget(label, row, 0, 1, self.columns)
                row += 1
            self.grid.addWidget(self._card(game), row, column)
            column += 1
            if column == self.columns:
                row, column = row + 1, 0
        if self.games and not self.shown_games():
            self.grid.addWidget(QLabel(tr("No game fits this search.")), 0, 0)
        if not self.games:
            self.grid.addWidget(QLabel(tr("No games here yet. Click “New game” to make the first one.")), 0, 0)

    def _card(self, game: GameFolder) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        card.setFixedSize(290, 268)
        layout = QVBoxLayout(card)
        picture = QLabel(alignment=Qt.AlignCenter)
        picture.setFixedHeight(130)
        picture.setPixmap(thumbnail(game.cover(), 250, 126))
        name = QLabel(game.name)
        name.setTextFormat(Qt.PlainText)
        name.setObjectName("h2")
        name.setWordWrap(True)
        count = game.picture_count()
        info = QLabel(f"{tr(BOARDS[game.settings.board])}  ·  {game.size_text()}")
        info.setObjectName("hint")
        row = QHBoxLayout()
        go = button(tr("▶ Play"), lambda: self.play.emit(game), "primary")
        go.setEnabled(count > 0)
        more = QToolButton()
        more.setText(tr("More"))
        more.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(more)
        menu.addAction(tr("Open the folder"), lambda: open_game_folder(game))
        menu.addAction(tr("Make a copy"), lambda: self.duplicate(game))
        if not game.text_file:
            menu.addAction(tr("Make a copy with the new folders…"), lambda: self.convert(game))
        menu.addAction(tr("Put in a group…"), lambda: self.set_group(game))
        menu.addAction(tr("Check this game…"), lambda: CheckDialog(game, self).exec())
        share = menu.addAction(tr("Share as one file…"), lambda: self.share(game))
        cards = menu.addAction(tr("Print flashcards…"), lambda: FlashcardDialog(game, self).exec())
        share.setEnabled(count > 0)
        cards.setEnabled(count > 0)
        if game.path in self.library.linked:
            menu.addAction(tr("Remove from this list"), lambda: self.unlink(game))
        else:
            menu.addAction(tr("Move to recycle bin…"), lambda: self.remove(game))
        more.setMenu(menu)
        row.addWidget(go, 1)
        row.addWidget(button(tr("Edit"), lambda: self.edit.emit(game)))
        row.addWidget(more)
        for w in (picture, name, info):
            layout.addWidget(w)
        layout.addStretch()
        layout.addLayout(row)
        return card

    def show_library(self):
        LibraryDialog(PictureLibrary(self.library), self).exec()

    def set_group(self, game):
        names = [self.groups.itemText(i) for i in range(1, self.groups.count() - 1)]
        now = game.settings.group
        name, ok = QInputDialog.getItem(self, tr("Put in a group"), tr(
            "Group, for example “Grade 3” or “Book 2”. Leave it empty for no group."), [""] + names,
            names.index(now) + 1 if now in names else 0, True)
        if ok:
            game.settings.group = " ".join(name.split())
            try:
                game.save()
            except OSError as err:
                show_error(self, err)
            self.refresh()

    def create(self):
        guide = NewGameGuide(self, self.library)
        if guide.exec():
            try:
                game = self.library.create(guide.name.text(), guide.board())
            except OSError as err:
                return show_error(self, err)
            try:
                guide.fill(game)
            except OSError as err:         # the editor shows how far it came
                show_error(self, err)
                return self.edit.emit(game)
            (self.play if guide.play_now else self.edit).emit(game)

    def link(self):
        path = QFileDialog.getExistingDirectory(self, tr("Choose the folder of a game"), str(self.library.root))
        if path:
            game = open_game(Path(path))
            if not game.text_file and not game.questions() and QMessageBox.question(
                    self, tr("New game"), tr("There is no game in this folder yet. Make the folders and questions.txt for a "
                                             "new game in it?")) == QMessageBox.Yes:
                try:
                    TextGame.make(Path(path)).save()
                except OSError as err:
                    return show_error(self, err)
                game = self.library.link(Path(path))
                self.refresh()
                return self.edit.emit(game)
            game = self.library.link(Path(path))
            self.refresh()
            if not game.picture_count():
                QMessageBox.information(self, tr("No question pictures yet"),
                                        tr("This folder has no questions with pictures in it. "
                                        "Click Edit to add some."))

    def share(self, game):
        folder = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        file, _ = QFileDialog.getSaveFileName(self, tr("Share a game"), str(Path(folder) / f"{game.name}.zip"),
                                              tr("Shared game") + " (*.zip)")
        if not file:
            return
        target = Path(file if file.lower().endswith(".zip") else file + ".zip")
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            save_game(game, target)
        except OSError as err:
            QGuiApplication.restoreOverrideCursor()
            return show_error(self, err)
        QGuiApplication.restoreOverrideCursor()
        QMessageBox.information(self, tr("Ready to share"), tr(
            "Send this file to a colleague:\n{file}\n\nThey open it with “Open a shared game”. "
            "Your class lists are not in it.", file=target))

    def open_shared(self):
        file, _ = QFileDialog.getOpenFileName(self, tr("Open a shared game"), "", tr("Shared game") + " (*.zip)")
        if file:
            self.add_shared(Path(file))

    def add_shared(self, file: Path):
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            game = open_shared(self.library, file)
        except (OSError, ShareError) as err:
            QGuiApplication.restoreOverrideCursor()
            return show_error(self, err)
        QGuiApplication.restoreOverrideCursor()
        self.refresh()
        QMessageBox.information(self, tr("Game added"), tr("“{name}” is now in your games.", name=game.name))

    def dragEnterEvent(self, event):
        if any(u.toLocalFile().lower().endswith(".zip") for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        for u in event.mimeData().urls():
            if u.toLocalFile().lower().endswith(".zip"):
                self.add_shared(Path(u.toLocalFile()))

    def unlink(self, game):
        self.library.unlink(game.path)
        self.refresh()

    def duplicate(self, game):
        try:
            self.library.duplicate(game)
        except OSError as err:
            show_error(self, err)
        self.refresh()

    def convert(self, game):
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            new = self.library.convert(game)
        except OSError as err:
            QGuiApplication.restoreOverrideCursor()
            return show_error(self, err)
        QGuiApplication.restoreOverrideCursor()
        self.refresh()
        QMessageBox.information(self, tr("Game added"), tr(
            "“{name}” is now in your games. Its questions are in the file questions.txt, and its pictures, sounds and "
            "videos have a folder each. The old game has not changed.", name=new.name))

    def remove(self, game):
        if to_trash(self, game.path, tr("the game “{name}” and all its pictures", name=game.name)):
            self.refresh()

    def change_root(self):
        path = QFileDialog.getExistingDirectory(self, tr("Choose where your games are kept"), str(self.library.root))
        if path:
            self.library.root = Path(path)
            self.library.save()
            self.refresh()


# --------------------------------------------------------------- editor

class PictureGrid(QScrollArea):
    """Cards for the pictures in one folder.  Pictures and folders can be dropped on it."""
    dropped = Signal(list)

    def __init__(self):
        super().__init__(widgetResizable=True)
        self.setFrameShape(QFrame.NoFrame)
        self.setAcceptDrops(True)
        host = QWidget()
        self.grid = QGridLayout(host)
        self.grid.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.setWidget(host)
        self.cards: list[QWidget] = []
        self.columns = 0

    def set_cards(self, cards: list[QWidget], empty: str) -> None:
        clear(self.grid)
        if not cards:
            note = QLabel(empty)
            note.setObjectName("hint")
            note.setWordWrap(True)
            note.setMinimumWidth(420)
            self.grid.addWidget(note, 0, 0)
        self.cards = cards
        self._place()

    def _place(self):
        self.columns = max(1, (self.viewport().width() - 12) // 206)
        for i, card in enumerate(self.cards):
            self.grid.addWidget(card, i // self.columns, i % self.columns)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.cards and max(1, (self.viewport().width() - 12) // 206) != self.columns:
            self._place()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, event):
        self.dropped.emit([Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()])
        event.acceptProposedAction()


def picture_card(path: Path, on_remove) -> tuple[QFrame, QVBoxLayout]:
    card = QFrame()
    card.setObjectName("card")
    card.setFixedWidth(196)
    layout = QVBoxLayout(card)
    layout.setContentsMargins(8, 8, 8, 8)
    image = QLabel(alignment=Qt.AlignCenter)
    image.setFixedHeight(110)
    pix = thumbnail(path, 176, 106)
    image.setText(tr("Cannot be opened")) if pix.isNull() else image.setPixmap(pix)
    image.setToolTip(path.name)
    layout.addWidget(image)
    remove = QToolButton(card)
    remove.setObjectName("remove")
    remove.setText("✕")
    remove.setToolTip(tr("Move to recycle bin"))
    remove.setAccessibleName(tr("Remove {name}", name=path.name))
    remove.setFixedSize(24, 24)
    remove.move(165, 5)
    remove.clicked.connect(lambda: on_remove(path))
    return card, layout


class EditorScreen(QWidget):
    closed = Signal()
    play = Signal(object)

    def __init__(self, game: GameFolder, sounds: Sounds | None = None, library: Library | None = None):
        super().__init__()
        self.game, self.sounds, self.library = game, sounds, library
        self.recording = Recording(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 18)
        head = QHBoxLayout()
        head.addWidget(button(tr("← My games"), self.closed.emit))
        title = QLabel(game.name)
        title.setTextFormat(Qt.PlainText)
        title.setObjectName("h1")
        head.addWidget(title)
        head.addStretch()
        head.addWidget(button(tr("Open the folder"), lambda: open_game_folder(game),
                              tip=tr("Put your files into the folders there. “What goes where.txt” explains them.")
                              if game.text_file else ""))
        head.addWidget(button(tr("Paste picture"), self.paste, tip=tr("Ctrl+V: puts a copied picture on this page")))
        head.addWidget(button(tr("Flashcards…"), lambda: FlashcardDialog(self.game, self).exec()))
        head.addWidget(button(tr("Check"), lambda: CheckDialog(self.game, self).exec(),
                              tip=tr("Lists what is missing or not used in this game")))
        head.addWidget(button(tr("Refresh"), self.refresh, tip=tr("Look again after changing files yourself")))
        self.play_button = button(tr("▶ Play"), lambda: self.play.emit(self.game), "primary")
        head.addWidget(self.play_button)
        layout.addLayout(head)
        self.notice = QLabel()
        self.notice.setTextFormat(Qt.PlainText)
        self.notice.setObjectName("notice")
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        self.tabs = QTabWidget()
        self.page_names: list[str] = []        # in English, whatever the tabs say
        self._add_tab(self._questions_tab(), QUESTIONS)
        self.effect_grids: dict[str, PictureGrid] = {}
        for kind, label, text in (
                ("reward", REWARDS, tr("Shown after a correct answer. A number in the file name sets the points: "
                                    "“Star 3.png” gives 3.")),
                ("special", SPECIAL, tr("Surprises such as swapping or stealing points.")),
                ("bad", BAD, tr("Bombs and other bad luck."))):
            self._add_tab(self._effects_tab(kind, text), label)
        self.icon_grids: dict[str, PictureGrid] = {}
        self._add_tab(self._icons_tab(
            ICONS, tr("Your own pictures for the letter and number boards. The picture named “default” is the normal look "
            "of every tile, with the letter or number written on it. A picture named “A”, “ㄱ” or “7” replaces that letter "
            "or number."), "icon_labels", tr("Write the letter or number on pictures that replace one")), ICONS_TAB)
        self._add_tab(self._icons_tab(
            BOXES, tr("Your own pictures for the three closed mystery boxes. The picture named “default” is used for all "
            "of them. Pictures named “1”, “2” and “3” give each box its own look."),
            "box_labels", tr("Write a question mark on the pictures")), BOXES_TAB)
        self._add_tab(self._sounds_tab(), SOUNDS_TAB)
        self._add_tab(self._options_tab(), OPTIONS_TAB)
        layout.addWidget(self.tabs, 1)
        self.setFocusPolicy(Qt.StrongFocus)
        self.refresh()
        QGuiApplication.instance().applicationStateChanged.connect(self._back_in_the_program)

    def _back_in_the_program(self, state):
        """Shows what was changed in questions.txt with another program."""
        if state == Qt.ApplicationActive and self.game.text_file and not QApplication.activeModalWidget() \
                and self.game.changed_outside():
            self.refresh()

    def _add_tab(self, page: QWidget, name: str) -> None:
        self.tabs.addTab(page, tr(name))
        self.page_names.append(name)

    def showEvent(self, event):
        super().showEvent(event)
        self.setFocus()          # so that Ctrl+V works at once

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Paste):
            self.paste()
        else:
            super().keyPressEvent(event)

    # -- pasting
    def paste(self):
        """Put the copied picture, or copied files, on the page that is open."""
        data = QGuiApplication.clipboard().mimeData()
        files = [Path(u.toLocalFile()) for u in data.urls() if u.isLocalFile()]
        page = self.page_names[self.tabs.currentIndex()]
        kind = next((k for k, name in KIND_FOLDER.items() if name == page), None)
        icons = {ICONS_TAB: ICONS, BOXES_TAB: BOXES}.get(page)
        if files:
            if kind:
                self._add_effects(kind, files)
            elif icons:
                self._add_icons(icons, files)
            elif page == SOUNDS_TAB:
                self._add_sounds(files)
            elif page == QUESTIONS:
                self.drop_on_questions(files)
            return
        image = QGuiApplication.clipboard().image() if data.hasImage() else None
        if image is None or image.isNull():
            QMessageBox.information(self, tr("Nothing to paste"), tr("Copy a picture first. On a web page, right-click the "
                                                              "picture and choose “Copy image”."))
            return
        q = self._current()
        if page in (SOUNDS_TAB, OPTIONS_TAB) or (page == QUESTIONS and not q):
            QMessageBox.information(self, tr("Choose where it goes"), tr("Open a question, or one of the pages with "
                                                                  "pictures, and paste again."))
            return
        ask = {QUESTIONS: tr("Answer for this picture:"),
               ICONS_TAB: tr("Name (default, or a letter or number such as A, ㄱ or 7):"),
               BOXES_TAB: tr("Name (default, 1, 2 or 3):")}.get(page, tr("Name, with points if you like (Star 3):"))
        name, ok = QInputDialog.getText(self, tr("Paste picture"), ask, text="default" if icons else "")
        if not ok:
            return

        def save(target: Path):
            if not image.save(str(target), "PNG"):
                raise OSError(tr("The picture could not be saved:\n{file}", file=target))
        try:
            if page == QUESTIONS:
                self.game.paste_picture(q, self._points(), name, save)
            else:
                save(self.game.new_picture_path(self.game.ensure_folder(icons or KIND_FOLDER[kind]), name, False))
        except OSError as err:
            show_error(self, err)
        self.refresh()

    # -- common
    def save(self) -> None:
        self._try(self.game.save)

    def _try(self, change, *values) -> bool:
        """Make a change on the disk.  When that fails, show why, and what is there now."""
        try:
            change(*values)
            return True
        except OSError as err:
            show_error(self, err)
            QTimer.singleShot(0, self.refresh)       # after the box or button that was used is finished
            return False

    def refresh(self) -> None:
        keep = self.list.currentRow()
        self.list.blockSignals(True)
        self.list.clear()
        self.questions = self.game.questions()
        for q in self.questions:
            item = QListWidgetItem(f"{q.text}  ({len(q.pictures)})")
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if q.use else Qt.Unchecked)
            if q.pictures:
                item.setIcon(QIcon(thumbnail(q.pictures[0].path, 40, 40)))
            self.list.addItem(item)
        self.list.setCurrentRow(min(max(keep, 0), self.list.count() - 1))
        self.list.blockSignals(False)
        self._show_question()
        for kind in self.effect_grids:
            self._show_effects(kind)
        for which in self.icon_grids:
            self._show_icons(which)
        self._show_sounds()
        self._check()

    def _check(self):
        problems = self.game.problems()
        self.notice.setText("\n".join(problems))
        self.notice.setVisible(bool(problems))
        self.play_button.setEnabled(self.game.picture_count() > 0)

    def _remove_effect(self, path: Path):
        self.recording.stop()
        recording = self.game.effect_recording(path)
        if any(p != path and fold(p.stem) == fold(path.stem) for kind in KIND_FOLDER
               for p in self.game.effect_media(kind) if self.game.effect_recording(p) == recording):
            recording = None         # another picture uses it
        if self._trash_all([path, recording] if recording else [path], path.name):
            self.refresh()

    def _remove_file(self, path: Path):
        if self._trash_all([path], path.name):
            self.refresh()

    def _remove_picture(self, picture):
        self.recording.stop()
        files = self.game.files_of(picture)
        if not files or picture.path not in files:         # another question shows this picture too
            if QMessageBox.question(self, tr("Remove"), tr("Take “{name}” out of this question? The picture stays in "
                                                           "the folder.", name=picture.path.name)) != QMessageBox.Yes:
                return
        elif not self._trash_all(files, picture.path.name):
            return
        self._try(self.game.forget_picture, picture)
        self.refresh()

    def _trash_all(self, files: list[Path], name: str) -> bool:
        what = "“{name}” and the files that belong to it" if len(files) > 2 or any(map(is_choice_file, files)) else \
            "“{name}” and its recording" if len(files) > 1 else "“{name}”"
        if not to_trash(self, files[0], tr(what, name=name)):
            return False
        for file in files[1:]:
            QFile.moveToTrash(str(file))
        return True

    def _sound_button(self, sound: Path | None, record, name: str, empty: str) -> QPushButton:
        """Adds a recording, or shows a menu for the one that is there.  record(file) puts it into the game."""
        b = QPushButton(tr("♪ Recording") if sound else empty)
        b.setProperty("kind", "" if sound else "link")
        b.setToolTip(sound.name if sound else tr("Your voice, or a sound file such as MP3"))
        menu = QMenu(b)
        if sound:
            menu.addAction(tr("Listen"), lambda: self.recording.play(sound))
        menu.addAction(tr("Record again…") if sound else tr("Record now…"), lambda: self._record_sound(name, record))
        menu.addAction(tr("Choose a sound file…"), lambda: self._choose_sound(record))
        if sound:
            menu.addAction(tr("Remove…"), lambda: self._remove_sound(sound))
        b.setMenu(menu)
        return b

    def _record_sound(self, name: str, record):
        self.recording.stop()
        dialog = RecordDialog(name, self)
        try:
            if dialog.exec() and dialog.file:
                record(dialog.file)
        except OSError as err:
            show_error(self, err)
        finally:
            dialog.clean_up()
            dialog.deleteLater()
        self.refresh()

    def _choose_sound(self, record):
        file, _ = QFileDialog.getOpenFileName(self, tr("Choose a recording"), "",
                                              file_filter(tr("Sound files"), SOUND_EXTS))
        if file and is_sound(Path(file)):
            self.recording.stop()
            self._try(record, Path(file))
            self.refresh()

    def _remove_sound(self, sound: Path):
        self.recording.stop()
        if to_trash(self, sound, tr("the recording “{name}”", name=sound.name)):
            self._try(self.game.forget_recording, sound)
            self.refresh()

    def _pick_files(self) -> list[str]:
        return QFileDialog.getOpenFileNames(self, tr("Choose pictures or videos"), "",
                                            file_filter(tr("Pictures and videos"), IMAGE_EXTS | VIDEO_EXTS))[0]

    # -- questions
    def _questions_tab(self) -> QWidget:
        page = QWidget()
        row = QHBoxLayout(page)
        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.setIconSize(QSize(40, 40))
        self.list.setFixedWidth(320)
        self.list.setWordWrap(True)
        self.list.currentRowChanged.connect(lambda _: self._show_question())
        self.list.itemChanged.connect(self._ticked)
        left.addWidget(self.list, 1)
        if self.game.text_file:
            move = QHBoxLayout()
            self.up = button(tr("↑ Up"), lambda: self.move_question(-1), tip=tr("Move this question up in the list"))
            self.down = button(tr("↓ Down"), lambda: self.move_question(1), tip=tr("Move this question down in the list"))
            move.addWidget(self.up)
            move.addWidget(self.down)
            left.addLayout(move)
        self.new_button = button(tr("+ New question"), self.new_question, "primary")
        left.addWidget(self.new_button)
        many = QPushButton(tr("Add many at once"))
        menu = QMenu(many)
        if self.game.text_file and self.library:
            menu.addAction(tr("Paste a word list…"), self.paste_words)
            menu.addAction(tr("Import a spreadsheet…"), self.import_sheet)
        menu.addAction(tr("Add folders of pictures…"), self.import_folder)
        if self.game.text_file:
            menu.addAction(tr("Use pictures that are in the game folder…"), self.use_waiting)
        many.setMenu(menu)
        left.addWidget(many)
        if self.game.text_file:
            file = QPushButton("questions.txt")
            file.setToolTip(tr("All questions and answers are in this text file. You can change them there too."))
            menu = QMenu(file)
            menu.addAction(tr("Open questions.txt"), lambda: open_folder(self.game.text_file))
            self.versions = menu.addMenu(tr("Go back to an earlier version"))
            menu.aboutToShow.connect(self._show_versions)
            file.setMenu(menu)
            left.addWidget(file)
        row.addLayout(left)
        self.right = QWidget()
        right = QVBoxLayout(self.right)
        right.setContentsMargins(8, 0, 0, 0)
        form = QHBoxLayout()
        self.question_label = QLabel(tr("Question"))
        form.addWidget(self.question_label)
        self.question_edit = PasteEdit()
        self.question_edit.editingFinished.connect(self._question_changed)
        form.addWidget(self.question_edit, 1)
        form.addWidget(button(tr("Add pictures…"), self.add_pictures, "primary"))
        if self.library:
            form.addWidget(button(tr("From the library…"), self.add_from_library))
        form.addWidget(button(tr("Remove"), self.remove_question, tip=tr("Move this question to the recycle bin")))
        right.addLayout(form)
        self.category_row = QWidget()
        category = QHBoxLayout(self.category_row)
        category.setContentsMargins(0, 0, 0, 0)
        category.addWidget(QLabel(tr("Category")))
        self.category_edit = PasteEdit()
        self.category_edit.setPlaceholderText(tr("Optional. Questions with the same category share a column."))
        self.category_edit.editingFinished.connect(self._category_changed)
        category.addWidget(self.category_edit)
        right.addWidget(self.category_row)
        practice = QHBoxLayout()
        practice.addWidget(QLabel(tr("Practice sentence")))
        self.sentence_edit = PasteEdit()
        self.sentence_edit.setPlaceholderText(tr("Optional, for example: It is ___.   The answer goes into the gap."))
        self.sentence_edit.editingFinished.connect(self._sentence_changed)
        practice.addWidget(self.sentence_edit, 1)
        self.question_sound_row = QHBoxLayout()
        practice.addLayout(self.question_sound_row)
        right.addLayout(practice)
        self.choices_box = QCheckBox(tr("Multiple choice, with the answers of the other pictures as choices"))
        self.choices_box.setToolTip(tr("A picture for which you wrote choices keeps its own."))
        self.choices_box.toggled.connect(self._make_choices)
        right.addWidget(self.choices_box)
        self.points_row = QWidget()
        points = QHBoxLayout(self.points_row)
        points.setContentsMargins(0, 0, 0, 0)
        points.addWidget(QLabel(tr("New pictures are worth")))
        self.new_points = QSpinBox(minimum=0, maximum=99999, singleStep=100, value=JEOPARDY_POINTS[0])
        self.new_points.setSpecialValueText(tr("No points yet"))
        self.new_points.setSuffix(tr(" points"))
        points.addWidget(self.new_points)
        if not self.game.text_file:
            points.addWidget(QLabel(tr("They go into a folder with that name.")))
        points.addStretch()
        right.addWidget(self.points_row)
        self.text_row = QWidget()              # the answer of a question without a picture
        text_row = QHBoxLayout(self.text_row)
        text_row.setContentsMargins(0, 0, 0, 0)
        text_row.addWidget(QLabel(tr("Answer")))
        self.text_answer = PasteEdit()
        self.text_answer.editingFinished.connect(self._text_answer_changed)
        text_row.addWidget(self.text_answer, 1)
        self.text_choices = button("", lambda: self._edit_choices(self._text_question()))
        text_row.addWidget(self.text_choices)
        self.text_points = QHBoxLayout()
        text_row.addLayout(self.text_points)
        right.addWidget(self.text_row)
        self.picture_hint = hint = QLabel(tr("The text under a picture is the possible answer. A new picture gets its file name as the answer, "
                         "and you can type another one. Leave it empty to show no answer."))
        hint.setWordWrap(True)
        hint.setObjectName("hint")
        right.addWidget(hint)
        self.picture_grid = PictureGrid()
        self.picture_grid.dropped.connect(self.drop_on_questions)
        right.addWidget(self.picture_grid, 1)
        row.addWidget(self.right, 1)
        return page

    def _current(self):
        i = self.list.currentRow()
        return self.questions[i] if 0 <= i < len(self.questions) else None

    def _show_question(self):
        q = self._current()
        if self.game.text_file:
            self.up.setEnabled(self.list.currentRow() > 0)
            self.down.setEnabled(-1 < self.list.currentRow() < self.list.count() - 1)
        self.question_edit.setText(q.text if q else "")
        self.question_edit.setEnabled(q is not None)
        self.sentence_edit.setText(q.sentence if q else "")
        self.sentence_edit.setEnabled(q is not None)
        self.choices_box.blockSignals(True)
        self.choices_box.setChecked(bool(q and q.make_choices))
        self.choices_box.setEnabled(q is not None)
        self.choices_box.blockSignals(False)
        clear(self.question_sound_row)
        if q:
            self.question_sound_row.addWidget(self._sound_button(
                q.sound, lambda file: self.game.record(q, None, file), tr("The question"), tr("+ Recording of the question")))
        jeopardy = self.game.settings.board == "jeopardy"
        folders = jeopardy and not self.game.text_file         # there a folder is a category
        self.question_label.setText(tr("Category") if folders else tr("Question"))
        self.new_button.setText(tr("+ New category") if folders else tr("+ New question"))
        self.category_row.setVisible(jeopardy and not folders)
        self.category_edit.setText(q.category if q else "")
        self.category_edit.setEnabled(q is not None)
        self.points_row.setVisible(jeopardy)
        self._show_text_question(q, jeopardy)
        cards = []
        for pic in q.pictures if q else []:
            if not pic.path:
                continue
            card, layout = picture_card(pic.path, lambda _, p=pic: self._remove_picture(p))
            if self.game.text_file and len(q.pictures) > 1:
                for step, sign, text in ((-1, "◀", tr("Move {name} forward", name=pic.path.name)),
                                         (1, "▶", tr("Move {name} back", name=pic.path.name))):
                    arrow = QToolButton(card)
                    arrow.setObjectName("remove")
                    arrow.setText(sign)
                    arrow.setToolTip(text)
                    arrow.setAccessibleName(text)
                    arrow.setFixedSize(24, 24)
                    arrow.move(5 if step < 0 else 31, 5)
                    arrow.setEnabled(pic is not q.pictures[0 if step < 0 else -1])
                    arrow.clicked.connect(lambda _=False, p=pic, s=step: self.move_picture(p, s))
            edit = PasteEdit(pic.answer)
            edit.setPlaceholderText(tr("No answer"))
            edit.setAccessibleName(tr("Answer for {name}", name=pic.path.name))
            edit.editingFinished.connect(lambda e=edit, p=pic: self._answer_changed(p, e.text().strip()))
            layout.addWidget(edit)
            layout.addWidget(self._sound_button(
                pic.sound, lambda file, p=pic: self.game.record(q, p, file), pic.path.stem, tr("+ Recording")))
            has = bool(pic.choices) and not pic.from_others
            layout.addWidget(button(tr("☰ {n} choices", n=len(pic.choices)) if has else tr("+ Choices"),
                                    lambda p=pic: self._edit_choices(p), "" if has else "link",
                                    tr("Make this a multiple choice question")))
            if jeopardy:
                value = self._points_box(q, pic.points)
                value.setAccessibleName(tr("Points for {name}", name=pic.path.name))
                value.currentIndexChanged.connect(
                    lambda _, c=value, p=pic: self._points_changed(q, p, c.currentData()))
                layout.addWidget(value)
            cards.append(card)
        self.picture_hint.setVisible(bool(cards))
        self.points_row.setVisible(jeopardy and (bool(cards) or not self.game.text_file))
        self.picture_grid.set_cards(cards, tr(
            "This question has no picture, so the class only sees the text. For pictures or short videos, drag them here "
            "or click “Add pictures”.") if self._text_question() else
                                    tr("Drag pictures or short videos here, or click “Add pictures”.") if q else
                                    tr("Click “New question” to begin, or drag folders of pictures here."))

    def _text_question(self):
        """The only 'picture' of a question without one."""
        q = self._current()
        return next((p for p in q.pictures if not p.path), None) if q else None

    def _show_text_question(self, q, jeopardy: bool):
        pic = self._text_question()
        self.text_row.setVisible(pic is not None)
        self.choices_box.setVisible(pic is None)
        clear(self.text_points)
        if not pic:
            return
        self.text_answer.setText(pic.answer)
        self.text_answer.setPlaceholderText(pic.solution or tr("No answer"))
        self.text_choices.setText(tr("☰ {n} choices", n=len(pic.choices)) if pic.choices else tr("+ Choices"))
        if jeopardy:
            value = self._points_box(q, pic.points)
            value.setAccessibleName(tr("Points for {name}", name=q.text))
            value.currentIndexChanged.connect(lambda _: self._points_changed(q, pic, value.currentData()))
            self.text_points.addWidget(value)

    def _text_answer_changed(self):
        pic = self._text_question()
        if pic:
            self._answer_changed(pic, self.text_answer.text().strip())

    # -- many at once
    def paste_words(self):
        dialog = ask_words(self.library, self)
        if dialog:
            self._add_rows(dialog)

    def import_sheet(self):
        dialog = ask_sheet(self.library, self)
        if dialog:
            self._add_rows(dialog)

    def _add_rows(self, dialog: RowsDialog):
        before = len(self.questions)
        self._try(self.game.add_rows, dialog.result_rows, dialog.text_questions)
        dialog.deleteLater()
        self.refresh()
        if len(self.questions) > before:
            self.list.setCurrentRow(before)

    def _from_library(self, add):
        """add(files) gets the chosen pictures, with their recordings beside them."""
        dialog = LibraryDialog(PictureLibrary(self.library), self, "many")
        if dialog.exec():
            with tempfile.TemporaryDirectory(prefix="gamemaker-") as temp:
                try:
                    files = [as_file(e, Path(temp)) for e in dialog.chosen]
                except OSError as err:
                    files = []
                    show_error(self, err)
                if files:
                    add(files)
        dialog.deleteLater()

    def add_from_library(self):
        q = self._current()
        if not q:
            return self.new_question()
        self._from_library(lambda files: self._copy_question(q, files))

    # -- earlier versions of questions.txt
    def _show_versions(self):
        self.versions.clear()
        for file in self.game.backups():
            self.versions.addAction(file.stem.removeprefix("questions ")[:19].replace(".", ":"), lambda f=file: self.go_back(f))
        self.versions.setEnabled(not self.versions.isEmpty())

    def go_back(self, file: Path):
        self.recording.stop()
        self._try(self.game.restore, file)
        self.refresh()

    @staticmethod
    def _points_box(q, selected: int) -> QComboBox:
        box = QComboBox()
        box.addItem(tr("No points yet"), 0)
        for v in sorted({*JEOPARDY_POINTS, *(p.points for p in q.pictures if p.points)}):
            box.addItem(tr("{n} points", n=v), v)
        box.setCurrentIndex(box.findData(selected))
        return box

    def _answer_changed(self, picture, text):
        if text != picture.answer:
            picture.answer = text
            if self._try(self.game.edit_answer, picture, text):
                self._check()

    def _edit_choices(self, picture):
        dialog = ChoiceDialog(picture, self)
        if dialog.exec() and dialog.choices != picture.choices and (dialog.choices or not picture.from_others):
            file = self.game.choice_file(picture)
            if dialog.choices or not file:
                self._try(self.game.edit_choices, picture, dialog.choices)
            elif not to_trash(self, file, tr("the choices “{name}”", name=file.name)):
                return
            QTimer.singleShot(0, self.refresh)   # after the button that was clicked is finished
        dialog.deleteLater()

    def _points_changed(self, q, picture, points):
        self.recording.stop()
        self._try(self.game.set_points, q, picture, points)
        QTimer.singleShot(0, self.refresh)   # after the box that was clicked is finished

    def _question_changed(self):
        q, text = self._current(), self.question_edit.text().strip()
        if q and text and text != q.text:
            q.text = text
            self._try(self.game.edit_question, q, "text", text)
            self.list.blockSignals(True)
            self.list.currentItem().setText(f"{text}  ({len(q.pictures)})")
            self.list.blockSignals(False)

    def _sentence_changed(self):
        q, text = self._current(), self.sentence_edit.text().strip()
        if q and text != q.sentence:
            q.sentence = text
            self._try(self.game.edit_question, q, "sentence", text)

    def _category_changed(self):
        q, text = self._current(), self.category_edit.text().strip()
        if q and text != q.category:
            q.category = text
            if self._try(self.game.edit_question, q, "category", text):
                self._check()

    def _make_choices(self, on: bool):
        q = self._current()
        if q:
            self._try(self.game.edit_question, q, "choices", on)
            self.refresh()

    def _ticked(self, item):
        q = self.questions[self.list.row(item)]
        use = item.checkState() == Qt.Checked
        if use != q.use:
            q.use = use
            if self._try(self.game.edit_question, q, "use", use):
                self._check()

    def new_question(self):
        text, ok = QInputDialog.getText(self, tr("New question"), tr("Category:") if self.game.settings.board == "jeopardy" and not self.game.text_file
                                        else tr("Question:"))
        if ok and text.strip():
            try:
                position = self.game.new_question(text)
            except OSError as err:
                return show_error(self, err)
            self.refresh()
            self.list.setCurrentRow(position)

    def move_question(self, step: int):
        q, row = self._current(), self.list.currentRow()
        if q and self._try(self.game.move_question, q, step):
            self.refresh()
            self.list.setCurrentRow(row + step)

    def move_picture(self, picture, step: int):
        if self._try(self.game.move_picture, picture, step):
            QTimer.singleShot(0, self.refresh)       # after the arrow is finished

    def use_waiting(self):
        """A question with the pictures of a folder that the teacher put into the game folder."""
        waiting = self.game.waiting_folders()
        if not waiting:
            return QMessageBox.information(self, tr("No pictures found"), tr(
                "All pictures in the game folder are in a question already. Click “Open the folder” to put more into it."))
        names = [f"{name}  ({pictures(len(files))})" for name, files in waiting]
        name, ok = QInputDialog.getItem(self, tr("Use pictures"), tr("Which pictures?"), names, 0, False)
        if not ok:
            return
        text, ok = QInputDialog.getText(self, tr("Use pictures"), tr("Question for these pictures:"))
        if ok and text.strip():
            files = waiting[names.index(name)][1]
            try:
                position = self.game.new_question(text)
                self.game.add_pictures(self.game.questions()[position], files, self._points())
            except OSError as err:
                show_error(self, err)
                return self.refresh()
            self.refresh()
            self.list.setCurrentRow(position)

    def import_folder(self):
        path = QFileDialog.getExistingDirectory(self, tr("Choose a folder of pictures, or a folder that holds several"))
        if path:
            self.add_folders([Path(path)])

    def add_folders(self, folders: list[Path]):
        added, last = 0, None
        try:
            for folder in folders:
                for sub in question_folders_in(folder):
                    last = self.game.import_question(sub)
                    added += 1
        except OSError as err:
            show_error(self, err)
        self.refresh()
        if last is not None:
            self.list.setCurrentRow(last)
        elif not added:
            QMessageBox.information(self, tr("No pictures found"), tr("There are no pictures in that folder."))

    def add_pictures(self):
        q = self._current()
        if not q:
            return self.new_question()
        self._copy_question(q, self._pick_files())

    def _copy_question(self, q, files):
        files = [Path(f) for f in files]
        self.recording.stop()
        rest = []
        for f in files:       # recordings and choices go to the picture with the same name
            owner = next((p for p in q.pictures if p.path and fold(p.path.stem) == fold(f.stem)), None)
            if is_sound(f) and (owner or f.stem.casefold() == "question"):
                try:
                    self.game.record(q, owner, f)
                except OSError as err:
                    return show_error(self, err)
            elif is_choice_file(f) and owner:
                try:
                    self.game.import_choices(owner, f)
                except OSError as err:
                    return show_error(self, err)
            else:
                rest.append(f)
        if files and not rest:
            return self.refresh()
        files = rest
        if files:
            self._copy(lambda: self.game.add_pictures(q, files, self._points()))

    def _points(self) -> int:
        """The points for new pictures."""
        return self.new_points.value() if self.game.settings.board == "jeopardy" else 0

    def _copy(self, copy):
        """copy() returns how many files it took."""
        try:
            count = copy()
        except OSError as err:
            count = 1
            show_error(self, err)
        self.refresh()
        if not count:
            QMessageBox.information(self, tr("No pictures added"), tr("Those files are not pictures this app can show. "
                                                               "Use JPG, PNG, GIF, WEBP or MP4."))

    def drop_on_questions(self, paths: list[Path]):
        folders = [p for p in paths if p.is_dir()]
        files = [p for p in paths if p.is_file()]
        if folders:
            self.add_folders(folders)
        q = self._current()
        if files and q:
            self._copy_question(q, files)
        elif files:
            QMessageBox.information(self, tr("Make a question first"), tr("Click “New question”, then drop the pictures."))

    def remove_question(self):
        q = self._current()
        if not q:
            return
        self.recording.stop()
        files, what = self.game.files_of_question(q), tr("“{name}” with {pictures}", name=q.text,
                                                         pictures=pictures(len(q.pictures)))
        if files:
            if not to_trash(self, files[0], what):
                return
            for file in files[1:]:
                QFile.moveToTrash(str(file))
        elif QMessageBox.question(self, tr("Remove"), tr("Remove the question “{name}”?", name=q.text)) != QMessageBox.Yes:
            return
        self._try(self.game.forget_question, q)
        self.refresh()

    # -- rewards and effects
    def _effects_tab(self, kind: str, text: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        row = QHBoxLayout()
        hint = QLabel(text)
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        row.addWidget(hint, 1)
        row.addWidget(button(tr("Add pictures…"), lambda: self._add_effects(kind, self._pick_files()), "primary"))
        if self.library:
            row.addWidget(button(tr("From the library…"), lambda: self._from_library(
                lambda files: self._add_effects(kind, files))))
        layout.addLayout(row)
        grid = PictureGrid()
        grid.dropped.connect(lambda paths: self._add_effects(
            kind, [f for p in paths for f in (sorted(p.iterdir()) if p.is_dir() else [p])]))
        layout.addWidget(grid, 1)
        self.effect_grids[kind] = grid
        return page

    def _add_effects(self, kind, files):
        if files:
            self._copy(lambda: self.game.add_effects(kind, files))

    def _show_effects(self, kind: str):
        cards = []
        for effect in self.game.effects(kind):
            card, layout = picture_card(effect.path, self._remove_effect)
            name = QLabel(effect.title or tr("(no title)"))
            name.setTextFormat(Qt.PlainText)
            name.setWordWrap(True)
            layout.addWidget(name)
            choice = None
            if kind != "reward":
                choice = QComboBox()
                for key, label in (SPECIAL_ACTIONS if kind == "special" else BAD_ACTIONS).items():
                    choice.addItem(tr(label), key)
                choice.setCurrentIndex(choice.findData(effect.action))
                choice.setMinimumContentsLength(8)
                choice.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
                choice.setToolTip(choice.currentText())
                layout.addWidget(choice)
            amount = QSpinBox(minimum=0, maximum=9999, value=effect.amount or 0)
            amount.setSpecialValueText(tr("Random points"))
            amount.setSuffix(tr(" points"))
            amount.setEnabled(effect.action not in NO_AMOUNT)
            layout.addWidget(amount)
            layout.addWidget(self._sound_button(
                self.game.effect_recording(effect.path),
                lambda file, p=effect.path: self.game.set_effect_recording(p, file), effect.path.stem, tr("+ Recording")))

            def changed(_=None, p=effect.path, c=choice, a=amount):
                entry = {"amount": a.value()}
                if c is not None:
                    entry["action"] = c.currentData()
                    c.setToolTip(c.currentText())
                    a.setEnabled(c.currentData() not in NO_AMOUNT)
                self.game.settings.effects[self.game.effect_key(kind, p)] = entry
                self.save()
            amount.valueChanged.connect(changed)
            if choice is not None:
                choice.currentIndexChanged.connect(changed)
            cards.append(card)
        self.effect_grids[kind].set_cards(
            cards, tr("Drag pictures here, or click “Add pictures”. Without reward pictures, the game shows a star.")
            if kind == "reward" else
            tr("Drag pictures here, or click “Add pictures”. Without pictures here, the game leaves these out."))

    # -- pictures for the tiles and the mystery boxes
    def _icons_tab(self, which: str, text: str, setting: str, option: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        row = QHBoxLayout()
        hint = QLabel(text)
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        row.addWidget(hint, 1)
        row.addWidget(button(tr("Add pictures…"), lambda: self._add_icons(
            which, QFileDialog.getOpenFileNames(self, tr("Choose pictures"), "", picture_filter())[0]), "primary"))
        layout.addLayout(row)
        labels = QCheckBox(option, checked=getattr(self.game.settings, setting))
        labels.toggled.connect(lambda v: self._set(setting, v))
        layout.addWidget(labels)
        grid = PictureGrid()
        grid.dropped.connect(lambda paths: self._add_icons(
            which, [f for p in paths for f in (sorted(p.iterdir()) if p.is_dir() else [p])]))
        layout.addWidget(grid, 1)
        self.icon_grids[which] = grid
        return page

    def _add_icons(self, which: str, files):
        files = [f for f in map(Path, files) if is_image(f)]
        if files:
            try:
                folder = self.game.ensure_folder(which)
            except OSError as err:
                return show_error(self, err)
            self._copy_into(folder, files)

    def _make_default(self, which: str, path: Path):
        try:
            self.game.make_default_icon(which, path)
        except OSError as err:
            show_error(self, err)
        QTimer.singleShot(0, self.refresh)

    def _show_icons(self, which: str):
        named, unused = self.game.icons(which)
        cards = []
        order = sorted(named, key=lambda n: (n != DEFAULT_ICON, n.isdigit(), n.zfill(2)))
        for path in [named[n] for n in order] + unused:
            card, layout = picture_card(path, self._remove_file)
            if path in unused:
                note = QLabel(tr("“{name}” is not used", name=path.name))
                note.setTextFormat(Qt.PlainText)
                note.setWordWrap(True)
                layout.addWidget(note)
                layout.addWidget(button(tr("Use as default"), lambda p=path: self._make_default(which, p)))
            elif icon_label(path) == DEFAULT_ICON:
                layout.addWidget(QLabel(tr("Normal look of the tiles") if which == ICONS else tr("Normal look of the boxes")))
            else:
                layout.addWidget(QLabel(tr("Replaces {name}" if which == ICONS else "Box {name}", name=icon_label(path))))
            cards.append(card)
        self.icon_grids[which].set_cards(
            cards, tr("Drag pictures here, or click “Add pictures”. Without pictures, the board shows normal letters and numbers.")
            if which == ICONS else
            tr("Drag pictures here, or click “Add pictures”. Without pictures, the boxes show a question mark."))

    # -- sound effects
    def _sounds_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        hint = QLabel(tr("Your own sounds instead of the built-in ones. In the folder “{folder}”, the file name says "
                      "when a sound plays, such as “correct.mp3”. Of “correct 1.mp3” and “correct 2.mp3”, the game picks "
                      "one at random. A recording beside a reward or effect picture goes before these sounds.",
                         folder=self.game.folder_path(EFFECT_SOUNDS).relative_to(self.game.path).as_posix()))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.sound_grid = PictureGrid()
        self.sound_grid.grid.setRowStretch(99, 1)          # keeps the cards low
        self.sound_grid.dropped.connect(lambda paths: self._add_sounds(
            [f for p in paths for f in (sorted(p.iterdir()) if p.is_dir() else [p])]))
        layout.addWidget(self.sound_grid, 1)
        return page

    def _sound_card(self, title: str, text: str) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("card")
        card.setFixedWidth(196)
        layout = QVBoxLayout(card)
        name = QLabel(title)
        name.setStyleSheet("font-weight:bold")
        files = QLabel(text)
        files.setObjectName("hint")
        for label in (name, files):
            label.setTextFormat(Qt.PlainText)
            label.setWordWrap(True)
            layout.addWidget(label)
        layout.addStretch()
        return card, layout

    def _show_sounds(self):
        named, unused = self.game.effect_sounds()
        folder = self.game.folder_path(EFFECT_SOUNDS)
        cards = []
        for event, title in SOUND_EVENTS.items():
            own = named.get(event, [])
            card, layout = self._sound_card(tr(title), tr("File name: {name}", name=event))
            if not own and self.sounds:
                layout.addWidget(button(tr("Listen"), lambda e=event: self.sounds.play(BUILT_IN.get(e, e), always=True)))
            for path in own or [None]:
                b = self._sound_button(path, lambda file, d=path.parent if path else folder, s=path.stem if path else event:
                                       self.game.set_sound(d, s, file),
                                       tr(title), tr("+ Your own sound"))
                if own:
                    b.setText(path.name)
                layout.addWidget(b)
            cards.append(card)
        for path in unused:
            card, layout = self._sound_card(tr("“{name}” is not used", name=path.name),
                                            tr("Use one of these names: {names}", names=", ".join(SOUND_EVENTS)))
            layout.addWidget(button(tr("Remove…"), lambda p=path: self._remove_sound(p)))
            cards.append(card)
        self.sound_grid.set_cards(cards, "")

    def _add_sounds(self, files):
        files = [f for f in map(Path, files) if is_sound(f)]
        good = [f for f in files if sound_event(f)]
        self.recording.stop()
        try:
            for f in good:
                self.game.set_sound(self.game.ensure_folder(EFFECT_SOUNDS), f.stem, f)
        except OSError as err:
            show_error(self, err)
        self.refresh()
        if len(good) < max(len(files), 1):
            QMessageBox.information(self, tr("Sounds"), tr(
                "The name of a sound file says when it plays. Use one of these names: {names}",
                names=", ".join(SOUND_EVENTS)))

    # -- options
    def _options_tab(self) -> QWidget:
        s = self.game.settings
        page = QWidget()
        outer = QHBoxLayout(page)

        self.option_boxes: dict[str, QWidget] = {}

        def spin(name, low, high, suffix="", zero=""):
            w = QSpinBox(minimum=low, maximum=high, value=getattr(s, name), suffix=suffix)
            if zero:
                w.setSpecialValueText(zero)
            w.valueChanged.connect(lambda v: self._set(name, v))
            self.option_boxes[name] = w
            return w

        def check(name, text):
            w = QCheckBox(text, checked=getattr(s, name))
            w.toggled.connect(lambda v: self._set(name, v))
            self.option_boxes[name] = w
            return w

        def combo(name, items):
            w = QComboBox()
            for key, label in items:
                w.addItem(tr(label), key)
            w.setCurrentIndex(max(0, w.findData(getattr(s, name))))
            w.currentIndexChanged.connect(lambda _: self._set(name, w.currentData()))
            self.option_boxes[name] = w
            return w

        board = QGroupBox(tr("Board"))
        form = QFormLayout(board)
        form.addRow(tr("Type"), combo("board", BOARDS.items()))
        form.addRow(tr("Colours"), combo("theme", [(t, t) for t in THEMES]))
        form.addRow(tr("Number of tiles"), spin("tiles", 0, 60, zero=tr("One for each picture")))
        form.addRow(check("fixed_order", tr("Keep the questions in the order of the list")))
        form.addRow(check("scramble", tr("Mix the letters or numbers on the board")))
        for stem, text in (("background", tr("Background picture")),):
            row = QHBoxLayout()
            row.addWidget(button(tr("Choose…"), lambda st=stem: self._choose_extra(st)))
            row.addWidget(button(tr("Remove"), lambda st=stem: self._remove_extra(st)))
            form.addRow(text, row)
        hint = QLabel(tr("A letter board has up to 26 tiles, 24 with Korean letters, or 14 with Korean "
                      "syllables. A Jeopardy board has up to 6 categories. "
                      "Only Jeopardy keeps the score. When there are more folders or pictures than the board "
                      "needs, every new game picks some at random. In a fixed order it takes the first ones."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        form.addRow(hint)

        play = QGroupBox(tr("Points and effects"))
        form2 = QFormLayout(play)
        form2.addRow(tr("Chance of a reward"), spin("chance_reward", 0, 100))
        form2.addRow(tr("Chance of a special effect"), spin("chance_special", 0, 100))
        form2.addRow(tr("Chance of a bad effect"), spin("chance_bad", 0, 100))
        form2.addRow(tr("Most points when a\npicture has no number"), spin("max_points", 0, 100, zero=tr("No points")))
        form2.addRow(tr("Timer"), spin("timer", 3, 300, tr(" seconds")))
        form2.addRow(check("wrong_loses", tr("Jeopardy: a wrong answer loses points")))
        form2.addRow(check("sound", tr("Sound effects")))
        hint2 = QLabel(tr("The three chances are compared with each other: 60, 25 and 15 means a reward "
                       "about 60 times out of 100. Set one to 0 to switch it off."))
        hint2.setObjectName("hint")
        hint2.setWordWrap(True)
        form2.addRow(hint2)
        extras = QGroupBox(tr("Extras"))
        form3 = QVBoxLayout(extras)
        form3.addWidget(QLabel(tr("After a correct answer")))
        form3.addWidget(combo("after_correct", AFTER_CORRECT.items()))
        for name, text in (("hints", tr("Hint button")), ("choices", tr("Multiple choice, where\nyou wrote choices")), ("sentences", tr("Practice sentences")),
                           ("recordings", tr("Play recordings by themselves")),
                           ("final_round", tr("Jeopardy: final round with bets")),
                           ("winner_screen", tr("Jeopardy: winner screen with\npodium and confetti"))):
            form3.addWidget(check(name, text))
        hint3 = QLabel(tr("Hints show the answer letter by letter. The mystery boxes hide a reward, a special effect "
                       "and a bad effect. One reward or effect uses the chances on the left. Straight back to the board "
                       "shows neither; Jeopardy still adds the points of the tile."))
        hint3.setObjectName("hint")
        hint3.setWordWrap(True)
        form3.addWidget(hint3)
        form2.setRowWrapPolicy(QFormLayout.WrapLongRows)
        form3.addStretch()
        for group in (board, play, extras):
            outer.addWidget(group, 1)          # full height, so that long hints are not cut off
        area = QScrollArea(widgetResizable=True)
        area.setFrameShape(QFrame.NoFrame)
        area.setWidget(page)
        whole = QWidget()
        layout = QVBoxLayout(whole)
        self.styles = StyleChoice(style_of(s))
        self.styles.chosen.connect(self._use_style)
        layout.addWidget(self.styles)
        layout.addWidget(area, 1)
        return whole

    def _use_style(self, name: str):
        use_style(self.game.settings, name)
        for option in STYLES[name]:
            box, value = self.option_boxes[option], getattr(self.game.settings, option)
            box.blockSignals(True)
            if isinstance(box, QCheckBox):
                box.setChecked(value)
            elif isinstance(box, QComboBox):
                box.setCurrentIndex(box.findData(value))
            else:
                box.setValue(value)
            box.blockSignals(False)
        self.save()

    def _set(self, name, value):
        setattr(self.game.settings, name, value)
        self.save()
        self.styles.show_style(style_of(self.game.settings))
        if name == "board":
            self.refresh()            # Jeopardy shows points under each picture

    def _choose_extra(self, stem: str):
        file, _ = QFileDialog.getOpenFileName(self, tr("Choose a picture"), "", picture_filter())
        if file and is_image(Path(file)):
            source = Path(file)
            try:
                data = source.read_bytes()
                old = self.game.extra_image(stem)
                target = self.game.extra_folder() / (stem + source.suffix.lower())
                target.parent.mkdir(parents=True, exist_ok=True)
                if old and old != target:
                    old.unlink()
                target.write_bytes(data)
            except OSError as err:
                return show_error(self, err)
            QMessageBox.information(self, tr("Saved"), tr("The background picture is set."))

    def _remove_extra(self, stem: str):
        old = self.game.extra_image(stem)
        if old:
            to_trash(self, old, tr("the background picture"))
