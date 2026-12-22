"""Start of the program."""

from __future__ import annotations

import os
import shutil
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QStandardPaths, Qt, QTimer, QTranslator
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QStackedWidget

from . import APP_NAME
from .i18n import language, set_language, tr
from .editor import EditorScreen, HomeScreen
from .library import GameFolder, Library
from .play import PlayScreen
from .sound import Sounds

STYLE = """
* { font-size: 14px; }
QWidget { color: #1c2733; }
QMainWindow, QDialog, QScrollArea, QScrollArea > QWidget > QWidget { background: #f3f6fa; }
#h1 { font-size: 26px; font-weight: bold; }
#h2 { font-size: 17px; font-weight: bold; }
#hint { color: #5a6775; }
#notice { background: #fff3cd; border: 1px solid #e6cf7a; border-radius: 8px; padding: 8px; color: #5b4500; }
#card { background: white; border: 1px solid #d5dde6; border-radius: 12px; }
QPushButton, QToolButton { background: white; border: 1px solid #b9c5d1; border-radius: 8px; padding: 8px 14px; }
QToolButton { padding: 6px 10px; }
#card #remove { padding: 0; }
QToolButton::menu-indicator { image: none; }
QPushButton:hover, QToolButton:hover { border-color: #1d6fd1; }
QPushButton:focus, QToolButton:focus { border: 2px solid #1d6fd1; }
QPushButton:disabled, QToolButton:disabled { color: #9aa7b5; background: #f1f4f7; }
QPushButton[kind="primary"] { background: #1d6fd1; color: white; border-color: #1d6fd1; font-weight: bold; }
QPushButton[kind="primary"]:hover { background: #155bb0; }
QPushButton[kind="primary"]:disabled { background: #a9b8c9; border-color: #a9b8c9; }
QPushButton[kind="choice"] { padding: 12px 18px; font-weight: bold; }
QPushButton[kind="choice"]:checked { background: #d8e8fb; border: 2px solid #1d6fd1; }
QPushButton[kind="link"] { background: transparent; border: none; color: #1d6fd1; padding: 2px; }
QLineEdit { background: white; border: 1px solid #b9c5d1; border-radius: 6px; padding: 5px; }
QListWidget { background: white; border: 1px solid #d5dde6; border-radius: 8px; }
QListWidget::item { padding: 5px; }
QListWidget::item:selected { background: #d8e8fb; color: #1c2733; }
QTabWidget::pane { border-top: 1px solid #d5dde6; }
QTabBar::tab { padding: 9px 18px; }
QTabBar::tab:selected { font-weight: bold; border-bottom: 3px solid #1d6fd1; }
QScrollBar:vertical { background: #e6ebf1; width: 12px; border-radius: 6px; }
QScrollBar:horizontal { background: #e6ebf1; height: 12px; border-radius: 6px; }
QScrollBar::handle { background: #a9b8c9; border-radius: 6px; min-height: 30px; min-width: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QGroupBox { font-weight: bold; background: white; border: 1px solid #d5dde6; border-radius: 12px;
            margin-top: 26px; padding: 12px; }
QGroupBox::title { subcontrol-origin: margin; left: 6px; top: 2px; }
"""


def light_palette() -> QPalette:
    """The same light colours everywhere, also on a computer in dark mode."""
    p = QPalette()
    for role, colour in ((QPalette.Window, "#f3f6fa"), (QPalette.WindowText, "#1c2733"), (QPalette.Base, "#ffffff"),
                         (QPalette.AlternateBase, "#eef2f7"), (QPalette.Text, "#1c2733"),
                         (QPalette.Button, "#ffffff"), (QPalette.ButtonText, "#1c2733"),
                         (QPalette.ToolTipBase, "#ffffff"), (QPalette.ToolTipText, "#1c2733"),
                         (QPalette.PlaceholderText, "#7b8794"), (QPalette.Highlight, "#1d6fd1"),
                         (QPalette.HighlightedText, "#ffffff")):
        p.setColor(role, QColor(colour))
    return p


