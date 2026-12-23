"""The picture library, and the windows that make many questions at once."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QAbstractListModel, QFile, QModelIndex, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QListView, QMessageBox, QPlainTextEdit, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from .i18n import tr
from .library import IMAGE_EXTS, VIDEO_EXTS, Library
from .picture_library import EMOJIS, GAMES, GROUPS, MINE, Entry, PictureLibrary, emoji_image
from .widgets import button, file_filter, thumbnail
from .word_rows import (SHEET_EXTS, Row, SheetError, find_pictures, read_sheet, rows_from_sheet, rows_from_words,
                        write_example)

WHERE = {MINE: "Your own picture", GAMES: "From one of your games", EMOJIS: "Emoji"}
_emoji_pixmaps: dict[tuple[str, int], QPixmap] = {}


def entry_pixmap(entry: Entry | None, size: int) -> QPixmap:
    if entry is None:
        return QPixmap()
    if entry.path:
        return thumbnail(entry.path, size, size)
    key = (entry.emoji, size)
    if key not in _emoji_pixmaps:
        _emoji_pixmaps[key] = QPixmap.fromImage(emoji_image(entry, size))
    return _emoji_pixmaps[key]


class EntryModel(QAbstractListModel):
    """Draws a picture only when it comes into view."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.entries: list[Entry] = []

    def show(self, entries: list[Entry]) -> None:
        self.beginResetModel()
        self.entries = entries
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.entries)

    def data(self, index, role=Qt.DisplayRole):
        e = self.entries[index.row()]
        if role == Qt.DisplayRole:
            return e.name + (" ♪" if e.sound else "")
        if role == Qt.DecorationRole:
            return QIcon(entry_pixmap(e, 72))
        if role == Qt.ToolTipRole:
            return f"{e.name}\n{tr(WHERE[e.where])}"
        return None


