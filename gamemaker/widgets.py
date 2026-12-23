"""Painted widgets that grow and shrink with the window, for use on a projector."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QPointF, QRectF, QSize, Qt, QUrl
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QImageReader, QLinearGradient, QMovie,
                           QPainter, QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import QPushButton, QAbstractButton, QSizePolicy, QWidget

from .i18n import tr
from .library import is_video

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink
except ImportError:          # pictures still work when the video parts are missing
    QMediaPlayer = None

# name: background top, bottom, tile top, bottom, tile text, panel, panel text
THEMES = {
    "Sky": ("#6ec3f4", "#d9f1ff", "#ff6b5e", "#d62839", "#ffffff", "#ffffff", "#17324d"),
    "Purple night": ("#2b0a78", "#6a11cb", "#ffb703", "#fb8500", "#2b0a4f", "#ffffff", "#2b0a4f"),
    "Meadow": ("#2f9e6e", "#c9f2c7", "#ffd23f", "#f5a300", "#4a2c00", "#ffffff", "#144d36"),
    "Quiz show": ("#060a3c", "#10189c", "#1c2be0", "#0d158f", "#ffd34d", "#1420b8", "#ffffff"),
    "Candy": ("#ff8fc7", "#ffe3f1", "#7b5cff", "#5836e0", "#ffffff", "#ffffff", "#4a1d6b"),
    "Chalkboard": ("#1f3b33", "#2f5548", "#f4f1e4", "#d9d3ba", "#1f3b33", "#294a40", "#f8f6ec"),
}


class Theme:
    def __init__(self, name: str):
        v = THEMES.get(name) or THEMES["Sky"]
        self.bg1, self.bg2, self.tile1, self.tile2, self.tile_text, self.panel, self.panel_text = map(QColor, v)


def load_image(path: Path, limit: int = 1600) -> QImage:
    """Load a picture the right way up, and not larger than needed."""
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    reader.setDecideFormatFromContent(True)
    size = reader.size()
    if size.isValid() and (max(size.width(), size.height()) > limit or path.suffix.lower() == ".svg"):
        reader.setScaledSize(size.scaled(limit, limit, Qt.KeepAspectRatio))
    return reader.read()


_thumbs: dict[tuple, QPixmap] = {}


def thumbnail(path: Path | None, w: int, h: int) -> QPixmap:
    if not path:
        return QPixmap()
    try:
        key = (str(path), path.stat().st_mtime_ns, w, h)
    except OSError:
        return QPixmap()
    if key not in _thumbs and is_video(path):
        _thumbs[key] = _film(w, h)
    if key not in _thumbs:
        if len(_thumbs) > 600:
            _thumbs.clear()
        image = load_image(path, max(w, h) * 2)
        _thumbs[key] = QPixmap() if image.isNull() else QPixmap.fromImage(
            image.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    return _thumbs[key]


def _film(w: int, h: int) -> QPixmap:
    """A stand-in for the thumbnail of a video."""
    pix = QPixmap(w, h)
    pix.fill(QColor("#26313d"))
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("white"))
    draw_play_sign(p, QRectF(pix.rect()))
    p.end()
    return pix


def draw_play_sign(p: QPainter, rect: QRectF) -> None:
    r, c = min(rect.width(), rect.height()) * .22, rect.center()
    p.drawPolygon([QPointF(c.x() - r * .7, c.y() - r), QPointF(c.x() - r * .7, c.y() + r),
                   QPointF(c.x() + r, c.y())])


def fit_font(text: str, rect: QRectF, flags: int, biggest: float = 400, bold: bool = True) -> QFont:
    """The largest font with which text fits into rect."""
    font = QFont()
    font.setBold(bold)
    low, high = 6, max(6, int(min(biggest, rect.height())))
    longest = max(text.split() or [""], key=len)
    while low < high:
        mid = (low + high + 1) // 2
        font.setPixelSize(mid)
        fm = QFontMetricsF(font)
        box = fm.boundingRect(rect, flags, text)
        fits = box.height() <= rect.height() and box.width() <= rect.width() + 1 \
            and (len(longest) > 25 or fm.horizontalAdvance(longest) <= rect.width())
        low, high = (mid, high) if fits else (low, mid - 1)
    font.setPixelSize(low)
    return font


def button(text: str, slot, kind: str = "", tip: str = "") -> QPushButton:
    b = QPushButton(text)
    b.setProperty("kind", kind)
    b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda: slot())
    return b


def file_filter(title: str, extensions: set[str]) -> str:
    return f"{tr(title)} (" + " ".join(f"*{e} *{e.upper()}" for e in sorted(extensions)) + ")"


class FitLabel(QWidget):
    """Text as large as the space allows, optionally on a rounded panel."""

    def __init__(self, text="", color="#fff", panel=None, outline=False, biggest=400, parent=None):
        super().__init__(parent)
        self._text, self.color, self.panel = text, QColor(color), QColor(panel) if panel else None
        self.outline, self.biggest = outline, biggest
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)

    def text(self) -> str:
        return self._text

    def setText(self, text: str) -> None:
        self._text = text
        self.setAccessibleName(text)
        self.update()

    def set_biggest(self, size: int) -> None:
        self.biggest = size
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        if self.panel:
            p.setPen(QPen(QColor(0, 0, 0, 60), 2))
            p.setBrush(self.panel)
            r = min(rect.height() / 4, 18)
            p.drawRoundedRect(rect, r, r)
        if not self._text:
            return
        pad = max(4, min(rect.height(), rect.width()) * .08)
        inner = rect.adjusted(pad * 1.5, pad, -pad * 1.5, -pad)
        flags = Qt.AlignCenter | Qt.TextWordWrap
        p.setFont(fit_font(self._text, inner, flags, self.biggest))
        if self.outline:
            d = max(1.5, p.font().pixelSize() / 22)
            p.setPen(QColor(0, 0, 0, 170))
            for dx, dy in ((-d, 0), (d, 0), (0, -d), (0, d), (d, d), (-d, d), (d, -d), (-d, -d), (d, 2 * d)):
                p.drawText(inner.translated(dx, dy), flags, self._text)
        p.setPen(self.color)
        p.drawText(inner, flags, self._text)


class PictureView(QWidget):
    """A picture, animation or video, scaled to the space with its proportions kept.

    A video plays once with sound.  A click pauses it, continues it or plays it again.
    """

    def __init__(self, panel=None, parent=None):
        super().__init__(parent)
        self.panel = QColor(panel) if panel else None
        self._pix, self._movie, self._emoji = QPixmap(), None, ""
        self._scaled: QPixmap | None = None
        self._player = None          # made when the first video is shown
        self._is_video = False
        self.muted = False
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)

    def show_picture(self, path: Path | None, emoji: str = "") -> None:
        if self._movie:
            self._movie.stop()
        if self._player:
            self._player.stop()
            self._player.setSource(QUrl())
        self._movie, self._pix, self._scaled, self._emoji = None, QPixmap(), None, emoji
        self._is_video = path is not None and is_video(path)
        self.setCursor(Qt.PointingHandCursor if self._is_video else Qt.ArrowCursor)
        if self._is_video:
            self._play_video(path)
        elif path:
            if path.suffix.lower() in (".gif", ".webp"):
                movie = QMovie(str(path), parent=self)
                if movie.isValid() and movie.frameCount() != 1:
                    self._movie = movie
                    movie.frameChanged.connect(lambda _: self.update())
                    movie.start()
            if not self._movie:
                self._pix = QPixmap.fromImage(load_image(path))
                if self._pix.isNull():
                    self._emoji = tr("This picture could not be opened:\n{name}", name=path.name)
        self.update()

    def _play_video(self, path: Path) -> None:
        self._emoji = tr("Loading the video…")
        if QMediaPlayer is None:
            self._emoji = tr("Videos cannot be played here:\nthe package PySide6-Addons is missing.")
            return
        if self._player is None:
            self._player = QMediaPlayer(self)
            self._audio = QAudioOutput(self)
            self._sink = QVideoSink(self)
            self._player.setAudioOutput(self._audio)
            self._player.setVideoSink(self._sink)
            self._sink.videoFrameChanged.connect(self._video_frame)
            self._player.errorOccurred.connect(self._video_error)
            self._player.playbackStateChanged.connect(lambda _: self.update())
        self._audio.setMuted(self.muted)
        self._player.setSource(QUrl.fromLocalFile(str(path)))
        self._player.play()

    def _video_frame(self, frame) -> None:
        # The empty frame at the end is ignored, so that the last picture stays.
        if self._is_video and frame.isValid():
            image = frame.toImage()
            if not image.isNull():
                self._pix, self._scaled = QPixmap.fromImage(image), None
                self.update()

    def _video_error(self, *_) -> None:
        if self._is_video:
            self._pix = QPixmap()
            self._emoji = tr("This video could not be played.")
            self.update()

    def set_muted(self, muted: bool) -> None:
        self.muted = muted
        if self._player:
            self._audio.setMuted(muted)

    def _playing(self) -> bool:
        return self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    def mousePressEvent(self, _):
        if self._is_video and self._player:
            self._player.pause() if self._playing() else self._player.play()

    def resizeEvent(self, _):
        self._scaled = None

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        if self.panel:
            p.setPen(QPen(QColor(0, 0, 0, 60), 2))
            p.setBrush(self.panel)
            p.drawRoundedRect(rect, 18, 18)
            rect.adjust(14, 14, -14, -14)
        pix = self._movie.currentPixmap() if self._movie else self._pix
        if pix.isNull():
            if self._emoji and not self._movie:
                flags = Qt.AlignCenter | Qt.TextWordWrap
                p.setFont(fit_font(self._emoji, rect, flags))
                p.setPen(QColor("#888"))
                p.drawText(rect, flags, self._emoji)
            return
        size = pix.size().scaled(rect.size().toSize(), Qt.KeepAspectRatio)
        if self._movie or self._is_video:   # frames change quickly, so scale while drawing
            target = QRectF(0, 0, size.width(), size.height())
            target.moveCenter(rect.center())
            p.drawPixmap(target, pix, QRectF(pix.rect()))
            if self._is_video and not self._playing():
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, 120))
                p.drawEllipse(target.center(), 60, 60)
                p.setBrush(QColor("white"))
                draw_play_sign(p, QRectF(target.center().x() - 60, target.center().y() - 60, 120, 120))
            return
        ratio = self.devicePixelRatioF()
        if self._scaled is None:
            self._scaled = pix.scaled(size * ratio, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self._scaled.setDevicePixelRatio(ratio)
        s = self._scaled.deviceIndependentSize()
        p.drawPixmap(int(rect.center().x() - s.width() / 2), int(rect.center().y() - s.height() / 2), self._scaled)


class Recording(QObject):
    """Plays the teacher's sound files."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._player = None
        self.muted = False

    def play(self, path: Path | None) -> None:
        if path is None or QMediaPlayer is None:
            return
        if self._player is None:
            self._player, self._audio = QMediaPlayer(self), QAudioOutput(self)
            self._player.setAudioOutput(self._audio)
        self._audio.setMuted(self.muted)
        self._player.stop()
        self._player.setSource(QUrl())      # so that the same file starts again
        self._player.setSource(QUrl.fromLocalFile(str(path)))
        self._player.play()

    def stop(self) -> None:
        """Also lets go of the file, so that Windows can move or delete it."""
        if self._player:
            self._player.stop()
            self._player.setSource(QUrl())

    def set_muted(self, muted: bool) -> None:
        self.muted = muted
        if self._player:
            self._audio.setMuted(muted)


