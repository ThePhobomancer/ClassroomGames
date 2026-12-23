"""The window in which the teacher types the choices of a multiple choice question."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QScrollArea, QVBoxLayout, QWidget)

from .choices import Choice
from .i18n import tr
from .library import Picture
from .widgets import button, thumbnail


class ChoiceDialog(QDialog):
    """After accept(), 'choices' has the new choices.  An empty list means no multiple choice."""

    def __init__(self, picture: Picture, parent=None):
        super().__init__(parent)
        self.choices = [] if picture.from_others else list(picture.choices)
        self.setWindowTitle(tr("Multiple choice"))
        self.resize(560, 480)
        layout = QVBoxLayout(self)
        head = QHBoxLayout()
        if picture.path:
            image = QLabel()
            image.setPixmap(thumbnail(picture.path, 110, 90))
            head.addWidget(image)
        hint = QLabel(tr("Write one choice in each box, and tick the right one. The game mixes them. "
                      "Leave all boxes empty for a question without choices."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        head.addWidget(hint, 1)
        layout.addLayout(head)
        host = QWidget()
        outer = QVBoxLayout(host)
        self.grid = QGridLayout()
        self.grid.setColumnStretch(1, 1)
        outer.addLayout(self.grid)
        outer.addStretch()
        area = QScrollArea(widgetResizable=True)
        area.setWidget(host)
        layout.addWidget(area, 1)
        layout.addWidget(button(tr("+ Another choice"), self.add_row, "link"), 0, Qt.AlignLeft)
        self.problem = QLabel()
        self.problem.setObjectName("notice")
        self.problem.setWordWrap(True)
        self.problem.hide()
        layout.addWidget(self.problem)
        box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        box.accepted.connect(self._save)
        box.rejected.connect(self.reject)
        layout.addWidget(box)
        self.rows: list[tuple[QCheckBox, QLineEdit]] = []
        for choice in self.choices or [Choice(picture.answer, True)]:
            self.add_row(choice)
        while len(self.rows) < 4:
            self.add_row()
        self.rows[0][1].setFocus()

    def add_row(self, choice: Choice | None = None) -> None:
        n = len(self.rows)
        tick, edit = QCheckBox(tr("Right")), QLineEdit(choice.text if choice else "")
        tick.setChecked(bool(choice and choice.right))
        tick.setAccessibleName(tr("Choice {n} is right", n=n + 1))
        edit.setAccessibleName(tr("Choice {n}", n=n + 1))
        self.grid.addWidget(tick, n, 0)
        self.grid.addWidget(edit, n, 1)
        self.rows.append((tick, edit))

    def _save(self):
        choices = [Choice(" ".join(edit.text().split()).lstrip("* "), tick.isChecked()) for tick, edit in self.rows]
        choices = [c for c in choices if c.text]
        # the first box starts with the answer, so alone it means that nothing was typed
        if len(choices) == 1 and not self.choices:
            choices = []
        problem = ""
        if len(choices) == 1:
            problem = tr("Write at least two choices.")
        elif choices and not any(c.right for c in choices):
            problem = tr("Tick the right choice.")
        self.problem.setText(problem)
        self.problem.setVisible(bool(problem))
        if not problem:
            self.choices = choices
            self.accept()
