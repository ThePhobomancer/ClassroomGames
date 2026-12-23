import array
import wave

import pytest

pytest.importorskip("PySide6.QtMultimedia")

from gamemaker import editor
from gamemaker.library import GameFolder
from gamemaker.recorder import NO_MICROPHONE, NOTHING_HEARD, RecordDialog, to_mono


@pytest.mark.parametrize("kind, channels, values, expected", [
    ("i16", 1, array.array("h", [1, -2]), [1, -2]),
    ("i16", 2, array.array("h", [100, 300, -4, -8]), [200, -6]),
    ("float", 2, array.array("f", [1, 1, 9, 9, -.5, -.5]), [32767, 32767, -16383]),
    ("u8", 1, array.array("B", [128, 0, 255]), [0, -32768, 32512]),
    ("i32", 1, array.array("i", [65536, -2**31]), [1, -32768]),
])
def test_formats(kind, channels, values, expected):
    assert list(to_mono(values.tobytes(), kind, channels)) == expected


def speak(dialog, loud=8000):
    dialog._begin(8000, "i16", 2)
    data = array.array("h", [loud, loud, -loud, -loud] * 4000).tobytes()
    dialog._receive(data[:1001])            # chunks need not end at a whole frame
    dialog._receive(data[1001:])
    dialog._finish()


def test_recording_is_a_wav(app):
    dialog = RecordDialog("cat")
    speak(dialog, 0)
    assert dialog.file is None and dialog.info.text() == NOTHING_HEARD and not dialog.save_button.isEnabled()
    speak(dialog)
    assert dialog.save_button.isEnabled()
    with wave.open(str(dialog.file)) as w:
        assert (w.getnchannels(), w.getframerate(), w.getnframes()) == (1, 8000, 8000)
    dialog.clean_up()
    assert not dialog.file.exists()


def test_without_a_microphone(app, monkeypatch):
    monkeypatch.setattr("gamemaker.recorder.QMediaDevices", None)
    dialog = RecordDialog("cat")
    assert dialog.info.text() == NO_MICROPHONE and not dialog.record_button.isEnabled()
    dialog.clean_up()


@pytest.mark.parametrize("save", [True, False])
def test_record_in_the_editor(app, make_game, monkeypatch, save):
    folder = make_game({"Questions/What is it": ["cat.png"]})
    screen = editor.EditorScreen(folder)

    def use(dialog):
        speak(dialog)
        return save
    monkeypatch.setattr(RecordDialog, "exec", use)
    screen._record_sound("cat", lambda f: folder.set_sound(folder.path / "Questions/What is it", "cat", f))
    sound = GameFolder(folder.path).questions()[0].pictures[0].sound
    assert (sound.name if sound else None) == ("cat.wav" if save else None)
