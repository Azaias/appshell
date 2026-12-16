import json
import logging
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import appshell
from appshell.core import Clock, paths
from appshell.core._atomic_file import write_text_atomic
from appshell.core.event import Event, EventCategory, KeyPressEvent, MouseButtonPressEvent, WindowCloseEvent, on
from appshell.core.input import Key, Mod, MouseButton
from appshell.platform import HeadlessWindow
from appshell.storage import Settings


# ---------- Events ---------- #
def test_event_categories_and_modifiers():
    press = KeyPressEvent(Key.S, Mod.CTRL | Mod.SHIFT)
    assert press.ctrl and press.shift and not press.alt
    assert press.category & EventCategory.KEYBOARD and press.category & EventCategory.INPUT
    assert not press.category & EventCategory.MOUSE
    click = MouseButtonPressEvent(1, 2, MouseButton.LEFT)
    assert click.category & EventCategory.MOUSE_BUTTON and (click.x, click.y) == (1, 2)
    assert WindowCloseEvent().category & EventCategory.WINDOW
    assert Key(99999) is Key.UNKNOWN            # a key this version has no name for
    assert not press.handled


def test_custom_events_are_plain_dataclasses(make_app):
    @dataclass(slots=True, eq=False)
    class ScoreChanged(Event):
        score: int = 0

    seen = []

    class Hud(appshell.Layer):
        @on(ScoreChanged)
        def changed(self, event):
            seen.append(event.score)
            return True

    app = make_app()
    app.push_layer(Hud)
    assert ScoreChanged(3).category == EventCategory.CUSTOM
    assert app.raise_event(ScoreChanged(7)) is True and seen == [7]


# ---------- Specs ---------- #
def test_spec_round_trip():
    spec = appshell.ApplicationSpec(name="Notes", fps_limit=60)
    spec.window.width = 900
    spec.window.clear_color = (0.1, 0.2, 0.3, 1.0)
    spec.ui.theme = "light"
    spec.ui.fonts.size = 18.0
    spec.window_class = HeadlessWindow       # classes are left out of the data
    data = json.loads(json.dumps(spec.to_dict()))
    assert "window_class" not in data
    back = appshell.ApplicationSpec.from_dict({**data, "from_a_newer_version": 1})
    assert back.name == "Notes" and back.fps_limit == 60
    assert back.window.width == 900 and back.window.clear_color == (0.1, 0.2, 0.3, 1.0)
    assert back.ui.theme == "light" and back.ui.fonts.size == 18.0
    assert back.ui.fonts.icon_range == (0xE005, 0xF8FF)
    assert back.window.graphics.glsl_version == "#version 330"


# ---------- Settings ---------- #
@dataclass
class NotesSettings(Settings):
    theme: str = "dark"
    recent: list[str] = field(default_factory=list)
    scale: float = 0.0


def test_settings_round_trip(tmp_path):
    settings = NotesSettings.load("Notes")
    assert not (tmp_path / "home").exists()
    assert settings.theme == "dark" and settings.recent == []
    settings.theme = "light"
    settings.recent.append("a.txt")
    assert settings.save() is True
    path = paths.user_dir("Notes") / "settings.json"
    assert path.is_relative_to(tmp_path) and json.loads(path.read_text())["theme"] == "light"
    again = NotesSettings.load("Notes")
    assert again.theme == "light" and again.recent == ["a.txt"] and again == settings


def test_settings_loading_is_forgiving(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"theme": "light", "removed_field": 1}')
    settings = NotesSettings.load(path=path)
    assert settings.theme == "light" and settings.scale == 0.0      # unknown key ignored, missing one defaulted
    assert settings.save()
    assert json.loads(path.read_text()) == {"theme": "light", "recent": [], "scale": 0.0}
    path.write_text("{ not json")
    assert NotesSettings.load(path=path).theme == "dark"            # unreadable: defaults, no exception
    assert NotesSettings.load(path=tmp_path / "missing.json").save() is True


