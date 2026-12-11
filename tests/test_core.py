import json
import logging
import time
from dataclasses import dataclass, field

import appshell
from appshell import Key, Mod
from appshell.core.clock import Clock
from appshell.core.jsonfile import read_json, write_json


# ---------- Events ---------- #
def test_event_categories_and_modifiers():
    press = appshell.KeyPressEvent(Key.S, Mod.CTRL | Mod.SHIFT)
    assert press.ctrl and press.shift and not press.alt
    assert press.category & appshell.EventCategory.KEYBOARD and press.category & appshell.EventCategory.INPUT
    assert not press.category & appshell.EventCategory.MOUSE
    click = appshell.MouseButtonPressEvent(1, 2, appshell.MouseButton.LEFT)
    assert click.category & appshell.EventCategory.MOUSE_BUTTON and (click.x, click.y) == (1, 2)
    assert appshell.WindowCloseEvent().category & appshell.EventCategory.WINDOW
    assert Key(99999) is Key.UNKNOWN            # a key this version has no name for
    assert not press.handled


def test_custom_events_are_plain_dataclasses(make_app):
    @dataclass(slots=True, eq=False)
    class ScoreChanged(appshell.Event):
        score: int = 0

    seen = []

    class Hud(appshell.Layer):
        @appshell.on(ScoreChanged)
        def changed(self, event):
            seen.append(event.score)
            return True

    app = make_app()
    app.push_layer(Hud)
    assert ScoreChanged(3).category == appshell.EventCategory.CUSTOM
    assert app.raise_event(ScoreChanged(7)) is True and seen == [7]


# ---------- Specs ---------- #
def test_spec_round_trip():
    spec = appshell.ApplicationSpec(name="Notes", fps_limit=60)
    spec.window.width = 900
    spec.window.clear_color = (0.1, 0.2, 0.3, 1.0)
    spec.ui.theme = "light"
    spec.ui.fonts.size = 18.0
    spec.window_class = appshell.HeadlessWindow       # classes are left out of the data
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
class NotesSettings(appshell.Settings):
    theme: str = "dark"
    recent: list[str] = field(default_factory=list)
    scale: float = 0.0


def test_settings_round_trip(tmp_path):
    settings = NotesSettings.load("Notes")
    assert settings.theme == "dark" and settings.recent == []
    settings.theme = "light"
    settings.recent.append("a.txt")
    assert settings.save() is True
    path = appshell.user_dir("Notes") / "settings.json"
    assert path.is_relative_to(tmp_path) and json.loads(path.read_text())["theme"] == "light"
    again = NotesSettings.load("Notes")
    assert again.theme == "light" and again.recent == ["a.txt"] and again == settings


def test_settings_loading_is_forgiving(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"theme": "light", "removed_field": 1}')
    settings = NotesSettings.load(path=path)
    assert settings.theme == "light" and settings.scale == 0.0      # unknown key ignored, missing one defaulted
    path.write_text("{ not json")
    assert NotesSettings.load(path=path).theme == "dark"            # unreadable: defaults, no exception
    assert NotesSettings.load(path=tmp_path / "missing.json").save() is True


def test_json_files_are_written_atomically(tmp_path):
    path = tmp_path / "deep" / "data.json"
    write_json(path, {"a": [1, 2, 3]})
    assert read_json(path) == {"a": [1, 2, 3]}
    assert [p.name for p in path.parent.iterdir()] == ["data.json"]     # no temporary file left behind


# ---------- Paths ---------- #
def test_user_dir_follows_appshell_home(tmp_path):
    folder = appshell.user_dir("My App", create=False)
    assert folder == tmp_path / "home" / "My App" and not folder.exists()
    assert appshell.user_dir("My App").is_dir()
    assert appshell.data_path("fonts", "NotoSans-Regular.ttf").is_file()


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
