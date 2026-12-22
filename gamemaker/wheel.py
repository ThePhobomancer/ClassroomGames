"""The spinning wheel that picks a student."""

from __future__ import annotations

import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from .i18n import tr
from .engine import StudentPicker

COLOURS = ["#e63946", "#ffb703", "#2a9d4a", "#1d6fd1", "#8338ec", "#fb8500", "#0a9396"]


class Wheel(QWidget):
    """Covers the whole game while it is open."""
    stopped = Signal()

    def __init__(self, picker: StudentPicker, parent: QWidget):
        super().__init__(parent)
        self.picker, self.names, self.chosen, self.angle = picker, picker.wheel(), "", 0.0
        self.turn = QVariantAnimation(self, duration=3500)
        self.turn.setEasingCurve(QEasingCurve.OutCubic)
        self.turn.valueChanged.connect(self._turned)
        self.turn.finished.connect(self._finished)
        self.spin_button, self.close_button = QPushButton(tr("Spin")), QPushButton(tr("Close"))
        for b, colour in ((self.spin_button, "#2a9d4a"), (self.close_button, "#666666")):
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(f"QPushButton{{background:{colour};color:white;border:2px solid white;border-radius:12px;"
                            "padding:10px 26px;font-size:22px;font-weight:bold}QPushButton:disabled{background:#888}")
        self.spin_button.clicked.connect(self.spin)
        self.close_button.clicked.connect(self.hide)
        layout = QVBoxLayout(self)
        layout.addStretch()
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(self.spin_button)
        row.addWidget(self.close_button)
        row.addStretch()
        layout.addLayout(row)
        self.hide()

    def open(self) -> None:
        self.names, self.chosen = self.picker.wheel(), ""
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()

    def spin(self) -> None:
        if self.turn.state() == QVariantAnimation.State.Running:
            return
        self.names, self.chosen = self.picker.wheel(), ""
        self._next = self.picker.pick()
        part = 360 / len(self.names)
        # The middle of the chosen part must stop at the pointer on top.
        goal = -(self.names.index(self._next) + .5) * part
        start = self.angle % 360
        self.turn.setStartValue(start)
        self.turn.setEndValue(start + 360 * 5 + (goal - start) % 360)
        self.spin_button.setEnabled(False)
        self.turn.start()

    def _turned(self, value) -> None:
        self.angle = float(value)
        self.update()

    def _finished(self) -> None:
        self.chosen = self._next
        self.spin_button.setEnabled(True)
        self.spin_button.setText(tr("Spin again"))
        self.update()
        self.stopped.emit()

    def hideEvent(self, event):
        self.turn.stop()
        self.spin_button.setEnabled(True)
        super().hideEvent(event)

    def mousePressEvent(self, _):
        self.spin()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(10, 14, 40, 225))
        top, bottom = 90, 90
        r = max(40.0, min(self.width() - 60, self.height() - top - bottom) / 2)
        c = QPointF(self.width() / 2, top + r)
        n = len(self.names)
        part = 360 / n
        font = QFont()
        font.setBold(True)
        size = max(9, min(34, int(2 * math.pi * r * .7 / n * .75)))
        for i, name in enumerate(self.names):
            colour = COLOURS[i % len(COLOURS)]
            if i == n - 1 and n > 1 and i % len(COLOURS) == 0:   # not the same as the first one beside it
                colour = COLOURS[1]
            p.setPen(QPen(QColor("white"), 2))
            p.setBrush(QColor(colour))
            begin = self.angle + i * part          # clockwise, 0 = top
            box = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
            if n == 1:
                p.drawEllipse(box)
            else:
                p.drawPie(box, round((90 - begin - part) * 16), round(part * 16))
            p.save()
            p.translate(c)
            p.rotate(begin + part / 2 - 90)
            font.setPixelSize(size)
            while font.pixelSize() > 8 and QFontMetricsF(font).horizontalAdvance(name) > r * .68:
                font.setPixelSize(font.pixelSize() - 1)
            p.setFont(font)
            p.drawText(QRectF(r * .24, -30, r * .7, 60), Qt.AlignRight | Qt.AlignVCenter, name)
            p.restore()
        p.setPen(QPen(QColor("white"), 3))
        p.setBrush(QColor("#22264a"))
        p.drawEllipse(c, r * .13, r * .13)
        p.setBrush(QColor("#ffe600"))
        p.setPen(QPen(QColor("#222"), 2))
        p.drawPolygon([QPointF(c.x() - 18, top - 16), QPointF(c.x() + 18, top - 16), QPointF(c.x(), top + 20)])
        font.setPixelSize(50)
        p.setFont(font)
        p.setPen(QColor("#ffe600"))
        p.drawText(QRectF(0, 4, self.width(), 66), Qt.AlignCenter, self.chosen)