def icon() -> QIcon:
    pix = QPixmap(128, 128)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    for i, colour in enumerate(("#ff6b5e", "#ffb703", "#2a9d4a", "#1d6fd1")):
        p.setBrush(QColor(colour))
        p.drawRoundedRect(6 + (i % 2) * 60, 6 + (i // 2) * 60, 54, 54, 14, 14)
    p.end()
    return QIcon(pix)


def samples_folder() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "samples"


def open_library() -> Library:
    home = os.environ.get("GAMEMAKER_HOME")   # used by the tests
    if home:
        library = Library(Path(home) / "games", Path(home) / "config.json")
    else:
        documents = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or str(Path.home())
        config = QStandardPaths.writableLocation(QStandardPaths.AppConfigLocation)
        library = Library(Path(documents) / "Classroom Games", Path(config) / "config.json")
    if library.first_run:
        library.root.mkdir(parents=True, exist_ok=True)
        if samples_folder().is_dir():
            for sample in sorted(samples_folder().iterdir()):
                if sample.is_dir() and not (library.root / sample.name).exists():
                    shutil.copytree(sample, library.root / sample.name)
        library.save()
    return library


class MainWindow(QMainWindow):
    def __init__(self, library: Library):
        super().__init__()
        self.setWindowTitle(tr(APP_NAME))
        self.setMinimumSize(900, 600)
        self.resize(1200, 780)
        self.library, self.sounds = library, Sounds()
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        self.home = self._make_home()
        self.stack.addWidget(self.home)

    def _make_home(self) -> HomeScreen:
        home = HomeScreen(self.library)
        home.play.connect(self.play)
        home.edit.connect(self.edit)
        # Later, because the list with languages is part of the screen that is replaced.
        home.language_chosen.connect(lambda code: QTimer.singleShot(0, lambda: self.choose_language(code)))
        return home

    def choose_language(self, code: str) -> None:
        if code == language():
            return
        use_language(code)
        self.library.language = code
        try:
            self.library.save()
        except OSError:
            pass                        # the choice holds until the app is closed
        self.setWindowTitle(tr(APP_NAME))
        old, self.home = self.home, self._make_home()
        self.stack.addWidget(self.home)
        self.stack.setCurrentWidget(self.home)
        self.stack.removeWidget(old)
        old.deleteLater()

    def _swap(self, screen) -> None:
        old = self.stack.currentWidget()
        if screen is not self.home:
            self.stack.addWidget(screen)
        self.stack.setCurrentWidget(screen)
        if old is not self.home:
            self.stack.removeWidget(old)
            old.deleteLater()

    def go_home(self) -> None:
        self.home.refresh()
        self._swap(self.home)

    def edit(self, game: GameFolder) -> None:
        screen = EditorScreen(GameFolder(game.path))
        screen.closed.connect(self.go_home)
        screen.play.connect(lambda g: self.play(g, back_to_editor=True))
        self._swap(screen)

    def play(self, game: GameFolder, back_to_editor: bool = False) -> None:
        was_full = self.isFullScreen()
        screen = PlayScreen(GameFolder(game.path), self.sounds, self.library)

        def leave():
            if self.isFullScreen() and not was_full:
                self.showNormal()
            self.edit(game) if back_to_editor else self.go_home()
        screen.closed.connect(leave)
        self._swap(screen)

    def closeEvent(self, event):
        self.sounds.close()
        super().closeEvent(event)


def use_system_libraries() -> None:
    """Sound players and other programs started from here need their own libraries, not those of the packed program."""
    if sys.platform.startswith("linux") and getattr(sys, "frozen", False):
        before = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
        os.environ.pop("LD_LIBRARY_PATH", None)
        if before:
            os.environ["LD_LIBRARY_PATH"] = before


def add_korean_font() -> None:
    """Windows and most Linux systems can write Korean.  Where nothing can, use the font of the app."""
    if not QFontDatabase.families(QFontDatabase.Korean):
        font = QFontDatabase.addApplicationFont(str(Path(__file__).resolve().parent / "fonts" / "NanumGothicBold.ttf"))
        usual = QFont().family()
        QFont.insertSubstitutions(usual, [usual, *QFontDatabase.applicationFontFamilies(font)])


_qt_texts = QTranslator()


def use_language(code: str) -> None:
    """For the app, and for buttons such as Save and Cancel that come from Qt."""
    set_language(code)
    QApplication.removeTranslator(_qt_texts)
    if _qt_texts.load(f"qtbase_{code}", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        QApplication.installTranslator(_qt_texts)


def main() -> int:
    use_system_libraries()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    add_korean_font()
    app.setPalette(light_palette())
    app.setStyleSheet(STYLE)
    app.setWindowIcon(icon())

    def report(kind, value, trace):
        traceback.print_exception(kind, value, trace)
        QMessageBox.critical(None, tr("Something went wrong"), tr("{error}\n\nYour games and pictures are safe.", error=value))
    sys.excepthook = report

    try:
        library = open_library()
    except OSError as err:
        QMessageBox.critical(None, APP_NAME, tr("The games folder could not be made:\n{error}", error=err))
        return 1
    use_language(library.language)
    window = MainWindow(library)
    window.show()
    return app.exec()
