"""The screens the class sees: start, board, question, effect, final scores."""

from __future__ import annotations

import math

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QLinearGradient, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QSizePolicy, QSpinBox, QStackedWidget, QVBoxLayout, QWidget)

from .engine import Game, Outcome, Tile
from .library import BOARDS, DEFAULT_ICON, GameFolder, is_video
from .sound import Sounds
from .widgets import FitLabel, PictureView, Theme, TileButton, load_image

TEAM_COLOURS = ["#e63946", "#1d6fd1", "#2a9d4a", "#e07b00", "#8338ec", "#0a9396"]


def big_button(text: str, colour: str, slot, size: int = 20) -> QPushButton:
    b = QPushButton(text)
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.NoFocus)
    b.setStyleSheet(
        f"QPushButton{{background:{colour};color:white;border:2px solid rgba(255,255,255,.75);"
        f"border-radius:12px;padding:10px 20px;font-size:{size}px;font-weight:bold}}"
        f"QPushButton:hover{{border:2px solid black}}QPushButton:disabled{{background:#999;color:#ddd}}")
    b.clicked.connect(slot)
    return b


class TeamCard(QFrame):
    """Name, score and the teacher's + and - buttons for one team."""
    picked = Signal(int)
    adjusted = Signal(int, int)

    def __init__(self, index: int):
        super().__init__()
        self.index, self.colour = index, TEAM_COLOURS[index]
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 4, 8, 4)
        self.minus, self.plus = QPushButton("−"), QPushButton("+")
        self.name, self.score = QPushButton(), QLabel()
        self.name.setCursor(Qt.PointingHandCursor)
        self.name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.name.clicked.connect(lambda: self.picked.emit(self.index))
        self.minus.clicked.connect(lambda: self.adjusted.emit(self.index, -1))
        self.plus.clicked.connect(lambda: self.adjusted.emit(self.index, 1))
        for b, tip in ((self.minus, "Take points away"), (self.plus, "Give points")):
            b.setFixedSize(30, 30)
            b.setToolTip(tip)
            b.setAccessibleName(tip)
        for b in (self.minus, self.plus, self.name):
            b.setFocusPolicy(Qt.NoFocus)
        self.score.setAlignment(Qt.AlignCenter)
        row.addWidget(self.name, 1)
        row.addWidget(self.minus)
        row.addWidget(self.score)
        row.addWidget(self.plus)

    def refresh(self, name: str, score: int, active: bool, tip: str) -> None:
        self.name.setText(("▶ " if active else "") + name.replace("&", "&&"))
        self.name.setToolTip(tip)
        self.score.setText(str(score))
        self.setStyleSheet(
            f"TeamCard{{background:{self.colour};border-radius:12px;"
            f"border:4px solid {'#ffe600' if active else 'rgba(255,255,255,.35)'}}}"
            "QPushButton{color:white;background:rgba(0,0,0,.25);border:none;border-radius:8px;"
            "font-size:20px;font-weight:bold;padding:0}QPushButton:hover{background:rgba(0,0,0,.45)}"
            "QLabel{color:white;font-size:28px;font-weight:bold;min-width:44px}")
        self.name.setStyleSheet("background:transparent;text-align:left;font-size:19px;padding:4px")