class LibraryDialog(QDialog):
    """To look after the pictures, or with choose="one" or "many" to pick some.  After accept(), 'chosen' has them."""

    def __init__(self, pictures: PictureLibrary, parent=None, choose: str = "", search: str = ""):
        super().__init__(parent)
        self.pictures, self.chosen = pictures, []
        self.setWindowTitle(tr("Picture library"))
        self.resize(860, 600)
        layout = QVBoxLayout(self)
        hint = QLabel(tr("Pictures for all your games. A game gets its own copy, so it also works on another computer, and "
                         "after you remove the picture here."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        top = QHBoxLayout()
        self.search = QLineEdit(search)
        self.search.setPlaceholderText(tr("Search, for example: tiger, happy"))
        self.search.setClearButtonEnabled(True)
        top.addWidget(self.search, 1)
        self.group = QComboBox()
        self.group.setAccessibleName(tr("Kind of picture"))
        self.group.addItem(tr("All kinds"), "")
        for group, name in GROUPS.items():
            self.group.addItem(tr(name), group)
        self.group.currentIndexChanged.connect(lambda _: self.refresh())
        top.addWidget(self.group)
        self.emojis = QCheckBox(tr("Emojis"), checked=pictures.library.use_emojis)
        self.games = QCheckBox(tr("Pictures in my games"), checked=pictures.library.use_games)
        for box in (self.emojis, self.games):
            box.toggled.connect(self._show_kinds)
            top.addWidget(box)
        layout.addLayout(top)
        self.model = EntryModel(self)
        self.view = QListView()
        self.view.setModel(self.model)
        self.view.setViewMode(QListView.IconMode)
        self.view.setResizeMode(QListView.Adjust)
        self.view.setMovement(QListView.Static)
        self.view.setUniformItemSizes(True)
        self.view.setIconSize(QSize(72, 72))
        self.view.setGridSize(QSize(124, 116))
        self.view.setWordWrap(True)
        self.view.setTextElideMode(Qt.ElideNone)
        self.view.setSelectionMode(QAbstractItemView.SingleSelection if choose == "one"
                                   else QAbstractItemView.ExtendedSelection)
        self.view.setAccessibleName(tr("Pictures"))
        layout.addWidget(self.view, 1)
        row = QHBoxLayout()
        row.addWidget(button(tr("Add pictures…"), self._pick))
        row.addWidget(button(tr("Open the folder"), self._open_folder,
                             tip=tr("Pictures in this folder, and recordings with the same names, are in the library")))
        self.remove_button = button(tr("Remove"), self.remove)
        row.addWidget(self.remove_button)
        self.restore_button = button("", self._restore, "link")
        row.addWidget(self.restore_button)
        self.count = QLabel()
        self.count.setObjectName("hint")
        row.addWidget(self.count, 1)
        box = QDialogButtonBox(QDialogButtonBox.Cancel if choose else QDialogButtonBox.Close)
        self.use_button = None
        if choose:
            self.use_button = box.addButton(tr("Use"), QDialogButtonBox.AcceptRole)
            self.view.doubleClicked.connect(lambda _: self._use())
        box.accepted.connect(self._use)
        box.rejected.connect(self.reject)
        row.addWidget(box)
        layout.addLayout(row)
        for i in range(row.count()):         # Enter in the search box must not press one of these
            if hasattr(row.itemAt(i).widget(), "setAutoDefault"):
                row.itemAt(i).widget().setAutoDefault(False)
        self.setAcceptDrops(True)
        self.search.textChanged.connect(self.refresh)
        self.view.selectionModel().selectionChanged.connect(self._selected)
        self.refresh()
        self.search.setFocus()

    def selection(self) -> list[Entry]:
        return [self.model.entries[i.row()] for i in sorted(self.view.selectedIndexes(), key=lambda i: i.row())]

    def refresh(self) -> None:
        self.model.show(self.pictures.search(self.search.text(), self.group.currentData()))
        n = self.pictures.removed()
        self.restore_button.setText(tr("Bring back {n} removed emojis", n=n))
        self.restore_button.setVisible(n > 0)
        if self.use_button and self.search.text() and self.model.entries:
            self.view.setCurrentIndex(self.model.index(0))
        self._selected()

    def _selected(self, *_) -> None:
        chosen = self.selection()
        self.remove_button.setEnabled(any(e.where != GAMES for e in chosen))
        self.count.setText(tr("{n} of {total}", n=len(chosen), total=len(self.model.entries)))
        if self.use_button:
            self.use_button.setEnabled(bool(chosen))

    def _show_kinds(self) -> None:
        self._try(lambda: self.pictures.show(self.emojis.isChecked(), self.games.isChecked()))

    def _try(self, change) -> None:
        try:
            change()
        except OSError as err:
            QMessageBox.warning(self, tr("That did not work"), str(err))
        self.refresh()

    def _use(self) -> None:
        self.chosen = self.selection()
        if self.chosen:
            self.accept()

    def _pick(self) -> None:
        files = QFileDialog.getOpenFileNames(self, tr("Choose pictures or videos"), "",
                                             file_filter(tr("Pictures and videos"), IMAGE_EXTS | VIDEO_EXTS))[0]
        if files:
            self.add(files)

    def add(self, files) -> None:
        self._try(lambda: self.pictures.add(files))

    def _open_folder(self) -> None:
        self._try(lambda: self.pictures.folder.mkdir(parents=True, exist_ok=True))
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.pictures.folder)))

    def _restore(self) -> None:
        self._try(self.pictures.restore_emojis)

    def remove(self) -> None:
        """Own pictures go to the recycle bin.  Emojis are only hidden, and can come back."""
        chosen = self.selection()
        emojis = [e for e in chosen if e.where == EMOJIS]
        own = [e for e in chosen if e.where == MINE]
        if own and QMessageBox.question(self, tr("Move to recycle bin"), tr(
                "Move this to the recycle bin?\n{what}", what=", ".join(e.path.name for e in own[:10])
                + (" ..." if len(own) > 10 else ""))) == QMessageBox.Yes:
            left = [e.path.name for e in own for f in filter(None, (e.path, e.sound)) if not QFile.moveToTrash(str(f))]
            if left:
                QMessageBox.warning(self, tr("Not removed"), tr(
                    "This folder has no recycle bin, so nothing was removed. You can delete it yourself:\n{file}",
                    file=self.pictures.folder))
            self.pictures.refresh()
        if emojis:
            self._try(lambda: self.pictures.remove_emojis(emojis))
        self.refresh()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, event):
        event.acceptProposedAction()
        self.add([Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()])


