"""Record a voice with the microphone, and keep it as a WAV file."""

from __future__ import annotations

import array
import shutil
import sys
import tempfile
import wave
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QVBoxLayout)

from .i18n import tr
from .widgets import Recording

try:
    from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSource, QMediaDevices
except ImportError:         # a computer without sound support
    QMediaDevices = None

RATE = 44100
MAX_SECONDS = 120
QUIET = 0.01                # below this, nobody spoke

READY = "Click Record and speak."
NO_MICROPHONE = "No microphone was found. Plug one in, and open this window again."
NOTHING_HEARD = ("Nothing was heard. Check that the microphone is switched on, and that this computer allows apps to "
                 "use it.")


def to_mono(data: bytes, kind: str, channels: int) -> array.array:
    """Whole frames of sound, as 16-bit samples with one channel.  kind is 'u8', 'i16', 'i32' or 'float'."""
    code, scale, middle = {"u8": ("B", 256, 128), "i16": ("h", 1, 0), "i32": ("i", 1 / 65536, 0),
                           "float": ("f", 32767, 0)}[kind]
    values = array.array(code, data)
    if kind == "i16" and channels == 1:
        return values
    return array.array("h", (
        max(-32768, min(32767, int((sum(values[i:i + channels]) / channels - middle) * scale)))
        for i in range(0, len(values) - channels + 1, channels)))


def write_wav(samples: array.array, rate: int, target: Path) -> None:
    if sys.byteorder == "big":
        samples = array.array("h", samples)
        samples.byteswap()
    with wave.open(str(target), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.tobytes())