class ChoiceButton(QAbstractButton):
    """One answer of a multiple choice question."""
    COLOURS = {"right": "#2a9d4a", "wrong": "#d62839"}

    def __init__(self, letter: str, text: str, right: bool, theme: Theme, parent=None):
        super().__init__(parent)
        self.setText(text)
        self.setAccessibleName(f"{letter} {text}")
        self.letter, self.right, self.theme, self.state = letter, right, theme, ""
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)          # the space bar shows the answer

    def sizeHint(self):
        return QSize(200, 50)

    def mark(self, state: str) -> None:
        """'right', 'wrong', or 'out' for one that a hint took away."""
        self.state = state
        self.setEnabled(not state)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(.25 if self.state == "out" else 1)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        r = min(rect.height() / 4, 18)
        colour = self.COLOURS.get(self.state)
        p.setPen(QPen(QColor(0, 0, 0, 60), 2))
        p.setBrush(QColor(colour) if colour else self.theme.panel)
        p.drawRoundedRect(rect, r, r)
        head = QRectF(rect.x(), rect.y(), min(rect.height(), rect.width() * .2), rect.height())
        p.setBrush(QColor(colour).darker(125) if colour else self.theme.tile2)
        p.drawRoundedRect(head, r, r)
        sign = {"right": "✓", "wrong": "✗"}.get(self.state, self.letter)
        p.setPen(QColor("white") if colour else self.theme.tile_text)
        p.setFont(fit_font(sign, head, Qt.AlignCenter, head.height() * .6))
        p.drawText(head, Qt.AlignCenter, sign)
        pad = rect.height() * .1
        inner = rect.adjusted(head.width() + pad, pad, -pad, -pad)
        flags = Qt.AlignVCenter | Qt.AlignLeft | Qt.TextWordWrap
        p.setPen(QColor("white") if colour else self.theme.panel_text)
        p.setFont(fit_font(self.text(), inner, flags, 60))
        p.drawText(inner, flags, self.text())