class RowsDialog(QDialog):
    """Shows the questions that a word list or a spreadsheet makes, with their pictures, before they go into the game.

    After accept(), 'result_rows' and 'text_questions' are for TextGame.add_rows().
    """

    def __init__(self, library: Library, parent=None, sheet_rows: list[Row] | None = None, sheet: Path | None = None,
                 question: str = "", sentence: str = ""):
        super().__init__(parent)
        self.pictures = PictureLibrary(library)
        self.rows: list[Row] = []
        self.picked: dict[tuple[str, str], Entry | None] = {}      # by question and word, chosen by hand
        self.from_sheet = sheet_rows is not None
        self.setWindowTitle(tr("Import a spreadsheet") if self.from_sheet else tr("Paste a word list"))
        self.resize(900, 620)
        layout = QVBoxLayout(self)
        body = QHBoxLayout()
        if not self.from_sheet:
            left = QVBoxLayout()
            left.addWidget(QLabel(tr("Question")))
            self.question = QLineEdit(question or "What is this?")
            left.addWidget(self.question)
            left.addWidget(QLabel(tr("Practice sentence")))
            self.sentence = QLineEdit(sentence)
            self.sentence.setPlaceholderText(tr("Optional, for example: It is ___."))
            left.addWidget(self.sentence)
            left.addWidget(QLabel(tr("Words, one on each line")))
            self.words = QPlainTextEdit()
            self.words.setPlaceholderText("a tiger\na lion\nbus = I go by bus")
            left.addWidget(self.words, 1)
            hint = QLabel(tr("With “bus = I go by bus”, the first part finds the picture and the second part is the answer."))
            hint.setObjectName("hint")
            hint.setWordWrap(True)
            left.addWidget(hint)
            body.addLayout(left, 2)
            self.timer = QTimer(self, singleShot=True, interval=250)
            self.timer.timeout.connect(self._read_words)
            for box in (self.question, self.sentence, self.words):
                box.textChanged.connect(lambda *_: self.timer.start())
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([tr("Picture"), tr("Question"), tr("Answer"), tr("Where it is from")])
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(58)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 70)
        self.table.setIconSize(QSize(50, 50))
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.cellDoubleClicked.connect(lambda *_: self.choose_picture())
        self.table.itemSelectionChanged.connect(self._selected)
        right = QVBoxLayout()
        right.addWidget(self.table, 1)
        row = QHBoxLayout()
        self.choose_button = button(tr("Choose another picture…"), self.choose_picture)
        self.none_button = button(tr("No picture"), self._no_picture)
        for b in (self.choose_button, self.none_button):
            b.setAutoDefault(False)
            row.addWidget(b)
        row.addStretch()
        right.addLayout(row)
        body.addLayout(right, 3)
        layout.addLayout(body, 1)
        self.text_box = QCheckBox(tr("Use the ones without a picture as text questions"))
        self.text_box.setChecked(self.from_sheet)
        self.text_box.toggled.connect(self._count)
        layout.addWidget(self.text_box)
        self.summary = QLabel()
        self.summary.setObjectName("hint")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        box = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.add_button = box.addButton(tr("Add to the game"), QDialogButtonBox.AcceptRole)
        box.accepted.connect(self._finish)
        box.rejected.connect(self.reject)
        layout.addWidget(box)
        if self.from_sheet:
            find_pictures(sheet_rows, self.pictures, sheet)
            self.rows = sheet_rows
            self._show_rows()
        else:
            self._read_words()
            self.words.setFocus()

    @property
    def result_rows(self) -> list[Row]:
        return self.rows

    @property
    def text_questions(self) -> bool:
        return self.text_box.isChecked()

    def _read_words(self) -> None:
        if not self.from_sheet:
            self.rows = rows_from_words(self.words.toPlainText(), self.question.text() or "?", self.sentence.text())
            find_pictures(self.rows, self.pictures)
            for r in self.rows:
                r.entry = self.picked.get(("", r.looks_for), r.entry)
        self._show_rows()

    def _show_rows(self) -> None:
        keep = self.table.currentRow()
        self.table.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            picture = QTableWidgetItem(QIcon(entry_pixmap(r.entry, 50)), "" if r.entry else "–")
            picture.setTextAlignment(Qt.AlignCenter)
            answer = r.answer + ("   " + tr("☰ {n} choices", n=len(r.choices)) if r.choices else "")
            where = f"{r.entry.name}  ({tr(WHERE[r.entry.where])})" if r.entry else tr("No picture found")
            for column, item in enumerate((picture, QTableWidgetItem(r.question), QTableWidgetItem(answer),
                                           QTableWidgetItem(where))):
                self.table.setItem(i, column, item)
        if 0 <= keep < len(self.rows):
            self.table.selectRow(keep)
        self._selected()
        self._count()

    def _selected(self) -> None:
        i = self.table.currentRow()
        self.choose_button.setEnabled(0 <= i < len(self.rows))
        self.none_button.setEnabled(0 <= i < len(self.rows) and self.rows[i].entry is not None)

    def _count(self) -> None:
        without = [r.looks_for for r in self.rows if not r.entry]
        text = tr("{n} found, {m} without a picture", n=len(self.rows) - len(without), m=len(without))
        if without:
            text += ": " + ", ".join(without[:8]) + (" ..." if len(without) > 8 else "") + ". "
            text += tr("They become text questions.") if self.text_questions else \
                tr("They are left out, unless you choose a picture for them.")
        self.summary.setText(text)
        self.add_button.setEnabled(len(without) < len(self.rows) or (self.text_questions and bool(self.rows)))

    def _set_picture(self, entry: Entry | None) -> None:
        r = self.rows[self.table.currentRow()]
        r.entry = entry
        self.picked[("", r.looks_for)] = entry
        self._show_rows()

    def _no_picture(self) -> None:
        self._set_picture(None)

    def choose_picture(self) -> None:
        r = self.rows[self.table.currentRow()]
        dialog = LibraryDialog(self.pictures, self, "one", r.looks_for if self.pictures.search(r.looks_for) else "")
        if dialog.exec():
            self._set_picture(dialog.chosen[0])
        dialog.deleteLater()

    def _finish(self) -> None:
        if not self.from_sheet and self.timer.isActive():
            self.timer.stop()
            self._read_words()
        self.accept()


