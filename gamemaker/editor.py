"""The teacher's screens: the list of games and the game editor."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QFile, QSize, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication, QIcon, QKeySequence
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame,
                               QGridLayout, QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSpinBox,
                               QTabWidget, QToolButton, QVBoxLayout, QWidget)

from .library import (BAD, BAD_ACTIONS, BOARDS, BOXES, DEFAULT_ICON, ICONS, IMAGE_EXTS, JEOPARDY_POINTS, KIND_FOLDER, REWARDS, SOUND_EXTS, SPECIAL, SPECIAL_ACTIONS, VIDEO_EXTS,
                      GameFolder, Library, fold, icon_label, is_image, is_media,
                      is_sound, points_of, sound_for)
from .flashcards import GRIDS, PAPERS, STYLES, make_pdf, printable
from .recorder import RecordDialog
from .sharing import ShareError, open_shared, save_game
from .widgets import THEMES, Recording, thumbnail



def _filter(title: str, extensions: set[str]) -> str:
    return f"{title} (" + " ".join(f"*{e} *{e.upper()}" for e in sorted(extensions)) + ")"


PICTURE_FILTER = _filter("Pictures", IMAGE_EXTS)
MEDIA_FILTER = _filter("Pictures and videos", IMAGE_EXTS | VIDEO_EXTS)
SOUND_FILTER = _filter("Sound files", SOUND_EXTS)
NO_AMOUNT = {"swap", "double", "mystery", "half", "zero", "skip"}


def button(text: str, slot, kind: str = "", tip: str = "") -> QPushButton:
    b = QPushButton(text)
    b.setProperty("kind", kind)
    b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda: slot())
    return b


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


def to_trash(parent: QWidget, path: Path, what: str) -> bool:
    """Ask, then move to the recycle bin.  Never deletes for good."""
    if QMessageBox.question(parent, "Move to recycle bin", f"Move {what} to the recycle bin?") != QMessageBox.Yes:
        return False
    if QFile.moveToTrash(str(path)):
        return True
    QMessageBox.warning(parent, "Not removed", "This folder has no recycle bin, so nothing was removed. "
                                               f"You can delete it yourself:\n{path}")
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
    QMessageBox.warning(parent, "That did not work", str(err))


# ----------------------------------------------------------------- home

class NewGameDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("New game")
        form = QFormLayout(self)
        self.name = QLineEdit()
        self.name.setPlaceholderText("For example: Unit 4 Transport")
        self.board = QComboBox()
        for key, label in BOARDS.items():
            self.board.addItem(label, key)
        form.addRow("Name", self.name)
        form.addRow("Board", self.board)
        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        box.button(QDialogButtonBox.Ok).setText("Create")
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        self.name.textChanged.connect(lambda t: box.button(QDialogButtonBox.Ok).setEnabled(bool(t.strip())))
        box.button(QDialogButtonBox.Ok).setEnabled(False)
        form.addRow(box)
        self.setMinimumWidth(420)


class FlashcardDialog(QDialog):
    def __init__(self, game: GameFolder, parent=None):
        super().__init__(parent)
        self.game = game
        self.setWindowTitle("Flashcards")
        self.setMinimumWidth(480)
        form = QFormLayout(self)
        self.style_box, self.count, self.paper = QComboBox(), QComboBox(), QComboBox()
        for key, label in STYLES.items():
            self.style_box.addItem(label, key)
        for n in GRIDS:
            self.count.addItem(str(n), n)
        self.count.setCurrentIndex(1)
        self.paper.addItems(list(PAPERS))
        form.addRow("Kind", self.style_box)
        form.addRow("On each page", self.count)
        form.addRow("Paper", self.paper)
        self.list = QListWidget()
        self.questions = [q for q in game.questions() if q.pictures]
        for q in self.questions:
            item = QListWidgetItem(f"{q.text}  ({len(printable([q]))})")
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if q.use else Qt.Unchecked)
            self.list.addItem(item)
        form.addRow("Questions", self.list)
        self.info = QLabel()
        self.info.setObjectName("hint")
        self.info.setWordWrap(True)
        form.addRow(self.info)
        box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        self.save_button = box.button(QDialogButtonBox.Save)
        self.save_button.setText("Save as PDF…")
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
        text = f"{n} picture{'' if n == 1 else 's'}. Videos are left out."
        if self.style_box.currentData() == "two_sided":
            text += " Print on both sides of the paper, and choose “flip on long edge”."
        self.info.setText(text)
        self.save_button.setEnabled(n > 0)

    def _save(self):
        folder = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        file, _ = QFileDialog.getSaveFileName(self, "Save flashcards",
                                              str(Path(folder) / f"{self.game.name} flashcards.pdf"), "PDF (*.pdf)")
        if not file:
            return
        target = Path(file if file.lower().endswith(".pdf") else file + ".pdf")
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            make_pdf(self.cards(), target, self.style_box.currentData(), self.count.currentData(),
                     self.paper.currentText())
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
        self.setWindowTitle("Class lists")
        self.resize(560, 440)
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        left = QVBoxLayout()
        self.list = QListWidget()
        left.addWidget(self.list)
        left.addWidget(button("+ New class", self._new))
        left.addWidget(button("Remove class", self._remove))
        row.addLayout(left, 1)
        right = QVBoxLayout()
        right.addWidget(QLabel("Students, one name on each line"))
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
        name, ok = QInputDialog.getText(self, "New class", "Name of the class:")
        if ok:
            self.add_class(name.strip())

    def _remove(self):
        name = self.current_name()
        if name and QMessageBox.question(self, "Remove class", f"Remove the list of “{name}”?") == QMessageBox.Yes:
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


class HomeScreen(QWidget):
    play = Signal(object)
    edit = Signal(object)

    def __init__(self, library: Library):
        super().__init__()
        self.library = library
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 18)
        head = QHBoxLayout()
        title = QLabel("My games")
        title.setObjectName("h1")
        head.addWidget(title)
        head.addStretch()
        head.addWidget(button("Class lists…", lambda: ClassListDialog(self.library, self).exec(),
                              tip="Names for the student picker"))
        head.addWidget(button("Open a game folder…", self.link, tip="Use a game that is stored somewhere else, "
                                                                    "such as a USB stick"))
        head.addWidget(button("Open a shared game…", self.open_shared, tip="A game that was saved as one file"))
        head.addWidget(button("+ New game", self.create, "primary"))
        layout.addLayout(head)
        self.where = QLabel()
        self.where.setTextFormat(Qt.PlainText)
        self.where.setObjectName("hint")
        row = QHBoxLayout()
        row.addWidget(self.where)
        row.addWidget(button("Change…", self.change_root, "link"))
        row.addStretch()
        layout.addLayout(row)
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
            self.refresh()

    def refresh(self) -> None:
        clear(self.grid)
        self.where.setText(f"Games are kept in {self.library.root}")
        try:
            games = self.library.games()
        except OSError as err:
            games = []
            self.where.setText(f"This folder cannot be read: {err}")
        for i, game in enumerate(games):
            self.grid.addWidget(self._card(game), i // self.columns, i % self.columns)
        if not games:
            self.grid.addWidget(QLabel("No games here yet. Click “New game” to make the first one."), 0, 0)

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
        info = QLabel(f"{BOARDS[game.settings.board]}  ·  {count} picture{'' if count == 1 else 's'}")
        info.setObjectName("hint")
        row = QHBoxLayout()
        go = button("▶ Play", lambda: self.play.emit(game), "primary")
        go.setEnabled(count > 0)
        more = QToolButton()
        more.setText("More")
        more.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(more)
        menu.addAction("Open the folder", lambda: open_folder(game.path))
        menu.addAction("Make a copy", lambda: self.duplicate(game))
        share = menu.addAction("Share as one file…", lambda: self.share(game))
        cards = menu.addAction("Print flashcards…", lambda: FlashcardDialog(game, self).exec())
        share.setEnabled(count > 0)
        cards.setEnabled(count > 0)
        if game.path in self.library.linked:
            menu.addAction("Remove from this list", lambda: self.unlink(game))
        else:
            menu.addAction("Move to recycle bin…", lambda: self.remove(game))
        more.setMenu(menu)
        row.addWidget(go, 1)
        row.addWidget(button("Edit", lambda: self.edit.emit(game)))
        row.addWidget(more)
        for w in (picture, name, info):
            layout.addWidget(w)
        layout.addStretch()
        layout.addLayout(row)
        return card

    def create(self):
        dialog = NewGameDialog(self)
        if dialog.exec():
            try:
                game = self.library.create(dialog.name.text(), dialog.board.currentData())
            except OSError as err:
                return show_error(self, err)
            self.edit.emit(game)

    def link(self):
        path = QFileDialog.getExistingDirectory(self, "Choose the folder of a game", str(self.library.root))
        if path:
            game = self.library.link(Path(path))
            self.refresh()
            if not game.picture_count():
                QMessageBox.information(self, "No question pictures yet",
                                        "This folder has no question folders with pictures in it. "
                                        "Click Edit to add some.")

    def share(self, game):
        folder = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        file, _ = QFileDialog.getSaveFileName(self, "Share a game", str(Path(folder) / f"{game.name}.zip"),
                                              "Shared game (*.zip)")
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
        QMessageBox.information(self, "Ready to share", f"Send this file to a colleague:\n{target}\n\n"
                                "They open it with “Open a shared game”. Your class lists are not in it.")

    def open_shared(self):
        file, _ = QFileDialog.getOpenFileName(self, "Open a shared game", "", "Shared game (*.zip)")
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
        QMessageBox.information(self, "Game added", f"“{game.name}” is now in your games.")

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

    def remove(self, game):
        if to_trash(self, game.path, f"the game “{game.name}” and all its pictures"):
            self.refresh()

    def change_root(self):
        path = QFileDialog.getExistingDirectory(self, "Choose where your games are kept", str(self.library.root))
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
    image.setText("Cannot be opened") if pix.isNull() else image.setPixmap(pix)
    image.setToolTip(path.name)
    layout.addWidget(image)
    remove = QToolButton(card)
    remove.setObjectName("remove")
    remove.setText("✕")
    remove.setToolTip("Move to recycle bin")
    remove.setAccessibleName(f"Remove {path.name}")
    remove.setFixedSize(24, 24)
    remove.move(165, 5)
    remove.clicked.connect(lambda: on_remove(path))
    return card, layout


class EditorScreen(QWidget):
    closed = Signal()
    play = Signal(object)

    def __init__(self, game: GameFolder):
        super().__init__()
        self.game = game
        self.recording = Recording(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 18)
        head = QHBoxLayout()
        head.addWidget(button("← My games", self.closed.emit))
        title = QLabel(game.name)
        title.setTextFormat(Qt.PlainText)
        title.setObjectName("h1")
        head.addWidget(title)
        head.addStretch()
        head.addWidget(button("Open the folder", lambda: open_folder(game.path)))
        head.addWidget(button("Paste picture", self.paste, tip="Ctrl+V: puts a copied picture on this page"))
        head.addWidget(button("Flashcards…", lambda: FlashcardDialog(self.game, self).exec()))
        head.addWidget(button("Refresh", self.refresh, tip="Look again after changing files yourself"))
        self.play_button = button("▶ Play", lambda: self.play.emit(self.game), "primary")
        head.addWidget(self.play_button)
        layout.addLayout(head)
        self.notice = QLabel()
        self.notice.setTextFormat(Qt.PlainText)
        self.notice.setObjectName("notice")
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._questions_tab(), "Questions")
        self.effect_grids: dict[str, PictureGrid] = {}
        for kind, label, text in (
                ("reward", REWARDS, "Shown after a correct answer. A number in the file name sets the points: "
                                    "“Star 3.png” gives 3."),
                ("special", SPECIAL, "Surprises such as swapping or stealing points."),
                ("bad", BAD, "Bombs and other bad luck.")):
            self.tabs.addTab(self._effects_tab(kind, text), label)
        self.icon_grids: dict[str, PictureGrid] = {}
        self.tabs.addTab(self._icons_tab(
            ICONS, "Your own pictures for the letter and number boards. The picture named “default” is the normal look "
            "of every tile, with the letter or number written on it. A picture named “A”, “ㄱ” or “7” replaces that letter "
            "or number.", "icon_labels", "Write the letter or number on pictures that replace one"), "Question Icons")
        self.tabs.addTab(self._icons_tab(
            BOXES, "Your own pictures for the three closed mystery boxes. The picture named “default” is used for all "
            "of them. Pictures named “1”, “2” and “3” give each box its own look.",
            "box_labels", "Write a question mark on the pictures"), "Mystery Boxes")
        self.tabs.addTab(self._options_tab(), "Options")
        layout.addWidget(self.tabs, 1)
        self.setFocusPolicy(Qt.StrongFocus)
        self.refresh()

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
        page = self.tabs.tabText(self.tabs.currentIndex())
        kind = next((k for k, name in KIND_FOLDER.items() if name == page), None)
        icons = {"Question Icons": ICONS, "Mystery Boxes": BOXES}.get(page)
        if files:
            if kind:
                self._add_effects(kind, files)
            elif icons:
                self._add_icons(icons, files)
            elif page == "Questions":
                self.drop_on_questions(files)
            return
        image = QGuiApplication.clipboard().image() if data.hasImage() else None
        if image is None or image.isNull():
            QMessageBox.information(self, "Nothing to paste", "Copy a picture first. On a web page, right-click the "
                                                              "picture and choose “Copy image”.")
            return
        q = self._current()
        if page == "Options" or (page == "Questions" and not q):
            QMessageBox.information(self, "Choose where it goes", "Open a question, or one of the pages with "
                                                                  "pictures, and paste again.")
            return
        ask = {"Questions": "Answer for this picture:",
               "Question Icons": "Name (default, or a letter or number such as A, ㄱ or 7):",
               "Mystery Boxes": "Name (default, 1, 2 or 3):"}.get(page, "Name, with points if you like (Star 3):")
        name, ok = QInputDialog.getText(self, "Paste picture", ask, text="default" if icons else "")
        if not ok:
            return
        try:
            folder = self._question_folder(q) if page == "Questions" else \
                self.game.ensure_folder(icons or KIND_FOLDER[kind])
            target = self.game.new_picture_path(folder, name, page == "Questions")
            if not image.save(str(target), "PNG"):
                raise OSError(f"The picture could not be saved:\n{target}")
            self.game.save()
        except OSError as err:
            show_error(self, err)
        self.refresh()

    # -- common
    def save(self) -> None:
        try:
            self.game.save()
        except OSError as err:
            show_error(self, err)

    def refresh(self) -> None:
        keep = self.list.currentRow()
        self.list.blockSignals(True)
        self.list.clear()
        self.questions = self.game.questions()
        for q in self.questions:
            item = QListWidgetItem(f"{q.text}  ({len(q.pictures)})")
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if q.use else Qt.Unchecked)
            item.setData(Qt.UserRole, str(q.path))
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
        self._check()

    def _check(self):
        problems = self.game.problems()
        self.notice.setText("\n".join(problems))
        self.notice.setVisible(bool(problems))
        self.play_button.setEnabled(self.game.picture_count() > 0)

    def _remove_picture(self, path: Path):
        self.recording.stop()
        recording = sound_for(path)
        if to_trash(self, path, f"“{path.name}”" + (" and its recording" if recording else "")):
            if recording and not any(is_media(p) and fold(p.stem) == fold(path.stem)
                                     for p in path.parent.iterdir()):
                QFile.moveToTrash(str(recording))
            self.refresh()

    def _sound_button(self, folder: Path, stem: str, empty: str) -> QPushButton:
        """Adds a recording, or shows a menu for the one that is there."""
        sound = sound_for(folder, stem)
        b = QPushButton("♪ Recording" if sound else empty)
        b.setProperty("kind", "" if sound else "link")
        b.setToolTip(sound.name if sound else "Your voice, or a sound file such as MP3")
        menu = QMenu(b)
        if sound:
            menu.addAction("Listen", lambda: self.recording.play(sound))
        menu.addAction("Record again…" if sound else "Record now…", lambda: self._record_sound(folder, stem))
        menu.addAction("Choose a sound file…", lambda: self._choose_sound(folder, stem))
        if sound:
            menu.addAction("Remove…", lambda: self._remove_sound(sound))
        b.setMenu(menu)
        return b

    def _record_sound(self, folder: Path, stem: str):
        self.recording.stop()
        dialog = RecordDialog("The question" if stem == "question" else stem, self)
        try:
            if dialog.exec() and dialog.file:
                self.game.set_sound(folder, stem, dialog.file)
        except OSError as err:
            show_error(self, err)
        finally:
            dialog.clean_up()
            dialog.deleteLater()
        self.refresh()

    def _choose_sound(self, folder: Path, stem: str):
        file, _ = QFileDialog.getOpenFileName(self, "Choose a recording", "", SOUND_FILTER)
        if file and is_sound(Path(file)):
            self.recording.stop()
            try:
                self.game.set_sound(folder, stem, Path(file))
            except OSError as err:
                show_error(self, err)
            self.refresh()

    def _remove_sound(self, sound: Path):
        self.recording.stop()
        if to_trash(self, sound, f"the recording “{sound.name}”"):
            self.refresh()

    def _pick_files(self) -> list[str]:
        return QFileDialog.getOpenFileNames(self, "Choose pictures or videos", "", MEDIA_FILTER)[0]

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
        self.new_button = button("+ New question", self.new_question, "primary")
        left.addWidget(self.new_button)
        left.addWidget(button("Add folders of pictures…", self.import_folder,
                              tip="The folder name becomes the question. The pictures are copied."))
        row.addLayout(left)
        self.right = QWidget()
        right = QVBoxLayout(self.right)
        right.setContentsMargins(8, 0, 0, 0)
        form = QHBoxLayout()
        self.question_label = QLabel("Question")
        form.addWidget(self.question_label)
        self.question_edit = PasteEdit()
        self.question_edit.editingFinished.connect(self._question_changed)
        form.addWidget(self.question_edit, 1)
        form.addWidget(button("Add pictures…", self.add_pictures, "primary"))
        form.addWidget(button("Remove", self.remove_question, tip="Move this question to the recycle bin"))
        right.addLayout(form)
        practice = QHBoxLayout()
        practice.addWidget(QLabel("Practice sentence"))
        self.sentence_edit = PasteEdit()
        self.sentence_edit.setPlaceholderText("Optional, for example: It is ___.   The answer goes into the gap.")
        self.sentence_edit.editingFinished.connect(self._sentence_changed)
        practice.addWidget(self.sentence_edit, 1)
        self.question_sound_row = QHBoxLayout()
        practice.addLayout(self.question_sound_row)
        right.addLayout(practice)
        self.points_row = QWidget()
        points = QHBoxLayout(self.points_row)
        points.setContentsMargins(0, 0, 0, 0)
        points.addWidget(QLabel("New pictures are worth"))
        self.new_points = QSpinBox(minimum=0, maximum=99999, singleStep=100, value=JEOPARDY_POINTS[0])
        self.new_points.setSpecialValueText("No points yet")
        self.new_points.setSuffix(" points")
        points.addWidget(self.new_points)
        points.addWidget(QLabel("They go into a folder with that name."))
        points.addStretch()
        right.addWidget(self.points_row)
        hint = QLabel("The text under a picture is the possible answer, taken from the file name. "
                      "Leave it empty to show no answer.")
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
        self.question_edit.setText(q.text if q else "")
        self.question_edit.setEnabled(q is not None)
        self.sentence_edit.setText(q.sentence if q else "")
        self.sentence_edit.setEnabled(q is not None)
        clear(self.question_sound_row)
        if q:
            self.question_sound_row.addWidget(self._sound_button(q.path, "question", "+ Recording of the question"))
        jeopardy = self.game.settings.board == "jeopardy"
        self.question_label.setText("Category" if jeopardy else "Question")
        self.new_button.setText("+ New category" if jeopardy else "+ New question")
        self.points_row.setVisible(jeopardy)
        cards = []
        for pic in q.pictures if q else []:
            card, layout = picture_card(pic.path, self._remove_picture)
            edit = PasteEdit(pic.answer)
            edit.setPlaceholderText("No answer")
            edit.setAccessibleName(f"Answer for {pic.path.name}")
            edit.editingFinished.connect(lambda e=edit, p=pic: self._answer_changed(p, e.text().strip()))
            layout.addWidget(edit)
            layout.addWidget(self._sound_button(pic.path.parent, pic.path.stem, "+ Recording"))
            if jeopardy:
                value = self._points_box(q, pic.points)
                value.setAccessibleName(f"Points for {pic.path.name}")
                value.currentIndexChanged.connect(
                    lambda _, c=value, p=pic: self._points_changed(q, p, c.currentData()))
                layout.addWidget(value)
            cards.append(card)
        self.picture_grid.set_cards(cards, "Drag pictures or short videos here, or click “Add pictures”." if q else
                                    "Click “New question” to begin, or drag folders of pictures here.")

    @staticmethod
    def _points_box(q, selected: int) -> QComboBox:
        box = QComboBox()
        box.addItem("No points yet", 0)
        for v in sorted({*JEOPARDY_POINTS, *(p.points for p in q.pictures if p.points)}):
            box.addItem(f"{v} points", v)
        box.setCurrentIndex(box.findData(selected))
        return box

    def _answer_changed(self, picture, text):
        if text != picture.answer:
            picture.answer = text
            self.game.settings.answers[self.game.key(picture.path)] = text
            self.save()

    def _points_changed(self, q, picture, points):
        self.recording.stop()
        try:
            self.game.set_points(q, picture, points)
        except OSError as err:
            show_error(self, err)
        QTimer.singleShot(0, self.refresh)   # after the box that was clicked is finished

    def _question_changed(self):
        q, text = self._current(), self.question_edit.text().strip()
        if q and text and text != q.text:
            q.text = text
            self.game.settings.questions.setdefault(q.path.name, {})["text"] = text
            self.save()
            self.list.blockSignals(True)
            self.list.currentItem().setText(f"{text}  ({len(q.pictures)})")
            self.list.blockSignals(False)

    def _sentence_changed(self):
        q, text = self._current(), self.sentence_edit.text().strip()
        if q and text != q.sentence:
            q.sentence = text
            self.game.settings.questions.setdefault(q.path.name, {})["sentence"] = text
            self.save()

    def _ticked(self, item):
        q = self.questions[self.list.row(item)]
        use = item.checkState() == Qt.Checked
        if use != q.use:
            q.use = use
            self.game.settings.questions.setdefault(q.path.name, {})["use"] = use
            self.save()
            self._check()

    def new_question(self):
        text, ok = QInputDialog.getText(self, "New question", "Category:" if self.game.settings.board == "jeopardy" else "Question:")
        if ok and text.strip():
            try:
                folder = self.game.add_question(text)
            except OSError as err:
                return show_error(self, err)
            self.refresh()
            self._select(folder)

    def _select(self, folder: Path):
        for i, q in enumerate(self.questions):
            if q.path == folder:
                self.list.setCurrentRow(i)

    def import_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Choose a folder of pictures, or a folder that holds several")
        if path:
            self.add_folders([Path(path)])

    def add_folders(self, folders: list[Path]):
        added, last = 0, None
        try:
            for folder in folders:
                subs = [folder] if any(is_media(p) or points_of(p.name) for p in folder.iterdir()) else \
                    sorted(p for p in folder.iterdir() if p.is_dir()
                           and any(is_media(x) or points_of(x.name) for x in p.iterdir()))
                for sub in subs:
                    last = self.game.import_question_folder(sub)
                    added += 1
        except OSError as err:
            show_error(self, err)
        self.refresh()
        if last:
            self._select(last)
        elif not added:
            QMessageBox.information(self, "No pictures found", "There are no pictures in that folder.")

    def add_pictures(self):
        q = self._current()
        if not q:
            return self.new_question()
        self._copy_question(q, self._pick_files())

    def _copy_question(self, q, files):
        files = [Path(f) for f in files]
        self.recording.stop()
        rest = []
        for f in files:       # recordings go to the picture with the same name
            owner = next((p.path for p in q.pictures if fold(p.path.stem) == fold(f.stem)), None)
            if is_sound(f) and (owner or f.stem.casefold() == "question"):
                try:
                    self.game.set_sound(owner.parent if owner else q.path, owner.stem if owner else "question", f)
                except OSError as err:
                    return show_error(self, err)
            else:
                rest.append(f)
        if files and not rest:
            return self.refresh()
        files = rest
        if files:
            try:
                folder = self._question_folder(q)
            except OSError as err:
                return show_error(self, err)
            self._copy_into(folder, files)

    def _question_folder(self, q) -> Path:
        """Where new pictures of a question go: in Jeopardy, the folder with the chosen points."""
        points = self.new_points.value()
        if self.game.settings.board != "jeopardy" or not points:
            return q.path
        folder = next((p.path.parent for p in q.pictures if p.points == points), q.path / str(points))
        folder.mkdir(exist_ok=True)
        return folder

    def _copy_into(self, folder: Path, files):
        if not files:
            return
        try:
            count = self.game.add_media(folder, files)
        except OSError as err:
            count = 1
            show_error(self, err)
        self.refresh()
        if not count:
            QMessageBox.information(self, "No pictures added", "Those files are not pictures this app can show. "
                                                               "Use JPG, PNG, GIF, WEBP or MP4.")

    def drop_on_questions(self, paths: list[Path]):
        folders = [p for p in paths if p.is_dir()]
        files = [p for p in paths if p.is_file()]
        if folders:
            self.add_folders(folders)
        q = self._current()
        if files and q:
            self._copy_question(q, files)
        elif files:
            QMessageBox.information(self, "Make a question first", "Click “New question”, then drop the pictures.")

    def remove_question(self):
        q = self._current()
        if q and to_trash(self, q.path, f"“{q.text}” and its {len(q.pictures)} pictures"):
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
        row.addWidget(button("Add pictures…", lambda: self._add_effects(kind, self._pick_files()), "primary"))
        layout.addLayout(row)
        grid = PictureGrid()
        grid.dropped.connect(lambda paths: self._add_effects(
            kind, [f for p in paths for f in (sorted(p.iterdir()) if p.is_dir() else [p])]))
        layout.addWidget(grid, 1)
        self.effect_grids[kind] = grid
        return page

    def _add_effects(self, kind, files):
        if files:
            try:
                folder = self.game.ensure_folder(KIND_FOLDER[kind])
            except OSError as err:
                return show_error(self, err)
            self._copy_into(folder, files)

    def _show_effects(self, kind: str):
        cards = []
        for effect in self.game.effects(kind):
            card, layout = picture_card(effect.path, self._remove_picture)
            name = QLabel(effect.title or "(no title)")
            name.setTextFormat(Qt.PlainText)
            name.setWordWrap(True)
            layout.addWidget(name)
            choice = None
            if kind != "reward":
                choice = QComboBox()
                for key, label in (SPECIAL_ACTIONS if kind == "special" else BAD_ACTIONS).items():
                    choice.addItem(label, key)
                choice.setCurrentIndex(choice.findData(effect.action))
                choice.setMinimumContentsLength(8)
                choice.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
                choice.setToolTip(choice.currentText())
                layout.addWidget(choice)
            amount = QSpinBox(minimum=0, maximum=9999, value=effect.amount or 0)
            amount.setSpecialValueText("Random points")
            amount.setSuffix(" points")
            amount.setEnabled(effect.action not in NO_AMOUNT)
            layout.addWidget(amount)
            layout.addWidget(self._sound_button(effect.path.parent, effect.path.stem, "+ Recording"))

            def changed(_=None, p=effect.path, c=choice, a=amount):
                entry = {"amount": a.value()}
                if c is not None:
                    entry["action"] = c.currentData()
                    c.setToolTip(c.currentText())
                    a.setEnabled(c.currentData() not in NO_AMOUNT)
                self.game.settings.effects[f"{kind}/{p.name}"] = entry
                self.save()
            amount.valueChanged.connect(changed)
            if choice is not None:
                choice.currentIndexChanged.connect(changed)
            cards.append(card)
        self.effect_grids[kind].set_cards(
            cards, "Drag pictures here, or click “Add pictures”. " +
            ("Without reward pictures, the game shows a star." if kind == "reward" else
             "Without pictures here, the game leaves these out."))

    # -- pictures for the tiles and the mystery boxes
    def _icons_tab(self, which: str, text: str, setting: str, option: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        row = QHBoxLayout()
        hint = QLabel(text)
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        row.addWidget(hint, 1)
        row.addWidget(button("Add pictures…", lambda: self._add_icons(
            which, QFileDialog.getOpenFileNames(self, "Choose pictures", "", PICTURE_FILTER)[0]), "primary"))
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

    def _make_default(self, path: Path):
        try:
            self.game.make_default_icon(path)
        except OSError as err:
            show_error(self, err)
        QTimer.singleShot(0, self.refresh)

    def _show_icons(self, which: str):
        named, unused = self.game.icons(which)
        cards = []
        order = sorted(named, key=lambda n: (n != DEFAULT_ICON, n.isdigit(), n.zfill(2)))
        for path in [named[n] for n in order] + unused:
            card, layout = picture_card(path, self._remove_picture)
            if path in unused:
                note = QLabel(f"“{path.name}” is not used")
                note.setTextFormat(Qt.PlainText)
                note.setWordWrap(True)
                layout.addWidget(note)
                layout.addWidget(button("Use as default", lambda p=path: self._make_default(p)))
            elif icon_label(path) == DEFAULT_ICON:
                layout.addWidget(QLabel("Normal look of the " + ("tiles" if which == ICONS else "boxes")))
            else:
                layout.addWidget(QLabel(("Replaces " if which == ICONS else "Box ") + icon_label(path)))
            cards.append(card)
        self.icon_grids[which].set_cards(
            cards, "Drag pictures here, or click “Add pictures”. Without pictures, " +
            ("the board shows normal letters and numbers." if which == ICONS else "the boxes show a question mark."))

    # -- options
    def _options_tab(self) -> QWidget:
        s = self.game.settings
        page = QWidget()
        outer = QHBoxLayout(page)
        outer.setAlignment(Qt.AlignTop)

        def spin(name, low, high, suffix="", zero=""):
            w = QSpinBox(minimum=low, maximum=high, value=getattr(s, name), suffix=suffix)
            if zero:
                w.setSpecialValueText(zero)
            w.valueChanged.connect(lambda v: self._set(name, v))
            return w

        def check(name, text):
            w = QCheckBox(text, checked=getattr(s, name))
            w.toggled.connect(lambda v: self._set(name, v))
            return w

        def combo(name, items):
            w = QComboBox()
            for key, label in items:
                w.addItem(label, key)
            w.setCurrentIndex(max(0, w.findData(getattr(s, name))))
            w.currentIndexChanged.connect(lambda _: self._set(name, w.currentData()))
            return w

        board = QGroupBox("Board")
        form = QFormLayout(board)
        form.addRow("Type", combo("board", BOARDS.items()))
        form.addRow("Colours", combo("theme", [(t, t) for t in THEMES]))
        form.addRow("Number of tiles", spin("tiles", 0, 60, zero="One for each picture"))
        form.addRow(check("scramble", "Mix the letters or numbers on the board"))
        for stem, text in (("background", "Background picture"),):
            row = QHBoxLayout()
            row.addWidget(button("Choose…", lambda st=stem: self._choose_extra(st)))
            row.addWidget(button("Remove", lambda st=stem: self._remove_extra(st)))
            form.addRow(text, row)
        hint = QLabel("A letter board has up to 26 tiles, 24 with Korean letters, or 14 with Korean "
                      "syllables. A Jeopardy board has up to 6 categories. "
                      "Only Jeopardy keeps the score. When there are more folders or pictures than the board "
                      "needs, every new game picks some at random.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        form.addRow(hint)

        play = QGroupBox("Points and effects")
        form2 = QFormLayout(play)
        form2.addRow("Chance of a reward", spin("chance_reward", 0, 100))
        form2.addRow("Chance of a special effect", spin("chance_special", 0, 100))
        form2.addRow("Chance of a bad effect", spin("chance_bad", 0, 100))
        form2.addRow("Most points when a picture has no number", spin("max_points", 0, 100, zero="No points"))
        form2.addRow("Timer", spin("timer", 3, 300, " seconds"))
        form2.addRow(check("wrong_loses", "Jeopardy: a wrong answer loses points"))
        form2.addRow(check("sound", "Sound effects"))
        hint2 = QLabel("The three chances are compared with each other: 60, 25 and 15 means a reward "
                       "about 60 times out of 100. Set one to 0 to switch it off.")
        hint2.setObjectName("hint")
        hint2.setWordWrap(True)
        form2.addRow(hint2)
        extras = QGroupBox("Extras")
        form3 = QVBoxLayout(extras)
        for name, text in (("hints", "Hint button"), ("sentences", "Practice sentences"),
                           ("recordings", "Play recordings by themselves"),
                           ("mystery", "Three mystery boxes after\nevery correct answer"),
                           ("final_round", "Jeopardy: final round with bets"),
                           ("winner_screen", "Jeopardy: winner screen with\npodium and confetti")):
            form3.addWidget(check(name, text))
        hint3 = QLabel("Hints show the answer letter by letter. The mystery boxes hide a reward, a special effect "
                       "and a bad effect. When they are off, the chances on the left are used.")
        hint3.setObjectName("hint")
        hint3.setWordWrap(True)
        form3.addWidget(hint3)
        outer.addWidget(board, 1, Qt.AlignTop)
        outer.addWidget(play, 1, Qt.AlignTop)
        outer.addWidget(extras, 1, Qt.AlignTop)
        return page

    def _set(self, name, value):
        setattr(self.game.settings, name, value)
        self.save()
        if name == "board":
            self.refresh()            # Jeopardy shows points under each picture

    def _choose_extra(self, stem: str):
        file, _ = QFileDialog.getOpenFileName(self, "Choose a picture", "", PICTURE_FILTER)
        if file and is_image(Path(file)):
            source = Path(file)
            try:
                data = source.read_bytes()
                old = self.game.extra_image(stem)
                target = self.game.path / (stem + source.suffix.lower())
                if old and old != target:
                    old.unlink()
                target.write_bytes(data)
            except OSError as err:
                return show_error(self, err)
            QMessageBox.information(self, "Saved", f"The {stem} picture is set.")

    def _remove_extra(self, stem: str):
        old = self.game.extra_image(stem)
        if old:
            to_trash(self, old, f"the {stem} picture")