class TileButton(QAbstractButton):
    """A button on the board.  With an image, the image is the button.

    The label is written on top, unless the image replaces the label.
    """

    def __init__(self, label: str, theme: Theme, image: Path | None = None, show_label=True,
                 square=False, parent=None):
        super().__init__(parent)
        self.setText(label)
        self.setAccessibleName(label)
        self.theme, self.square, self.show_label = theme, square, show_label
        self.image, self._movie = thumbnail(image, 400, 400), None
        if image and image.suffix.lower() in (".gif", ".webp"):
            movie = QMovie(str(image), parent=self)
            if movie.isValid() and movie.frameCount() != 1:
                self._movie = movie
                movie.frameChanged.connect(lambda _: self.update())
                movie.start()
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.setMinimumSize(24, 24)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)

    def sizeHint(self):
        return QSize(120, 80)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        if not self.isEnabled():
            if self.square:
                p.fillRect(self.rect().adjusted(1, 1, -1, -1), QColor(0, 0, 0, 70))
            return
        margin = 1 if self.square else min(self.width(), self.height()) * .06
        rect = QRectF(self.rect()).adjusted(margin, margin, -margin, -margin)
        active = self.underMouse() or self.hasFocus()
        if self.isDown():
            rect.adjust(3, 3, -3, -3)
        image = self._movie.currentPixmap() if self._movie else self.image
        has_image = not image.isNull()
        if has_image:
            if active and not self.isDown():
                rect.adjust(-margin, -margin, margin, margin)
            size = image.size().scaled(rect.size().toSize(), Qt.KeepAspectRatio)
            box = QRectF(0, 0, size.width(), size.height())
            box.moveCenter(rect.center())
            p.drawPixmap(box, image, QRectF(image.rect()))
            if not self.show_label:
                return
            rect = box
        else:
            grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            grad.setColorAt(0, self.theme.tile1.lighter(115 if active else 100))
            grad.setColorAt(1, self.theme.tile2.lighter(115 if active else 100))
            r = 3 if self.square else min(rect.height(), rect.width()) * .22
            path = QPainterPath()
            path.addRoundedRect(rect, r, r)
            p.setPen(QPen(QColor(255, 255, 255, 230 if active else 110), 4 if active else 2))
            p.setBrush(grad)
            p.drawPath(path)
        inner = rect.adjusted(rect.width() * .12, rect.height() * .12, -rect.width() * .12, -rect.height() * .12)
        p.setFont(fit_font(self.text(), inner, Qt.AlignCenter | Qt.TextWordWrap, rect.height() * .62))
        if has_image:
            p.setPen(QColor(0, 0, 0, 190))
            d = max(1.5, p.font().pixelSize() / 18)
            for dx, dy in ((-d, 0), (d, 0), (0, -d), (0, d), (d, d), (-d, -d)):
                p.drawText(inner.translated(dx, dy), Qt.AlignCenter, self.text())
            p.setPen(QColor("white"))
        else:
            p.setPen(self.theme.tile_text)
        p.drawText(inner, Qt.AlignCenter | Qt.TextWordWrap, self.text())