def ask_words(library: Library, parent: QWidget, question: str = "", sentence: str = "") -> RowsDialog | None:
    dialog = RowsDialog(library, parent, question=question, sentence=sentence)
    return dialog if dialog.exec() else None


def ask_sheet(library: Library, parent: QWidget) -> RowsDialog | None:
    box = QMessageBox(QMessageBox.Information, tr("Import a spreadsheet"), tr(
        "The first line of the spreadsheet has the names of the columns: Question, Answer, Choices, Picture, Category, "
        "Points, Sentence. You only need the ones you use. Without a Picture column, the answers find the pictures. Save it as "
        ".xlsx or .csv."), QMessageBox.Cancel, parent)
    pick = box.addButton(tr("Choose a spreadsheet…"), QMessageBox.AcceptRole)
    example = box.addButton(tr("Save an example…"), QMessageBox.ActionRole)
    box.exec()
    if box.clickedButton() is example:
        file, _ = QFileDialog.getSaveFileName(parent, tr("Save an example…"), "questions.csv", "CSV (*.csv)")
        if file:
            try:
                write_example(Path(file))
            except OSError as err:
                QMessageBox.warning(parent, tr("That did not work"), str(err))
        return None
    if box.clickedButton() is not pick:
        return None
    file, _ = QFileDialog.getOpenFileName(parent, tr("Choose a spreadsheet…"), "",
                                          file_filter(tr("Spreadsheets"), SHEET_EXTS) + ";;" + tr("All files") + " (*)")
    return sheet_dialog(library, parent, Path(file)) if file else None


def sheet_dialog(library: Library, parent: QWidget, file: Path) -> RowsDialog | None:
    try:
        rows = rows_from_sheet(read_sheet(file))
    except (OSError, SheetError) as err:
        QMessageBox.warning(parent, tr("That did not work"), str(err))
        return None
    dialog = RowsDialog(library, parent, rows, file)
    return dialog if dialog.exec() else None
