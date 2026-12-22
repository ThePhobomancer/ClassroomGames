"""The podium with confetti at the end of a Jeopardy game."""

from __future__ import annotations

import random

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

from .widgets import fit_font

CONFETTI = ["#ff595e", "#ffca3a", "#8ac926", "#1982c4", "#c77dff", "#ffffff"]
MEDALS = {1: ("#ffd700", "#d4a100"), 2: ("#dfe4ea", "#a4b0be"), 3: ("#e0995e", "#a8642e")}
HEIGHTS = {1: .52, 2: .36, 3: .24}


class Podium(QWidget):
    """teams: up to three of (place, name, score, colour), best first."""

    def __init__(self, title: str, teams: list[tuple[int, str, int, str]], parent=None):
        super().__init__(parent)
        self.title, self.teams = title, teams
        self.setAccessibleName(title)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        rng = random.Random()
        # x, y, speed, drift, size, turn, colour: positions are parts of the width and height
        self.pieces = [[rng.random(), rng.uniform(-1.1, 0), rng.uniform(.004, .011), rng.uniform(-.0012, .0012),
                        rng.uniform(7, 15), rng.uniform(0, 360), QColor(rng.choice(CONFETTI))] for _ in range(130)]
        self.timer = QTimer(self, interval=33)
        self.timer.timeout.connect(self._fall)

    def showEvent(self, _):
        self.timer.start()

    def hideEvent(self, _):
        self.timer.stop()

    def _fall(self):
        for piece in self.pieces:
            piece[0] = (piece[0] + piece[3]) % 1
            piece[1] = piece[1] + piece[2] if piece[1] < 1.05 else -.05
            piece[5] += 7
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        self._write(p, QRectF(w * .05, 0, w * .9, h * .2), self.title, "#ffffff", h * .15)
        step = min(w * .28, h * .62)
        order = [i for i in (1, 0, 2) if i < len(self.teams)]      # second, first, third
        left = (w - step * len(order)) / 2
        for spot, i in enumerate(order):
            place, name, score, colour = self.teams[i]
            top = h * (1 - HEIGHTS.get(place, .24))
            block = QRectF(left + spot * step + 4, top, step - 8, h - top)
            light, dark = MEDALS.get(place, MEDALS[3])
            shade = QLinearGradient(block.topLeft(), block.bottomLeft())
            shade.setColorAt(0, QColor(light))
            shade.setColorAt(1, QColor(dark))
            p.setPen(Qt.NoPen)
            p.setBrush(shade)
            p.drawRoundedRect(block, 8, 8)
            self._write(p, QRectF(block.x(), block.y(), block.width(), h * .16), str(place), "#3a2c00", h * .14, False)
            card = QRectF(block.x(), top - h * .2, block.width(), h * .19)
            p.setPen(QColor(255, 255, 255, 200))
            p.setBrush(QColor(colour))
            p.drawRoundedRect(card, 10, 10)
            self._write(p, card.adjusted(8, 2, -8, -h * .09), name, "#ffffff", h * .07, False)
            self._write(p, card.adjusted(8, h * .095, -8, -2), str(score), "#ffffff", h * .08, False)
        p.setPen(Qt.NoPen)
        for x, y, _, _, size, turn, colour in self.pieces:
            p.save()
            p.translate(x * w, y * h)
            p.rotate(turn)
            p.setBrush(colour)
            p.drawRect(QRectF(-size / 2, -size / 4, size, size / 2))
            p.restore()

    @staticmethod
    def _write(p, rect, text, colour, biggest, shadow=True):
        flags = Qt.AlignCenter | Qt.TextWordWrap
        p.setFont(fit_font(text, rect, flags, biggest))
        if shadow:
            p.setPen(QColor(0, 0, 0, 170))
            p.drawText(rect.translated(3, 4), flags, text)
        p.setPen(QColor(colour))
        p.drawText(rect, flags, text)