class PlayScreen(QWidget):
    closed = Signal()

    def __init__(self, folder: GameFolder, sounds: Sounds):
        super().__init__()
        self.folder, self.sounds = folder, sounds
        self.sounds.enabled = folder.settings.sound
        self.game: Game | None = None
        self.outcome: Outcome | None = None
        self.theme = Theme(folder.settings.theme)
        path = folder.extra_image("background")
        self.background = QPixmap.fromImage(load_image(path, 2000)) if path else QPixmap()
        self._scaled_background = QPixmap()
        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self._tick)
        self.seconds = 0

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 10, 16, 12)
        top = QHBoxLayout()
        self.title = QLabel(folder.name)
        self.title.setTextFormat(Qt.PlainText)
        self.title.setStyleSheet("color:white;font-size:24px;font-weight:bold;background:rgba(0,0,0,.4);"
                                 "border-radius:10px;padding:4px 14px")
        top.addWidget(self.title)
        top.addStretch()
        self.undo_button = self._tool("↶ Undo", "Take back the last question or score change", self._undo)
        self.sound_button = self._tool("", "Sound on or off", self._toggle_sound)
        self.end_button = self._tool("Finish", "Show the final scores", self._show_final)
        self.full_button = self._tool("Full screen", "F11", self.toggle_fullscreen)
        self.exit_button = self._tool("✕ Close", "Back to my games", self.close_game)
        for b in (self.undo_button, self.sound_button, self.end_button, self.full_button, self.exit_button):
            top.addWidget(b)
        outer.addLayout(top)
        self.pages = QStackedWidget()
        outer.addWidget(self.pages, 1)
        self.team_bar = QWidget()
        self.team_row = QHBoxLayout(self.team_bar)
        self.team_row.setContentsMargins(0, 4, 0, 0)
        outer.addWidget(self.team_bar)
        self.cards: list[TeamCard] = []

        self.start_page = self._build_start()
        self.board_page = QWidget()
        QVBoxLayout(self.board_page).setContentsMargins(0, 6, 0, 0)
        self.question_page = self._build_question()
        self.effect_page = self._build_effect()
        self.final_page = QWidget()
        QVBoxLayout(self.final_page)
        for page in (self.start_page, self.board_page, self.question_page, self.effect_page, self.final_page):
            self.pages.addWidget(page)
        self._show(self.start_page)
        self._refresh_sound()

        for key, slot in (("Space", self._key_next), ("Return", self._key_next), ("C", self._key_correct),
                          ("X", self._key_wrong), ("T", self._start_timer), ("Ctrl+Z", self._undo),
                          ("F11", self.toggle_fullscreen), ("Escape", self._leave_fullscreen)):
            QShortcut(QKeySequence(key), self, activated=slot)

    # ------------------------------------------------------------- helpers
    def _tool(self, text, tip, slot):
        b = QPushButton(text)
        b.setToolTip(tip)
        b.setFocusPolicy(Qt.NoFocus)
        b.setStyleSheet("QPushButton{background:rgba(0,0,0,.4);color:white;border:none;border-radius:8px;"
                        "padding:7px 12px;font-size:14px}QPushButton:hover{background:rgba(0,0,0,.7)}"
                        "QPushButton:disabled{color:#aaa}")
        b.clicked.connect(slot)
        return b

    def paintEvent(self, _):
        p = QPainter(self)
        if not self.background.isNull():
            if self._scaled_background.size() != self.size():
                big = self.background.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                self._scaled_background = big.copy((big.width() - self.width()) // 2,
                                                   (big.height() - self.height()) // 2, self.width(), self.height())
            p.drawPixmap(0, 0, self._scaled_background)
            return
        grad = QLinearGradient(0, 0, 0, self.height())
        grad.setColorAt(0, self.theme.bg1)
        grad.setColorAt(1, self.theme.bg2)
        p.fillRect(self.rect(), grad)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 16))
        for i in range(0, 360, 24):   # soft rays, as in a game show
            p.drawPie(QRectF(self.width() / 2 - 3000, self.height() - 3000, 6000, 6000), i * 16, 12 * 16)

    def _show(self, page: QWidget) -> None:
        playing = self.game is not None
        self.team_bar.setVisible(playing and self.game.jeopardy and page is not self.final_page)
        self.undo_button.setVisible(playing)
        self.end_button.setVisible(page is self.board_page and self.game.jeopardy)
        self.pages.setCurrentWidget(page)
        self.setFocus()
        self._refresh_teams()

    def _clear(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
            elif item.layout():
                self._clear(item.layout())

    def _toggle_sound(self):
        self.sounds.enabled = not self.sounds.enabled
        self._refresh_sound()

    def _refresh_sound(self):
        for view in (self.picture, self.effect_picture):
            view.set_muted(not self.sounds.enabled)
        self.sound_button.setText("Sound: on" if self.sounds.enabled else "Sound: off")

    def toggle_fullscreen(self):
        w = self.window()
        w.showNormal() if w.isFullScreen() else w.showFullScreen()

    def _leave_fullscreen(self):
        if self.window().isFullScreen():
            self.window().showNormal()

    def close_game(self):
        self.timer.stop()
        self._stop_media()
        self.closed.emit()

    # --------------------------------------------------------- start page
    def _build_start(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(FitLabel(self.folder.name, "#ffffff", outline=True, biggest=130), 3)
        box = QFrame()
        box.setObjectName("box")
        box.setMaximumWidth(620)
        box.setStyleSheet("#box{background:white;border-radius:16px}"
                          "QLabel{color:#222;font-size:17px;font-weight:bold}"
                          "QComboBox,QSpinBox{font-size:18px}"
                          "QLineEdit{font-size:18px;padding:6px;border:1px solid #999;border-radius:6px}")
        grid = QGridLayout(box)
        grid.setContentsMargins(22, 18, 22, 18)
        s = self.folder.settings
        self.board_choice = QComboBox()
        for key, label in BOARDS.items():
            self.board_choice.addItem(label, key)
        self.board_choice.setCurrentIndex(list(BOARDS).index(s.board))
        self.team_count = QSpinBox(minimum=2, maximum=6, value=min(max(len(s.teams), 2), 6))
        self.team_count.valueChanged.connect(self._team_fields)
        grid.addWidget(QLabel("Board"), 0, 0)
        grid.addWidget(self.board_choice, 0, 1)
        self.board_choice.currentIndexChanged.connect(self._team_fields)
        self.team_label = QLabel("Teams")
        grid.addWidget(self.team_label, 1, 0)
        grid.addWidget(self.team_count, 1, 1)
        names = QGridLayout()
        self.team_names = []
        for i in range(6):
            e = QLineEdit(s.teams[i] if i < len(s.teams) else f"Team {i + 1}")
            e.setMaxLength(24)
            e.setStyleSheet(f"border-left:10px solid {TEAM_COLOURS[i]}")
            e.setAccessibleName(f"Name of team {i + 1}")
            self.team_names.append(e)
            names.addWidget(e, i // 2, i % 2)
        grid.addLayout(names, 2, 0, 1, 2)
        grid.setColumnStretch(1, 1)
        self.start_button = big_button("Start game", "#2a9d4a", self.start, 26)
        grid.addWidget(self.start_button, 3, 0, 1, 2)
        layout.addWidget(box, 0, Qt.AlignHCenter)
        layout.addStretch(1)
        self._team_fields()
        return page

    def _team_fields(self):
        """Only Jeopardy has teams, because only Jeopardy keeps the score."""
        teams = self.board_choice.currentData() == "jeopardy"
        self.team_label.setVisible(teams)
        self.team_count.setVisible(teams)
        for i, e in enumerate(self.team_names):
            e.setVisible(teams and i < self.team_count.value())

    def start(self) -> None:
        s = self.folder.settings
        s.board = self.board_choice.currentData()
        if s.board == "jeopardy":
            s.teams = [e.text().strip() or f"Team {i + 1}"
                       for i, e in enumerate(self.team_names[:self.team_count.value()])]
        try:
            self.folder.save()
        except OSError:
            pass   # a read-only folder can still be played
        self.new_game()

    def new_game(self) -> None:
        self.game = Game(self.folder)
        self._clear(self.team_row)
        self.cards = []
        for i in range(len(self.game.teams)):
            card = TeamCard(i)
            card.picked.connect(self._pick_team)
            card.adjusted.connect(self._adjust)
            self.cards.append(card)
            self.team_row.addWidget(card, 1)
        self._show_board()

    # --------------------------------------------------------------- teams
    def _refresh_teams(self):
        if not self.game:
            return
        self.undo_button.setEnabled(self.game.can_undo)
        for card, team in zip(self.cards, self.game.teams):
            card.refresh(team.name, team.score, card.index == self.game.answering,
                         "Click to let this team answer")

    def _pick_team(self, index: int):
        """Let the teacher decide who answers.  Not while an effect is on screen."""
        if self.pages.currentWidget() is self.effect_page:
            return
        self.game.answering = index
        if self.game.tile is None:
            self.game.current = index
        self._refresh_teams()

    def _adjust(self, index: int, sign: int):
        self.game.adjust(index, sign * self.game.unit)
        self._refresh_teams()

    def _undo(self):
        if self.game and self.game.can_undo:
            self.timer.stop()
            self._stop_media()
            self.game.undo()
            self._show_board()

    # --------------------------------------------------------------- board
    def _show_board(self) -> None:
        self.timer.stop()
        self.outcome = None
        layout = self.board_page.layout()
        self._clear(layout)
        host = QWidget()
        grid = QGridLayout(host)
        grid.setContentsMargins(0, 0, 0, 0)
        tiles = self.game.tiles
        if self.game.jeopardy:
            grid.setSpacing(4)
            for c, text in enumerate(self.game.categories):
                grid.addWidget(FitLabel(text, self.theme.panel_text, self.theme.panel, biggest=46), 0, c)
                grid.setColumnStretch(c, 1)
            for r in range(max((t.row for t in tiles), default=0) + 2):
                grid.setRowStretch(r, 1)
        else:
            columns = max(1, min(10, math.ceil(math.sqrt(len(tiles) * 1.7))))
            for i in range(columns):
                grid.setColumnStretch(i, 1)
            for i in range(math.ceil(len(tiles) / columns)):
                grid.setRowStretch(i, 1)
        icons = {} if self.game.jeopardy else self.folder.icons()[0]
        for i, tile in enumerate(tiles):
            own = icons.get(tile.label)     # replaces the letter; the default picture goes behind it
            b = TileButton(tile.label, self.theme, own or icons.get(DEFAULT_ICON), show_label=own is None,
                           square=self.game.jeopardy)
            b.setEnabled(not tile.used)
            b.clicked.connect(lambda _=False, t=tile: self._open(t))
            if self.game.jeopardy:
                grid.addWidget(b, tile.row + 1, tile.column)
            else:
                grid.addWidget(b, i // columns, i % columns)
        layout.addWidget(host)
        self._show(self.board_page)

    def _open(self, tile: Tile) -> None:
        if tile.used or self.game.tile is not None:
            return
        self.game.open(tile)
        self.sounds.play("open")
        self.question_label.setText(tile.question)
        self.picture.show_picture(tile.picture.path)
        self.answer_label.setText("")
        self.show_answer.setVisible(bool(tile.picture.answer))
        self.answer_label.setVisible(bool(tile.picture.answer))
        self.value_label.setText(str(tile.value) if tile.value else tile.label)
        self.correct_button.setEnabled(True)
        self.wrong_button.setEnabled(True)
        self.back_button.setText("Close question")
        self.back_button.setToolTip("Back to the board. The tile can be chosen again.")
        self.timer_button.setText("Timer")
        self._show(self.question_page)

    # ------------------------------------------------------------ question
    def _build_question(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 6, 0, 0)
        head = QHBoxLayout()
        self.value_label = FitLabel("", self.theme.tile_text, self.theme.tile1, biggest=60)
        self.question_label = FitLabel("", self.theme.panel_text, self.theme.panel, biggest=80)
        head.addWidget(self.value_label, 1)
        head.addWidget(self.question_label, 9)
        layout.addLayout(head, 2)
        self.picture = PictureView("#ffffff")
        layout.addWidget(self.picture, 9)
        self.answer_label = FitLabel("", self.theme.panel_text, self.theme.panel, biggest=80)
        layout.addWidget(self.answer_label, 2)
        row = QHBoxLayout()
        self.back_button = big_button("Close question", "#666666", self._close_question, 16)
        self.timer_button = big_button("Timer", "#5a4fcf", self._start_timer)
        self.show_answer = big_button("Show answer", "#1d6fd1", self._reveal)
        self.correct_button = big_button("✓ Correct", "#2a9d4a", self._correct)
        self.wrong_button = big_button("✗ Wrong", "#d62839", self._wrong)
        self.show_answer.setToolTip("Space")
        self.correct_button.setToolTip("C")
        self.wrong_button.setToolTip("X")
        self.timer_button.setToolTip("T")
        row.addWidget(self.back_button)
        row.addStretch()
        for b in (self.timer_button, self.show_answer, self.correct_button, self.wrong_button):
            row.addWidget(b)
        layout.addLayout(row)
        return page

    def _on(self, page) -> bool:
        return self.pages.currentWidget() is page

    def _reveal(self):
        if self._on(self.question_page) and self.game.tile:
            self.timer.stop()
            self.answer_label.setText(self.game.tile.picture.answer)

    def _start_timer(self):
        if self._on(self.question_page):
            self.seconds = self.folder.settings.timer
            self.timer_button.setText(f"⏱ {self.seconds}")
            self.timer.start()

    def _tick(self):
        self.seconds -= 1
        if self.seconds <= 0:
            self.timer.stop()
            self.timer_button.setText("Time's up!")
            self.sounds.play("time")
        else:
            self.timer_button.setText(f"⏱ {self.seconds}")
            self.sounds.play("tick")

    def _correct(self):
        if not self._on(self.question_page) or not self.correct_button.isEnabled():
            return
        self.timer.stop()
        self.picture.show_picture(None)
        self._show_effect(self.game.correct())

    def _wrong(self):
        if not self._on(self.question_page) or not self.wrong_button.isEnabled():
            return
        self.timer.stop()
        self.sounds.play("bad")
        if self.game.wrong():          # Jeopardy: the next team may try
            self.timer_button.setText("Timer")
            self._mark_attempted("Nobody knows", "Back to the board. The tile is used up.")
        elif self.game.jeopardy and self.game.tile.picture.answer:
            self._mark_attempted("Back to board", "")
            self.correct_button.setEnabled(False)
            self.wrong_button.setEnabled(False)
            self._reveal()
        else:
            self._next_turn()
            return
        self._refresh_teams()

    def _mark_attempted(self, text, tip):
        self.back_button.setText(text)
        self.back_button.setToolTip(tip)

    def _close_question(self):
        self.timer.stop()
        if self.game.tried:            # somebody answered already, so the tile is used
            self._next_turn()
        else:
            self._stop_media()
            self.game.cancel()
            self._show_board()

    def _stop_media(self):
        self.picture.show_picture(None)
        self.effect_picture.show_picture(None)

    def _next_turn(self):
        self._stop_media()
        self.game.end_turn()
        if self.game.finished:
            self._show_final()
        else:
            self._show_board()

    # -------------------------------------------------------------- effect
    def _build_effect(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 6, 0, 0)
        self.effect_title = FitLabel("", "#ffffff", outline=True, biggest=90)
        self.effect_picture = PictureView()
        self.effect_text = FitLabel("", "#ffffff", outline=True, biggest=70)
        layout.addWidget(self.effect_title, 2)
        layout.addWidget(self.effect_picture, 8)
        self.boxes = QWidget()
        self.box_row = QHBoxLayout(self.boxes)
        layout.addWidget(self.boxes, 8)
        layout.addWidget(self.effect_text, 2)
        self.choice_row = QHBoxLayout()
        layout.addLayout(self.choice_row)
        return page

    def _show_effect(self, outcome: Outcome) -> None:
        self.outcome = outcome
        effect = outcome.effect
        if not (effect.path and is_video(effect.path)):   # a video brings its own sound
            self.sounds.play(effect.kind)
        mystery = effect.action == "mystery"
        self.effect_title.setText(effect.title)
        self.effect_title.setVisible(bool(effect.title))
        self.effect_text.setText(outcome.text)
        self.effect_picture.setVisible(not mystery or effect.path is not None)
        self.boxes.setVisible(mystery)
        self.effect_picture.show_picture(effect.path, "★")
        self._clear(self.box_row)
        if mystery:
            for i in range(3):
                b = TileButton("?", self.theme)
                b.clicked.connect(lambda: self._show_effect(self.game.open_mystery()))
                self.box_row.addWidget(b, 1)
        self._effect_buttons()
        self._show(self.effect_page)

    def _effect_buttons(self):
        self._clear(self.choice_row)
        self.choice_row.addStretch()
        for i in self.outcome.choices:
            name = self.game.teams[i].name.replace("&", "&&")
            self.choice_row.addWidget(big_button(name, TEAM_COLOURS[i], lambda _=False, t=i: self._choose(t), 22))
        if self.outcome.done:
            self.choice_row.addWidget(big_button("Back to board", "#1d6fd1", self._next_turn, 22))
        else:
            self.choice_row.addWidget(big_button("Skip", "#666666", self._next_turn, 16))
        self.choice_row.addStretch()

    def _choose(self, team: int):
        self.game.choose(self.outcome, team)
        self.sounds.play("special")
        self.effect_text.setText(self.outcome.text)
        self._effect_buttons()
        self._refresh_teams()

    # --------------------------------------------------------------- final
    def _show_final(self):
        self.timer.stop()
        layout = self.final_page.layout()
        self._clear(layout)
        ranking = self.game.ranking()
        best = [t for t in ranking if t.score == ranking[0].score]
        if not ranking:
            text = "Well done, everyone!"
        elif len(best) == 1:
            text = f"{best[0].name} wins!"
        else:
            text = "It's a tie!"
        layout.addWidget(FitLabel(text, "#ffffff", outline=True, biggest=130), 3)
        place = 0
        for i, team in enumerate(ranking):
            if i == 0 or team.score != ranking[i - 1].score:
                place = i + 1
            colour = TEAM_COLOURS[next(n for n, t in enumerate(self.game.teams) if t is team)]
            layout.addWidget(FitLabel(f"{place}.   {team.name}   {team.score}", "#ffffff", colour, biggest=54), 1)
        layout.addStretch(1)
        row = QHBoxLayout()
        row.addStretch()
        if not self.game.finished:
            row.addWidget(big_button("Keep playing", "#1d6fd1", self._show_board))
        row.addWidget(big_button("Play again", "#2a9d4a", self.new_game))
        row.addWidget(big_button("Close", "#666666", self.close_game))
        row.addStretch()
        layout.addLayout(row)
        self.sounds.play("win")
        self._show(self.final_page)

    # ---------------------------------------------------------------- keys
    def _key_next(self):
        page = self.pages.currentWidget()
        focus = self.focusWidget()
        if page is self.board_page and isinstance(focus, TileButton):
            focus.click()
        elif page is self.start_page:
            self.start()
        elif page is self.question_page:
            self._reveal()
        elif page is self.effect_page and self.outcome and self.outcome.done:
            self._next_turn()

    def _key_correct(self):
        self._correct()

    def _key_wrong(self):
        self._wrong()

    def keyPressEvent(self, event):
        """A letter or number key opens that tile."""
        if self._on(self.board_page) and self.game and not self.game.jeopardy and event.text():
            for tile in self.game.tiles:
                if tile.label == event.text().upper() and not tile.used:
                    self._open(tile)
                    return
        super().keyPressEvent(event)
