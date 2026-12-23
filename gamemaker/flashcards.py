"""Flashcards and worksheets as a PDF file, ready to print."""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QMarginsF, QRectF, Qt
from PySide6.QtGui import QColor, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen

from .i18n import tr
from .library import Picture, QuestionFolder, is_image
from .widgets import fit_font, load_image

CARD_STYLES = {"word": "Cards: picture and word on the same side",
          "two_sided": "Cards: picture in front, word on the back",
          "worksheet": "Worksheet: picture with a line to write on"}
GRIDS = {2: (1, 2), 4: (2, 2), 6: (2, 3), 9: (3, 3), 12: (3, 4)}      # columns, rows
PAPERS = {"A4": QPageSize.A4, "Letter": QPageSize.Letter}


def printable(questions: list[QuestionFolder]) -> list[tuple[QuestionFolder, Picture]]:
    """Every picture of these questions.  Videos cannot be printed."""
    return [(q, p) for q in questions for p in q.pictures if p.path and is_image(p.path)]


def make_pdf(cards: list[tuple[QuestionFolder, Picture]], target: Path, style: str = "word", per_page: int = 4,
             paper: str = "A4") -> int:
    """Write the file and return the number of pages."""
    writer = QPdfWriter(str(target))
    writer.setResolution(150)
    writer.setTitle(tr("Flashcards"))
    writer.setPageLayout(QPageLayout(QPageSize(PAPERS[paper]), QPageLayout.Portrait, QMarginsF(10, 10, 10, 10),
                                     QPageLayout.Millimeter))
    painter = QPainter()
    if not painter.begin(writer):
        raise OSError(tr("The file could not be written. Is it open in another program?\n{file}", file=target))
    try:
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        columns, rows = GRIDS[per_page]
        area = QRectF(0, 0, writer.width(), writer.height())
        pages = 0
        for start in range(0, len(cards), per_page):
            page = cards[start:start + per_page]
            for side in ("front", "back") if style == "two_sided" else ("front",):
                if pages:
                    writer.newPage()
                pages += 1
                for i, (question, picture) in enumerate(page):
                    column, row = i % columns, i // columns
                    if side == "back":
                        column = columns - 1 - column     # behind its picture when the paper is turned over
                    w, h = area.width() / columns, area.height() / rows
                    box = QRectF(column * w, row * h, w, h)
                    painter.setPen(QPen(QColor("#999"), 1, Qt.DashLine))
                    painter.setBrush(Qt.NoBrush)
                    painter.drawRect(box)
                    pad = min(w, h) * .06
                    _card(painter, box.adjusted(pad, pad, -pad, -pad), question, picture, style, side)
        return pages
    finally:
        painter.end()


def _text(p: QPainter, rect: QRectF, text: str, biggest: float) -> None:
    flags = Qt.AlignCenter | Qt.TextWordWrap
    p.setPen(QColor("black"))
    p.setFont(fit_font(text, rect, flags, biggest))
    p.drawText(rect, flags, text)


def _card(p: QPainter, box: QRectF, question: QuestionFolder, picture: Picture, style: str, side: str) -> None:
    if side == "back":
        return _text(p, box, picture.answer, box.height() * .3)
    top = bottom = 0.0
    if style == "worksheet":
        top, bottom = box.height() * .14, box.height() * .2
        _text(p, QRectF(box.x(), box.y(), box.width(), top), question.text, top * .6)
        line = QRectF(box.x(), box.bottom() - bottom, box.width(), bottom)
        before, _, after = _gap(question.sentence)
        _writing_line(p, line, before, after)
    elif style == "word" and picture.answer:
        bottom = box.height() * .2
        _text(p, QRectF(box.x(), box.bottom() - bottom, box.width(), bottom), picture.answer, bottom * .75)
    space = box.adjusted(0, top, 0, -bottom)
    space.adjust(0, space.height() * .03, 0, -space.height() * .03)
    image = load_image(picture.path, 1000)
    if image.isNull():
        return _text(p, space, tr("{name} could not be opened", name=picture.path.name), 30)
    size = image.size().scaled(space.size().toSize(), Qt.KeepAspectRatio)
    target = QRectF(0, 0, size.width(), size.height())
    target.moveCenter(space.center())
    p.drawImage(target, image)


def _gap(sentence: str) -> tuple[str, str, str]:
    m = re.search(r"_{2,}", sentence)
    return (sentence[:m.start()].strip(), m[0], sentence[m.end():].strip()) if m else (sentence.strip(), "", "")


def _writing_line(p: QPainter, rect: QRectF, before: str, after: str) -> None:
    """The practice sentence with room to write; just a line when there is no sentence."""
    text_width = rect.width() * .55
    font = fit_font(f"{before} {after}", QRectF(0, 0, text_width, rect.height() * .45), Qt.AlignLeft | Qt.TextSingleLine)
    p.setFont(font)
    p.setPen(QPen(QColor("black"), 2))
    metrics, base = p.fontMetrics(), rect.bottom() - rect.height() * .25
    space = metrics.horizontalAdvance(" ")
    x1 = rect.left() + (metrics.horizontalAdvance(before) + space if before else 0)
    x2 = rect.right() - (metrics.horizontalAdvance(after) + space if after else 0)
    p.drawText(int(rect.left()), int(base), before)
    p.drawLine(int(x1), int(base), int(x2), int(base))
    p.drawText(int(x2 + space), int(base), after)
