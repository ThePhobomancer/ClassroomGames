"""The guide for a new game: pick a board, drop in pictures, play."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QStackedWidget, QVBoxLayout,
                               QWidget)

from .i18n import tr
from .library import (BOARDS, IMAGE_EXTS, STYLES, VIDEO_EXTS, GameFolder, Library, is_media, list_media, points_of,
                      question_folders_in, use_style)
from .library_dialog import RowsDialog, ask_sheet, ask_words, entry_pixmap
from .widgets import button, file_filter, thumbnail

STYLE_NAMES = {"quick": "Quick", "normal": "Normal", "party": "Party"}
STYLE_TEXTS = {
    "quick": "A short game: only rewards, without mystery boxes or a final round.",
    "normal": "Mystery boxes with rewards, special effects and bad effects. Jeopardy ends with a final round.",
    "party": "Everything on: mystery boxes, bigger points, and the letters or numbers are mixed.",
    "": "The options below are your own choice. Click a style to go back to ready-made options.",
}


def hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("hint")
    label.setWordWrap(True)
    return label


class StyleChoice(QWidget):
    """Quick, Normal or Party, with a line that says what it means."""
    chosen = Signal(str)

    def __init__(self, style: str):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        title = QLabel(tr("Style"))
        title.setObjectName("h2")
        row.addWidget(title)
        self.group = QButtonGroup(self)
        self.buttons = {}
        for key in STYLES:
            b = button(tr(STYLE_NAMES[key]), lambda k=key: self._clicked(k), "choice")
            b.setCheckable(True)
            self.group.addButton(b)
            self.buttons[key] = b
            row.addWidget(b)
        self.own = QLabel(tr("Your own mix"))
        row.addWidget(self.own)
        row.addStretch()
        layout.addLayout(row)
        self.text = hint("")
        layout.addWidget(self.text)
        self.show_style(style)

    def _clicked(self, style: str) -> None:
        self.show_style(style)
        self.chosen.emit(style)

    def show_style(self, style: str) -> None:
        self.style_name = style
        self.group.setExclusive(False)          # otherwise the last one cannot be switched off
        for key, b in self.buttons.items():
            b.setChecked(key == style)
        self.group.setExclusive(bool(style))
        self.own.setVisible(not style)
        self.text.setText(tr(STYLE_TEXTS[style]))


class NewGameGuide(QDialog):
    """Nothing is written before the last step.  Then fill() puts everything into the new game."""

    def __init__(self, parent=None, library: Library | None = None):
        super().__init__(parent)
        self.library = library
        self.setWindowTitle(tr("New game"))
        self.resize(640, 520)
        self.setAcceptDrops(True)
        self.play_now = False
        # text, and a folder to copy, or pictures, or the window of a word list or spreadsheet
        self.questions: list[tuple[str, Path | None, list[Path] | RowsDialog]] = []

        layout = QVBoxLayout(self)
        self.step_label = hint("")
        self.title = QLabel()
        self.title.setObjectName("h1")
        layout.addWidget(self.step_label)
        layout.addWidget(self.title)
        self.steps = QStackedWidget()
        self.steps.addWidget(self._board_step())
        self.steps.addWidget(self._pictures_step())
        self.steps.addWidget(self._play_step())
        layout.addWidget(self.steps, 1)
        row = QHBoxLayout()
        self.back = button(tr("Back"), lambda: self.go(self.steps.currentIndex() - 1))
        self.next = button(tr("Next"), lambda: self.go(self.steps.currentIndex() + 1), "primary")
        self.edit_button = button(tr("Open the editor"), lambda: self._finish(False))
        self.play_button = button(tr("Play now"), lambda: self._finish(True), "primary")
        row.addWidget(self.back)
        row.addStretch()
        for b in (self.edit_button, self.play_button, self.next):
            row.addWidget(b)
        for b in (self.back, self.edit_button, self.play_button):
            b.setAutoDefault(False)
        layout.addLayout(row)
        self.name.textChanged.connect(lambda _: self._refresh())
        self.go(0)
        self.name.setFocus()

    # -- the three steps
    def _board_step(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel(tr("Name of the game")))
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr("For example: Unit 4 Transport"))
        layout.addWidget(self.name)
        layout.addSpacing(10)
        layout.addWidget(QLabel(tr("Board")))
        grid = QGridLayout()
        self.boards = QButtonGroup(self)
        for i, (key, label) in enumerate(BOARDS.items()):
            b = button(tr(label).replace("  ", "\n", 1), lambda: None, "choice")
            b.setCheckable(True)
            b.setAutoDefault(False)
            b.setMinimumHeight(76)
            b.setProperty("board", key)
            b.setChecked(i == 0)
            self.boards.addButton(b)
            grid.addWidget(b, i // 3, i % 3)
        layout.addLayout(grid)
        layout.addStretch()
        return page

    def _pictures_step(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(hint(tr("One folder of pictures is one question, and the folder name is the question. "
                                 "Drag folders here, or add them with the buttons. A word list finds its pictures by itself. "
                                 "You can add more later.")))
        self.jeopardy_hint = hint(tr(
            "In Jeopardy a folder is a category, and its pictures get 200 to 1000 points at random. "
            "You can choose the points later in the editor."))
        layout.addWidget(self.jeopardy_hint)
        self.list = QListWidget()
        layout.addWidget(self.list, 1)
        row = QHBoxLayout()
        row.addWidget(button(tr("Add a folder…"), self._choose_folder))
        row.addWidget(button(tr("Type a question…"), self._type_question))
        if self.library:
            row.addWidget(button(tr("Paste a word list…"), lambda: self._add_rows(ask_words(self.library, self))))
            row.addWidget(button(tr("Import a spreadsheet…"), lambda: self._add_rows(ask_sheet(self.library, self))))
        row.addStretch()
        self.remove_button = button(tr("Remove"), self._remove)
        row.addWidget(self.remove_button)
        for i in range(row.count()):
            if row.itemAt(i).widget():
                row.itemAt(i).widget().setAutoDefault(False)
        layout.addLayout(row)
        return page

    def _play_step(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        self.styles = StyleChoice("normal")
        for b in self.styles.buttons.values():
            b.setAutoDefault(False)
        layout.addWidget(self.styles)
        layout.addSpacing(16)
        self.sample_effects = QCheckBox(tr("Add sample pictures for rewards, special effects and bad effects"))
        self.sample_effects.setChecked(True)
        layout.addWidget(self.sample_effects)
        layout.addWidget(hint(tr("You can remove them or add your own in the editor. "
                                 "Without any pictures, the game shows a star.")))
        layout.addSpacing(16)
        self.ready = QLabel()
        self.ready.setWordWrap(True)
        layout.addWidget(self.ready)
        layout.addStretch()
        return page

    def go(self, step: int) -> None:
        self.steps.setCurrentIndex(step)
        self.step_label.setText(tr("Step {n} of 3", n=step + 1))
        self.title.setText([tr("Pick a board"), tr("Add your pictures"), tr("Ready to play")][step])
        self._refresh()

    def _refresh(self) -> None:
        step, pictures = self.steps.currentIndex(), bool(self.questions)
        self.back.setVisible(step > 0)
        self.next.setVisible(step < 2)
        self.next.setDefault(step < 2)
        self.next.setEnabled(bool(self.name.text().strip()))
        self.edit_button.setVisible(step == 2)
        self.play_button.setVisible(step == 2)
        self.play_button.setEnabled(pictures)
        self.play_button.setDefault(step == 2 and pictures)
        self.remove_button.setEnabled(pictures)
        self.jeopardy_hint.setVisible(self.board() == "jeopardy")
        self.ready.setText(tr("Your game is ready. You can change everything later with “Edit”.") if pictures else
                           tr("There are no pictures yet. Add some in the editor, and then play."))

    def board(self) -> str:
        return self.boards.checkedButton().property("board")

    # -- pictures
    def add(self, paths: list[Path]) -> None:
        """Folders become questions.  For loose pictures, ask which question they belong to."""
        added = 0
        try:
            for folder in (p for p in paths if p.is_dir()):
                for d in question_folders_in(folder):
                    points = [p for p in d.iterdir() if p.is_dir() and points_of(p.name)]
                    pictures = list_media(d) + [m for p in points for m in list_media(p)]
                    if pictures and all(d != known for _, known, _ in self.questions):
                        self._add_question(d.name, d, pictures)
                    added += bool(pictures)
        except OSError as err:
            QMessageBox.warning(self, tr("That did not work"), str(err))
        files = [p for p in paths if p.is_file() and is_media(p)]
        if files:
            text, ok = QInputDialog.getText(self, tr("New question"),
                                            tr("Which question do these pictures belong to?"))
            if ok and text.strip():
                self._add_question(text.strip(), None, files)
        elif not added:
            QMessageBox.information(self, tr("No pictures found"), tr("There are no pictures in that folder."))

    def _add_question(self, text: str, folder: Path | None, pictures: list[Path]) -> None:
        self.questions.append((text, folder, pictures))
        self.list.addItem(QListWidgetItem(QIcon(thumbnail(pictures[0], 40, 40)), f"{text}  ({len(pictures)})"))
        self.list.setCurrentRow(self.list.count() - 1)
        self._refresh()

    def _add_rows(self, dialog: RowsDialog | None) -> None:
        if not dialog:
            return
        rows = [r for r in dialog.result_rows if r.entry or dialog.text_questions]
        names = list(dict.fromkeys(r.question for r in rows))
        text = names[0] if len(names) == 1 else tr("Spreadsheet with {n} questions", n=len(names))
        self.questions.append((text, None, dialog))
        icon = QIcon(entry_pixmap(next((r.entry for r in rows if r.entry), None), 40))
        self.list.addItem(QListWidgetItem(icon, f"{text}  ({len(rows)})"))
        self.list.setCurrentRow(self.list.count() - 1)
        self._refresh()

    def _choose_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, tr("Choose a folder of pictures, or a folder that holds several"))
        if path:
            self.add([Path(path)])

    def _type_question(self) -> None:
        text, ok = QInputDialog.getText(self, tr("New question"),
                                        tr("Category:") if self.board() == "jeopardy" else tr("Question:"))
        if ok and text.strip():
            files = QFileDialog.getOpenFileNames(self, tr("Choose pictures or videos"), "",
                                                 file_filter("Pictures and videos", IMAGE_EXTS | VIDEO_EXTS))[0]
            files = [Path(f) for f in files if is_media(Path(f))]
            if files:
                self._add_question(text.strip(), None, files)

    def _remove(self) -> None:
        """Takes it off the list.  The pictures of the teacher stay where they are."""
        row = self.list.currentRow()
        if row >= 0:
            self.list.takeItem(row)
            del self.questions[row]
            self._refresh()

    def dragEnterEvent(self, event):
        if self.steps.currentIndex() == 1 and event.mimeData().hasUrls():
            event.acceptProposedAction()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, event):
        event.acceptProposedAction()
        self.add([Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()])

    # -- the end
    def _finish(self, play: bool) -> None:
        self.play_now = play
        self.accept()

    def fill(self, game: GameFolder) -> None:
        use_style(game.settings, self.styles.style_name)
        game.save()
        if self.sample_effects.isChecked():
            game.add_sample_effects()
        for text, folder, pictures in self.questions:
            if folder:
                game.import_question(folder)
            elif isinstance(pictures, RowsDialog):
                game.add_rows(pictures.result_rows, pictures.text_questions)
            else:
                position = game.new_question(text)
                game.add_pictures(game.questions()[position], pictures)
