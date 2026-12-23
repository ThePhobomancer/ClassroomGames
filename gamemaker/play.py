"""The screens the class sees: start, board, question, effect, final scores."""

from __future__ import annotations

import math
import random
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QLinearGradient, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QSizePolicy, QSpinBox, QStackedWidget, QVBoxLayout, QWidget)

from .choices import MAX_OTHERS, MAX_SHOWN, pick_choices
from .editor import ClassListDialog
from .engine import Game, Outcome, StudentPicker, Tile
from .i18n import team_name, tr
from .library import (BOARDS, BOXES, DEFAULT_ICON, KOREAN, KOREAN_KEYS, SYLLABLES, GameFolder, Library, fill_sentence, hint_text,
                      is_video)
from .sound import Sounds
from .wheel import Wheel
from .winner import Podium
from .widgets import ChoiceButton, FitLabel, PictureView, Recording, Theme, TileButton, load_image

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
        for b, tip in ((self.minus, tr("Take points away")), (self.plus, tr("Give points"))):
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

    def __init__(self, folder: GameFolder, sounds: Sounds, library: Library):
        super().__init__()
        self.folder, self.sounds, self.library = folder, sounds, library
        self.recording = Recording(self)
        self.wheel: Wheel | None = None
        self.tile: Tile | None = None          # the question on screen
        self.hint_step = 0
        self.final_tile: Tile | None = None    # set during the final round
        self.final_done = False
        self.bets: list[int] = []
        self.sounds.enabled = folder.settings.sound
        self.own_sounds = folder.effect_sounds()[0]
        self.own_sound = Recording(self)       # plays them, beside the recording of a question
        self.tick_sound = Recording(self)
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
        self.student_button = self._tool(tr("Pick a student"), "F2", self._spin)
        self.undo_button = self._tool(tr("↶ Undo"), tr("Take back the last question or score change"), self._undo)
        self.sound_button = self._tool("", tr("Sound on or off"), self._toggle_sound)
        self.end_button = self._tool(tr("Finish"), tr("End the game"), self._finish)
        self.full_button = self._tool(tr("Full screen"), "F11", self.toggle_fullscreen)
        self.exit_button = self._tool(tr("✕ Close"), tr("Back to my games"), self.close_game)
        for b in (self.student_button, self.undo_button, self.sound_button, self.end_button, self.full_button, self.exit_button):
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
        self.review_page = self._build_review()
        self.final_page, self.bets_page, self.judge_page = QWidget(), QWidget(), QWidget()
        for page in (self.final_page, self.bets_page, self.judge_page):
            QVBoxLayout(page)
        for page in (self.start_page, self.board_page, self.question_page, self.effect_page, self.bets_page,
                     self.judge_page, self.final_page, self.review_page):
            self.pages.addWidget(page)
        self._show(self.start_page)
        self._refresh_sound()

        for key, slot in (("Space", self._key_next), ("Return", self._key_next), ("C", self._correct),
                          ("X", self._wrong), ("T", self._start_timer), ("H", self._hint),
                          ("F2", self._spin), ("Ctrl+Z", self._undo),
                          ("F11", self.toggle_fullscreen), ("Escape", self._leave_fullscreen)):
            QShortcut(QKeySequence(key), self, activated=lambda k=key, s=slot: self._key(k, s))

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
        self.team_bar.setVisible(playing and self.game.jeopardy and page in (
            self.board_page, self.question_page, self.effect_page))
        self.student_button.setVisible(playing and self.wheel is not None and page not in (
            self.final_page, self.review_page))
        self.undo_button.setVisible(playing)
        self.end_button.setVisible(page is self.board_page and (
            self.game.jeopardy or any(t.used for t in self.game.tiles)))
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

    def _sound(self, event: str, built_in: str = "") -> None:
        """The teacher's own sound for this moment, or the built-in one."""
        player = self.tick_sound if event == "tick" else self.own_sound   # a tick must not cut off the rest
        player.stop()
        own = self.own_sounds.get(event)
        if own:
            player.play(random.choice(own))
        else:
            self.sounds.play(built_in or event)

    def _play_recording(self, path: Path) -> None:
        self.own_sound.stop()
        self.recording.play(path)

    def _toggle_sound(self):
        self.sounds.enabled = not self.sounds.enabled
        self._refresh_sound()

    def _refresh_sound(self):
        for view in (self.picture, self.effect_picture):
            view.set_muted(not self.sounds.enabled)
        for player in (self.recording, self.own_sound, self.tick_sound):
            player.set_muted(not self.sounds.enabled)
        self.sound_button.setText(tr("Sound: on") if self.sounds.enabled else tr("Sound: off"))

    def toggle_fullscreen(self):
        w = self.window()
        w.showNormal() if w.isFullScreen() else w.showFullScreen()

    def _leave_fullscreen(self):
        if self.window().isFullScreen():
            self.window().showNormal()

    def close_game(self):
        self.timer.stop()
        self._stop_media()
        self.own_sound.stop()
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
            self.board_choice.addItem(tr(label), key)
        self.board_choice.setCurrentIndex(list(BOARDS).index(s.board))
        self.team_count = QSpinBox(minimum=2, maximum=6, value=min(max(len(s.teams), 2), 6))
        self.team_count.valueChanged.connect(self._team_fields)
        grid.addWidget(QLabel(tr("Board")), 0, 0)
        grid.addWidget(self.board_choice, 0, 1)
        self.board_choice.currentIndexChanged.connect(self._team_fields)
        self.team_label = QLabel(tr("Teams"))
        grid.addWidget(self.team_label, 1, 0)
        grid.addWidget(self.team_count, 1, 1)
        names = QGridLayout()
        self.team_names = []
        for i in range(6):
            e = QLineEdit(team_name(s.teams[i] if i < len(s.teams) else "", i + 1))
            e.setMaxLength(24)
            e.setStyleSheet(f"border-left:10px solid {TEAM_COLOURS[i]}")
            e.setAccessibleName(tr("Name of team {n}", n=i + 1))
            self.team_names.append(e)
            names.addWidget(e, i // 2, i % 2)
        grid.addLayout(names, 2, 0, 1, 2)
        self.class_choice = QComboBox()
        self._fill_classes(s.student_class)
        lists = QPushButton(tr("Class lists…"))
        lists.setFocusPolicy(Qt.NoFocus)
        lists.clicked.connect(self._edit_classes)
        students = QHBoxLayout()
        students.addWidget(self.class_choice, 1)
        students.addWidget(lists)
        grid.addWidget(QLabel(tr("Students")), 3, 0)
        grid.addLayout(students, 3, 1)
        grid.setColumnStretch(1, 1)
        self.start_button = big_button(tr("Start game"), "#2a9d4a", self.start, 26)
        grid.addWidget(self.start_button, 4, 0, 1, 2)
        self.continue_button = big_button(tr("Continue the last game"), "#1d6fd1", self.resume, 18)
        self.continue_button.setVisible(self._unfinished() is not None)
        grid.addWidget(self.continue_button, 5, 0, 1, 2)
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

    def _fill_classes(self, selected: str):
        self.class_choice.clear()
        self.class_choice.addItem(tr("No student picker"), "")
        for name, students in self.library.classes.items():
            if students:
                self.class_choice.addItem(f"{name}  ({len(students)})", name)
        self.class_choice.setCurrentIndex(max(0, self.class_choice.findData(selected)))

    def _edit_classes(self):
        dialog = ClassListDialog(self.library, self)
        if dialog.exec():
            self._fill_classes(dialog.current_name() or self.class_choice.currentData())

    def start(self) -> None:
        s = self.folder.settings
        s.student_class = self.class_choice.currentData() or ""
        s.board = self.board_choice.currentData()
        if s.board == "jeopardy":
            s.teams = [team_name(e.text().strip(), i + 1)
                       for i, e in enumerate(self.team_names[:self.team_count.value()])]
        try:
            self.folder.save()
        except OSError:
            pass   # a read-only folder can still be played
        self._make_wheel(s.student_class)
        self.new_game()

    def _make_wheel(self, student_class: str) -> None:
        names = self.library.classes.get(student_class)
        if self.wheel:
            self.wheel.deleteLater()
        self.wheel = Wheel(StudentPicker(names), self) if names else None
        if self.wheel:
            self.wheel.stopped.connect(lambda: self._sound("student", "reward"))

    def _unfinished(self) -> Game | None:
        saved = self.folder.load_progress()
        try:
            return Game(self.folder, saved=saved) if saved else None
        except ValueError:
            return None

    def resume(self) -> None:
        game = self._unfinished()
        if game:
            self._make_wheel(self.class_choice.currentData() or "")
            self._begin(game)

    def new_game(self) -> None:
        self._begin(Game(self.folder))

    def _begin(self, game: Game) -> None:
        self.game = game
        self.final_tile, self.final_done = None, False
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
                         tr("Click to let this team answer"))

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
            self.final_tile, self.final_done = None, False
            self._show_board()

    # --------------------------------------------------------------- board
    def _show_board(self) -> None:
        self.timer.stop()
        self.outcome = None
        if self.game.can_undo:         # something happened, so the game is worth keeping
            self.folder.save_progress(self.game.state())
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
            b = TileButton(tile.label, self.theme, own or icons.get(DEFAULT_ICON), square=self.game.jeopardy,
                           show_label=own is None or self.folder.settings.icon_labels)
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
        self._show_question(tile)

    def _show_question(self, tile: Tile) -> None:
        final, s = tile is self.final_tile, self.folder.settings
        self.tile, self.hint_step = tile, 0
        self.question_label.setText(tile.question)
        self.picture.show_picture(tile.picture.path)
        self._text_only(self.question_page, self.question_label, self.picture, tile)
        answer = tile.picture.solution
        most = MAX_OTHERS if tile.picture.from_others else MAX_SHOWN
        self._set_choices(pick_choices(tile.picture.choices, self.game.rng, most) if s.choices else [])
        marked = any(c.right for c in self.choices)        # the answer is one of the choices
        self._set_answer("")
        self.answer_label.setVisible(bool(self.answer_label.text() or (answer and not marked)))
        self.show_answer.setVisible(bool(answer))
        self.hint_button.setVisible(s.hints and (len(self._wrong_choices()) > 1 if marked else
                                                 any(c.isalnum() for c in answer)))
        self.hint_button.setEnabled(True)
        self.question_sound.setVisible(tile.sound is not None)
        self.answer_sound.setVisible(tile.picture.sound is not None)
        self.answer_row.setVisible(not self.answer_label.isHidden() or not self.answer_sound.isHidden())
        if s.recordings and tile.sound and not (tile.picture.path and is_video(tile.picture.path)):
            self._play_recording(tile.sound)
        else:
            self._sound("open")
        for b in (self.correct_button, self.wrong_button):
            b.setVisible(not final)
        self.judge_button.setVisible(final)
        self.value_label.setText(str(tile.value) if tile.value else tile.label)
        self.correct_button.setEnabled(True)
        self.wrong_button.setEnabled(True)
        self.back_button.setText(tr("Close question"))
        self.back_button.setToolTip(tr("Back to the board. The tile can be chosen again."))
        self.timer_button.setText(tr("Timer"))
        self._show(self.question_page)

    # ------------------------------------------------------------ question
    @staticmethod
    def _text_only(page: QWidget, label: FitLabel, picture: PictureView, tile: Tile) -> None:
        """Without a picture, the question gets its place."""
        picture.setVisible(tile.picture.path is not None)
        page.layout().setStretch(0, 2 if tile.picture.path else 11)
        label.set_biggest(80 if tile.picture.path else 150)

    def _build_question(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 6, 0, 0)
        head = QHBoxLayout()
        self.value_label = FitLabel("", self.theme.tile_text, self.theme.tile1, biggest=60)
        self.question_label = FitLabel("", self.theme.panel_text, self.theme.panel, biggest=80)
        head.addWidget(self.value_label, 1)
        head.addWidget(self.question_label, 9)
        self.question_sound = big_button(tr("♪ Listen"), "#0a9396", lambda: self._play_recording(self.tile.sound), 16)
        head.addWidget(self.question_sound)
        layout.addLayout(head, 2)
        self.picture = PictureView("#ffffff")
        layout.addWidget(self.picture, 9)
        self.choices: list[ChoiceButton] = []
        self.choice_panel = QWidget()
        self.choice_grid = QGridLayout(self.choice_panel)
        self.choice_grid.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.choice_panel, 4)
        self.answer_label = FitLabel("", self.theme.panel_text, self.theme.panel, biggest=80)
        self.answer_sound = big_button(tr("♪ Listen"), "#0a9396", lambda: self._play_recording(self.tile.picture.sound), 16)
        for b in (self.question_sound, self.answer_sound):     # as high as the text beside it
            b.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Ignored)
        self.answer_row = QWidget()
        below = QHBoxLayout(self.answer_row)
        below.setContentsMargins(0, 0, 0, 0)
        below.addWidget(self.answer_label, 1)
        below.addWidget(self.answer_sound)
        layout.addWidget(self.answer_row, 2)
        row = QHBoxLayout()
        self.back_button = big_button(tr("Close question"), "#666666", self._close_question, 16)
        self.timer_button = big_button(tr("Timer"), "#5a4fcf", self._start_timer)
        self.hint_button = big_button(tr("Hint"), "#b35c00", self._hint)
        self.hint_button.setToolTip("H")
        self.judge_button = big_button(tr("Check the teams"), "#2a9d4a", self._show_judge)
        self.show_answer = big_button(tr("Show answer"), "#1d6fd1", self._reveal)
        self.correct_button = big_button(tr("✓ Correct"), "#2a9d4a", self._correct)
        self.wrong_button = big_button(tr("✗ Wrong"), "#d62839", self._wrong)
        self.show_answer.setToolTip(tr("Space"))
        self.correct_button.setToolTip("C")
        self.wrong_button.setToolTip("X")
        self.timer_button.setToolTip("T")
        row.addWidget(self.back_button)
        row.addStretch()
        for b in (self.timer_button, self.hint_button, self.show_answer, self.correct_button, self.wrong_button,
                  self.judge_button):
            row.addWidget(b)
        layout.addLayout(row)
        return page

    def _on(self, page) -> bool:
        return self.pages.currentWidget() is page

    # -- multiple choice
    def _set_choices(self, choices):
        self._clear(self.choice_grid)
        self.choices = [ChoiceButton("ABCDEF"[i], c.text, c.right, self.theme) for i, c in enumerate(choices)]
        columns = 2 if len(choices) in (2, 4) else 3
        for i in range(3):
            self.choice_grid.setColumnStretch(i, int(i < columns))
            self.choice_grid.setRowStretch(i, int(i * columns < len(choices)))
        for i, b in enumerate(self.choices):
            b.clicked.connect(lambda _=False, b=b: self._choose_answer(b))
            self.choice_grid.addWidget(b, i // columns, i % columns)
        self.choice_panel.setVisible(bool(choices))

    def _wrong_choices(self) -> list[ChoiceButton]:
        """Those that are still open."""
        return [b for b in self.choices if not b.right and not b.state]

    def _choose_answer(self, choice: ChoiceButton):
        """Shows if a choice is right.  The teacher still decides with Correct or Wrong."""
        if choice.right:
            self._reveal()
        elif any(b.right for b in self.choices):
            choice.mark("wrong")
            self.hint_button.setEnabled(len(self._wrong_choices()) > 1)
            self._sound("wrong", "bad")

    def _reveal(self):
        if self._on(self.question_page) and self.tile and self.tile.picture.solution:
            self.timer.stop()
            self._set_answer(self.tile.picture.solution)
            for b in self.choices:
                if b.right:
                    b.mark("right")
            self.hint_button.setEnabled(False)
            if self.folder.settings.recordings:
                self._play_recording(self.tile.picture.sound)

    def _in_sentence(self, text: str) -> str:
        """The answer, or a hint, inside the practice sentence if there is one."""
        if self.tile.sentence and self.folder.settings.sentences:
            return fill_sentence(self.tile.sentence, text)
        return text

    def _set_answer(self, text: str) -> None:
        self.answer_label.setText(self._in_sentence(text))

    def _hint(self):
        if not self._on(self.question_page) or not self.hint_button.isVisible() or not self.hint_button.isEnabled():
            return
        if any(b.right for b in self.choices):       # takes one wrong choice away
            wrong = self._wrong_choices()
            self.game.rng.choice(wrong).mark("out")
            self.hint_button.setEnabled(len(wrong) > 2)
            return
        answer = self.tile.picture.solution
        self.hint_step += 1
        self._set_answer(hint_text(answer, self.hint_step))
        self.hint_button.setEnabled(hint_text(answer, self.hint_step + 1) != hint_text(answer, self.hint_step))

    def _start_timer(self):
        if self._on(self.question_page):
            self.seconds = self.folder.settings.timer
            self.timer_button.setText(f"⏱ {self.seconds}")
            self.timer.start()

    def _tick(self):
        self.seconds -= 1
        if self.seconds <= 0:
            self.timer.stop()
            self.timer_button.setText(tr("Time's up!"))
            self._sound("time")
        else:
            self.timer_button.setText(f"⏱ {self.seconds}")
            self._sound("tick")

    def _correct(self):
        if not self._on(self.question_page) or self.final_tile or not self.correct_button.isEnabled():
            return
        self.timer.stop()
        self._stop_media()
        outcome = self.game.correct()
        if outcome:
            self._show_effect(outcome)
        else:
            self._sound("correct", "reward")
            self._refresh_teams()
            self._next_turn()

    def _wrong(self):
        if not self._on(self.question_page) or self.final_tile or not self.wrong_button.isEnabled():
            return
        self.timer.stop()
        self._sound("wrong", "bad")
        if self.game.wrong():          # Jeopardy: the next team may try
            self.timer_button.setText(tr("Timer"))
            self._mark_attempted(tr("Nobody knows"), tr("Back to the board. The tile is used up."))
        elif self.game.jeopardy and self.game.tile.picture.solution:
            self._mark_attempted(tr("Back to board"), "")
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
        if self.final_tile:
            self._stop_media()
            self._show_bets()
        elif self.game.tried:            # somebody answered already, so the tile is used
            self._next_turn()
        else:
            self._stop_media()
            self.game.cancel()
            self._show_board()

    def _stop_media(self):
        self.tick_sound.stop()
        self.picture.show_picture(None)
        self.effect_picture.show_picture(None)
        self.review_picture.show_picture(None)
        self.recording.stop()

    def _next_turn(self):
        self._stop_media()
        self.game.end_turn()
        if self.game.finished:
            self._finish()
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
        recording = self.folder.effect_recording(effect.path)
        mystery = effect.action == "mystery"
        if recording:
            self._play_recording(recording)
        elif effect.path and is_video(effect.path):   # a video brings its own sound
            self.own_sound.stop()
        elif mystery and effect.path is None:         # the boxes that come after every correct answer
            self._sound("correct", "special")
        else:
            self._sound(effect.kind)
        self.effect_title.setText(effect.title)
        self.effect_title.setVisible(bool(effect.title))
        self.effect_text.setText(outcome.text)
        self.effect_picture.setVisible(not mystery or effect.path is not None)
        self.boxes.setVisible(mystery)
        self.effect_picture.show_picture(effect.path, "★")
        self._clear(self.box_row)
        if mystery:
            pictures = self.folder.icons(BOXES)[0]
            for i in range(3):
                own = pictures.get(str(i + 1)) or pictures.get(DEFAULT_ICON)
                b = TileButton("?", self.theme, own, show_label=own is None or self.folder.settings.box_labels)
                b.setAccessibleName(tr("Mystery box {n}", n=i + 1))
                b.clicked.connect(lambda _=False, n=i: self._show_effect(self.game.open_box(n)))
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
            self.choice_row.addWidget(big_button(tr("Back to board"), "#1d6fd1", self._next_turn, 22))
        else:
            self.choice_row.addWidget(big_button(tr("Skip"), "#666666", self._next_turn, 16))
        self.choice_row.addStretch()

    def _choose(self, team: int):
        self.game.choose(self.outcome, team)
        self._sound("special")
        self.effect_text.setText(self.outcome.text)
        self._effect_buttons()
        self._refresh_teams()

    # --------------------------------------------------------- final round
    def _finish(self):
        """The end of the game, with the final round before it in Jeopardy."""
        if self.game.jeopardy and self.folder.settings.final_round and not self.final_done:
            self.final_tile = self.final_tile or self.game.final_question()
            if self.final_tile:
                self.bets = []
                return self._show_bets()
        self._show_final()

    def _team_rows(self, page: QWidget, title: str, subtitle: str, extra) -> QHBoxLayout:
        """A page with one row for each team; extra(i) makes the widget on the right."""
        layout = page.layout()
        self._clear(layout)
        layout.addWidget(FitLabel(title, "#ffffff", outline=True, biggest=90), 2)
        layout.addWidget(FitLabel(subtitle, self.theme.panel_text, self.theme.panel, biggest=60), 2)
        for i, team in enumerate(self.game.teams):
            row = QHBoxLayout()
            row.addWidget(FitLabel(f"{team.name}   {team.score}", "#ffffff", TEAM_COLOURS[i], biggest=40), 1)
            right = extra(i)
            right.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Ignored)
            row.addWidget(right)
            layout.addLayout(row, 1)
        layout.setStretch(1, 1)
        buttons = QHBoxLayout()
        buttons.addStretch()
        layout.addLayout(buttons)
        return buttons

    def _show_bets(self):
        self.timer.stop()
        self.bet_boxes = []

        def bet(i):
            box = QSpinBox(minimum=0, maximum=self.game.most_bet(i), singleStep=self.game.unit)
            box.setValue(self.bets[i] if self.bets else 0)
            box.setPrefix(tr("Bet") + "  ")
            box.setSuffix("  " + tr("of {n}", n=box.maximum()))
            box.setAccessibleName(tr("Bet of {name}", name=self.game.teams[i].name))
            box.setStyleSheet("font-size:26px")
            box.setMinimumWidth(300)
            self.bet_boxes.append(box)
            return box
        row = self._team_rows(self.bets_page, tr("Final round: place your bets!"), self.final_tile.question, bet)
        if not self.game.finished:
            row.addWidget(big_button(tr("Back to board"), "#1d6fd1", self._leave_final))
        row.addWidget(big_button(tr("Skip the final round"), "#666666", self._skip_final))
        row.addWidget(big_button(tr("Show the question"), "#2a9d4a", self._final_question))
        row.addStretch()
        self._show(self.bets_page)

    def _leave_final(self):
        self.final_tile = None
        self._show_board()

    def _skip_final(self):
        self.final_tile, self.final_done = None, True
        self._show_final()

    def _final_question(self):
        self.bets = [b.value() for b in self.bet_boxes]
        self._show_question(self.final_tile)

    def _show_judge(self):
        self.timer.stop()
        self._stop_media()
        self.right = [False] * len(self.game.teams)

        def judge(i):
            b = big_button("", "#d62839", lambda: mark(i, not self.right[i]), 22)
            b.setMinimumWidth(300)
            self.judge_buttons.append(b)
            return b

        def mark(i, right):
            self.right[i] = right
            b = self.judge_buttons[i]
            b.setText(tr("✓ Correct") + f"  +{self.bets[i]}" if right else tr("✗ Wrong") + f"  −{self.bets[i]}")
            b.setStyleSheet(b.styleSheet().replace("#d62839", "#2a9d4a") if right else
                            b.styleSheet().replace("#2a9d4a", "#d62839"))
        self.judge_buttons = []
        answer = self.final_tile.picture.solution
        row = self._team_rows(self.judge_page, tr("Who was right?"), answer or self.final_tile.question, judge)
        for i in range(len(self.right)):
            mark(i, False)
        row.addWidget(big_button(tr("Show the final scores"), "#1d6fd1", self._end_final))
        row.addStretch()
        self._show(self.judge_page)

    def _end_final(self):
        self.game.finish_final(self.bets, self.right)
        self.final_tile, self.final_done = None, True
        self._show_final()

    # -------------------------------------------------------- final scores
    def _show_final(self):
        self.timer.stop()
        if self.game.finished or self.final_done:
            self.folder.save_progress(None)
        layout = self.final_page.layout()
        self._clear(layout)
        ranking = self.game.ranking()
        best = [t for t in ranking if t.score == ranking[0].score]
        if not ranking:
            text = tr("Well done, everyone!")
        elif len(best) == 1:
            text = tr("Congratulations, {name}!", name=best[0].name)
        else:
            text = tr("It's a tie!")
        places = []
        for i, team in enumerate(ranking):
            place = places[-1][0] if i and team.score == ranking[i - 1].score else i + 1
            colour = TEAM_COLOURS[next(n for n, t in enumerate(self.game.teams) if t is team)]
            places.append((place, team.name, team.score, colour))
        if ranking and self.folder.settings.winner_screen:
            layout.addWidget(Podium(text, places[:3]), 9)
            places = places[3:]
        else:
            layout.addWidget(FitLabel(text, "#ffffff", outline=True, biggest=130), 3)
        for place, name, score, colour in places:
            layout.addWidget(FitLabel(f"{place}.   {name}   {score}", "#ffffff", colour, biggest=54), 1)
        if not self.folder.settings.winner_screen or not ranking:
            layout.addStretch(1)
        row = QHBoxLayout()
        row.addStretch()
        if not self.game.finished:
            row.addWidget(big_button(tr("Keep playing"), "#1d6fd1", self._show_board))
        if self.game.missed:
            row.addWidget(big_button(tr("Review missed pictures ({n})", n=len(self.game.missed)), "#5a4fcf",
                                     lambda: self._show_review(0)))
        row.addWidget(big_button(tr("Play again"), "#2a9d4a", self.new_game))
        row.addWidget(big_button(tr("Close"), "#666666", self.close_game))
        row.addStretch()
        layout.addLayout(row)
        self._sound("win")
        self._show(self.final_page)

    # -------------------------------------------------------------- review
    def _build_review(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 6, 0, 0)
        self.review_question = FitLabel("", self.theme.panel_text, self.theme.panel, biggest=80)
        self.review_picture = PictureView("#ffffff")
        self.review_answer = FitLabel("", self.theme.panel_text, self.theme.panel, biggest=80)
        layout.addWidget(self.review_question, 2)
        layout.addWidget(self.review_picture, 9)
        layout.addWidget(self.review_answer, 2)
        row = QHBoxLayout()
        row.addWidget(big_button(tr("Back to the scores"), "#666666", self._leave_review, 16))
        row.addStretch()
        self.review_count = QLabel()
        self.review_count.setStyleSheet("color:white;font-size:20px;font-weight:bold;background:rgba(0,0,0,.4);"
                                        "border-radius:10px;padding:6px 14px")
        self.review_back = big_button("◀", "#1d6fd1", lambda: self._show_review(self.review_index - 1))
        self.review_next = big_button("▶", "#1d6fd1", lambda: self._show_review(self.review_index + 1))
        self.review_back.setAccessibleName(tr("Previous picture"))
        self.review_next.setAccessibleName(tr("Next picture"))
        self.review_show = big_button(tr("Show answer"), "#2a9d4a", self._reveal_review)
        for w in (self.review_count, self.review_back, self.review_show, self.review_next):
            row.addWidget(w)
        layout.addLayout(row)
        return page

    def _show_review(self, index: int):
        missed = self.game.missed
        self.review_index = min(max(index, 0), len(missed) - 1)
        self.tile = missed[self.review_index]
        self.recording.stop()
        self.review_question.setText(self.tile.question)
        self.review_picture.set_muted(not self.sounds.enabled)
        self.review_picture.show_picture(self.tile.picture.path)
        self._text_only(self.review_page, self.review_question, self.review_picture, self.tile)
        self.review_answer.setText(self._in_sentence(""))
        self.review_show.setEnabled(bool(self.tile.picture.solution))
        self.review_count.setText(tr("{n} of {total}", n=self.review_index + 1, total=len(missed)))
        self.review_back.setEnabled(self.review_index > 0)
        self.review_next.setEnabled(self.review_index < len(missed) - 1)
        self._show(self.review_page)

    def _reveal_review(self):
        self.review_answer.setText(self._in_sentence(self.tile.picture.solution))
        self.review_show.setEnabled(False)
        if self.folder.settings.recordings:
            self._play_recording(self.tile.picture.sound)

    def _leave_review(self):
        self._stop_media()
        self._show(self.final_page)

    # ------------------------------------------------------ student picker
    def _spin(self):
        if self.wheel and self.game and not self._on(self.final_page) and not self._on(self.review_page):
            self.wheel.open()
            self.wheel.spin()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.wheel:
            self.wheel.setGeometry(self.rect())

    # ---------------------------------------------------------------- keys
    def _key(self, key: str, slot):
        if self.wheel and self.wheel.isVisible() and key != "F11":
            if key in ("Space", "Return", "F2"):
                self.wheel.spin()
            elif key == "Escape":
                self.wheel.hide()
        elif len(key) == 1 and self._on(self.board_page):
            self._open_by_label(key)       # on the board, C is the tile C and not "correct"
        else:
            slot()

    def _open_by_label(self, label: str) -> bool:
        if self.game and not self.game.jeopardy:
            wanted = {label.upper()}
            if any(tile.label in KOREAN + SYLLABLES for tile in self.game.tiles):
                letter = KOREAN_KEYS.get(label.upper(), label)      # R is the key of ㄱ, in either input mode
                wanted.add(letter)
                wanted.update(s for c, s in zip(KOREAN, SYLLABLES) if c == letter)      # ㄱ also opens 가
            for tile in self.game.tiles:
                if tile.label in wanted and not tile.used:
                    self._open(tile)
                    return True
        return False

    def _key_next(self):
        page = self.pages.currentWidget()
        focus = self.focusWidget()
        if page is self.board_page and isinstance(focus, TileButton):
            focus.click()
        elif page is self.start_page:
            self.start()
        elif page is self.question_page:
            self._reveal()
        elif page is self.review_page:
            if self.review_show.isEnabled():
                self._reveal_review()
            elif self.review_next.isEnabled():
                self._show_review(self.review_index + 1)
        elif page is self.effect_page and self.outcome and self.outcome.done:
            self._next_turn()

    def keyPressEvent(self, event):
        """A letter or number key opens that tile."""
        if self._on(self.board_page) and event.text() and self._open_by_label(event.text()):
            return
        super().keyPressEvent(event)