def test_failed_settings_save_preserves_original(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    original = b'{"theme":"light"}'
    path.write_bytes(original)
    settings = NotesSettings.load(path=path)
    settings.theme = "dark"

    def fail_replace(source, destination):
        assert Path(source).parent == path.parent and destination == path
        raise PermissionError("destination in use")

    monkeypatch.setattr("os.replace", fail_replace)
    assert settings.save() is False
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


def test_atomic_text_uses_utf8_and_lf(tmp_path):
    path = tmp_path / "deep" / "data.txt"
    write_text_atomic(path, "café\nsecond line\n")
    assert path.read_bytes() == b"caf\xc3\xa9\nsecond line\n"
    assert list(path.parent.iterdir()) == [path]


# ---------- Paths ---------- #
def test_user_dir_follows_appshell_home(tmp_path):
    folder = paths.user_dir("My App", create=False)
    assert folder == tmp_path / "home" / "My App" and not folder.exists()
    assert paths.user_dir("My App").is_dir()
    assert paths.user_dir(" .My:App/ ").name == "My_App_"
    assert paths.user_dir("...").name == "Application"


def test_source_paths_follow_the_main_script(tmp_path, monkeypatch):
    script = tmp_path / "src" / "main.py"
    script.parent.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys.modules["__main__"], "__file__", str(script), raising=False)
    assert not paths.is_frozen()
    assert paths.app_home() == paths.app_root() == script.parent
    assert paths.resource_path("missing.png") == script.parent / "missing.png"
    monkeypatch.delattr(sys.modules["__main__"], "__file__")
    assert paths.app_home() == paths.app_root() == tmp_path


def test_frozen_resources_and_package_fonts(tmp_path, monkeypatch):
    home, bundle = tmp_path / "install", tmp_path / "bundle"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(home / "Notes.exe"))
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    assert paths.is_frozen() and paths.app_root() == paths.app_home() == home
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    assert paths.app_root() == bundle and paths.app_home() == home

    icon = ("assets", "notes.png")
    external, bundled = home.joinpath(*icon), bundle.joinpath(*icon)
    assert paths.resource_path(*icon) == bundled and not bundled.exists()
    for file in (bundled, external):
        file.parent.mkdir(parents=True)
        file.touch()
    assert paths.resource_path(*icon) == external
    external.unlink()
    assert paths.resource_path(*icon) == bundled

    font = ("fonts", "NotoSans-Regular.ttf")
    (home / "data" / "fonts").mkdir(parents=True)
    (home / "data").joinpath(*font).touch()
    assert paths.data_path(*font) == Path(appshell.__file__).parent.joinpath("data", *font)
    assert paths.data_path(*font).is_file()


# ---------- Clock ---------- #
def test_clock_clamps_the_time_step():
    clock = Clock(min_dt=0.001, max_dt=0.05)
    clock.start()
    assert clock.tick() == 0.001            # no time passed: not zero
    time.sleep(0.08)
    assert clock.tick() == 0.05             # a hitch: not one huge step
    assert clock.frame == 2 and clock.fps > 0 and clock.time >= 0.08


def test_fps_limit_paces_the_loop():
    clock = Clock()
    clock.start()
    start = time.perf_counter()
    for _ in range(5):
        clock.tick(fps_limit=100)
    assert time.perf_counter() - start >= 0.045


# ---------- Logging ---------- #
def test_log_buffer_collects_both_loggers():
    buffer = appshell.log.LogBuffer(capacity=3)
    appshell.log.add_handler(buffer)
    appshell.log.app.setLevel(logging.DEBUG)
    try:
        appshell.log.info("one")
        appshell.log.warning("two")
        appshell.log.error("three")
        appshell.log.core.error("four")
        try:
            raise ValueError("bad")
        except ValueError:
            appshell.log.exception("five")
    finally:
        appshell.log.remove_handler(buffer)
    entries = buffer.snapshot()
    assert [e.message.splitlines()[0] for e in entries] == ["three", "four", "five"]    # capacity 3
    assert "ValueError: bad" in entries[-1].message
    assert buffer.count(logging.ERROR) == 3 and buffer.count(logging.WARNING, logging.INFO) == 2
    assert buffer.last().logger == "app" and entries[1].logger == "appshell"
    buffer.clear()
    assert buffer.snapshot() == [] and buffer.count(logging.ERROR) == 0