class RecordDialog(QDialog):
    """One big button to record, one to listen, and Save.  After Save, 'file' is the recording.

    The file is temporary: copy it, then call clean_up().
    """

    def __init__(self, what: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Record"))
        self.setMinimumWidth(440)
        self._dir = Path(tempfile.mkdtemp(prefix="gamemaker-"))
        self.file: Path | None = None
        self.samples, self.rate, self.loudest = array.array("h"), RATE, 0.0
        self._source = self._stream = None
        self._rest = b""
        self._takes = 0
        self.player = Recording(self)

        layout = QVBoxLayout(self)
        title = QLabel(what)
        title.setObjectName("h2")
        title.setWordWrap(True)
        layout.addWidget(title)
        self.microphones = QComboBox()
        self.devices = list(QMediaDevices.audioInputs()) if QMediaDevices else []
        default = QMediaDevices.defaultAudioInput() if QMediaDevices else None
        for i, device in enumerate(self.devices):
            self.microphones.addItem(device.description())
            if device == default:
                self.microphones.setCurrentIndex(i)
        self.microphones.setAccessibleName(tr("Microphone"))
        self.microphones.setVisible(len(self.devices) > 1)
        layout.addWidget(self.microphones)
        self.level = QProgressBar()
        self.level.setRange(0, 100)
        self.level.setTextVisible(False)
        self.level.setAccessibleName(tr("How loud it is"))
        layout.addWidget(self.level)
        self.info = QLabel(tr(READY if self.devices else NO_MICROPHONE))
        self.info.setObjectName("hint")
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        row = QHBoxLayout()
        self.record_button, self.listen_button = QPushButton(tr("● Record")), QPushButton(tr("▶ Listen"))
        self.record_button.setProperty("kind", "primary")
        self.record_button.setEnabled(bool(self.devices))
        self.record_button.clicked.connect(self.toggle)
        self.listen_button.clicked.connect(lambda: self.player.play(self.file))
        for b in (self.record_button, self.listen_button):
            b.setAutoDefault(False)
            b.setMinimumHeight(48)
            row.addWidget(b, 1)
        layout.addLayout(row)
        box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        self.save_button = box.button(QDialogButtonBox.Save)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        layout.addWidget(box)
        self.listen_button.setEnabled(False)
        self.save_button.setEnabled(False)
        self.record_button.setFocus()
        self._limit = QTimer(self, singleShot=True, interval=MAX_SECONDS * 1000)
        self._limit.timeout.connect(self.stop)

    # -- recording
    @property
    def recording(self) -> bool:
        return self._source is not None

    def toggle(self) -> None:
        self.stop() if self.recording else self.start()

    def start(self) -> None:
        self.player.stop()
        device = self.devices[self.microphones.currentIndex()]
        wanted = QAudioFormat()
        wanted.setSampleRate(RATE)
        wanted.setChannelCount(1)
        wanted.setSampleFormat(QAudioFormat.Int16)
        kinds = {QAudioFormat.UInt8: "u8", QAudioFormat.Int16: "i16", QAudioFormat.Int32: "i32",
                 QAudioFormat.Float: "float"}
        # Some computers cannot convert the sound, so the microphone's own format comes second.
        for chosen in (wanted, device.preferredFormat()):
            if chosen.sampleFormat() not in kinds or not device.isFormatSupported(chosen):
                continue
            source = QAudioSource(device, chosen, self)
            stream = source.start()
            if stream is not None and source.error() == QAudio.NoError:
                break
            source.deleteLater()
        else:
            self.info.setText(tr("The microphone could not be started. Another program may be using it."))
            return
        self._begin(chosen.sampleRate(), kinds[chosen.sampleFormat()], chosen.channelCount())
        self._source, self._stream = source, stream
        stream.readyRead.connect(self._read)
        self._limit.start()
        self.info.setText(tr("Wait a moment for the microphone…"))
        self.record_button.setText(tr("■ Stop"))
        self.microphones.setEnabled(False)

    def _begin(self, rate: int, kind: str, channels: int) -> None:
        self.file, self.rate, self._kind, self._channels = None, rate, kind, channels
        self.samples, self.loudest, self._rest = array.array("h"), 0.0, b""
        self.listen_button.setEnabled(False)
        self.save_button.setEnabled(False)

    def _read(self) -> None:
        if self._stream is not None:
            self._receive(bytes(self._stream.readAll()))

    def _receive(self, data: bytes) -> None:
        data = self._rest + data
        frame = {"u8": 1, "i16": 2, "i32": 4, "float": 4}[self._kind] * self._channels
        whole = len(data) - len(data) % frame
        self._rest = data[whole:]
        new = to_mono(data[:whole], self._kind, self._channels)
        if not new:
            return
        self.samples.extend(new)
        peak = max(max(new), -min(new)) / 32768
        self.loudest = max(self.loudest, peak)
        self.level.setValue(round(100 * peak ** .5))        # quiet speech should be visible too
        self.info.setText(tr("Speak now. {n} s", n=len(self.samples) // self.rate))

    def stop(self) -> None:
        if not self.recording:
            return
        self._read()
        self._limit.stop()
        source, self._source, self._stream = self._source, None, None
        source.stop()
        source.deleteLater()
        self.record_button.setText(tr("● Record again"))
        self.microphones.setEnabled(True)
        self._finish()

    def _finish(self) -> None:
        self.level.setValue(0)
        if self.loudest < QUIET:
            self.info.setText(tr(NOTHING_HEARD))
            return
        self._takes += 1
        target = self._dir / f"take{self._takes}.wav"       # Windows may still hold the earlier one
        try:
            write_wav(self.samples, self.rate, target)
        except OSError as err:
            self.info.setText(tr("The recording could not be saved: {error}", error=err))
            return
        self.file = target
        self.info.setText(tr("{n} seconds. Listen to it, save it, or record again.",
                             n=f"{len(self.samples) / self.rate:.1f}"))
        self.listen_button.setEnabled(True)
        self.save_button.setEnabled(True)

    # -- closing
    def done(self, result: int) -> None:
        if result == QDialog.Rejected and self.recording:
            self._limit.stop()
            self._source.stop()
            self._source = self._stream = None
        self.player.stop()
        super().done(result)

    def clean_up(self) -> None:
        shutil.rmtree(self._dir, ignore_errors=True)
