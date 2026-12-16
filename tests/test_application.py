import json
import threading
import time

import pytest

import appshell
from appshell.core.event import (
    KeyPressEvent, KeyReleaseEvent, MouseButtonPressEvent, MouseMoveEvent, WindowCloseEvent, WindowFocusEvent,
    WindowResizeEvent, on,
)
from appshell.core.input import Input, Key, MouseButton
from appshell.platform import HeadlessWindow


def test_run_opens_and_closes_the_window(make_app):
    app = make_app()
    assert appshell.Application.get() is app and not app.window.created
    app.run(max_frames=3)
    assert app.frame == 3 and app.window.frames_presented == 3
    assert not app.window.created
    assert appshell.Application.instance() is None
    with pytest.raises(RuntimeError):
        appshell.Application.get()


def test_window_is_shown_after_the_first_frames(make_app):
    shown_at = []

    class Watch(appshell.Layer):
        def on_update(self, dt):
            if self.app.window.visible and not shown_at:
                shown_at.append(self.app.frame)

    app = make_app()
    app.push_layer(Watch)
    app.run(max_frames=5)
    assert shown_at == [3]              # hidden while frames 1 and 2 are drawn


def test_close_request_can_be_vetoed(make_app):
    class Guard(appshell.Layer):
        def __init__(self):
            self.asked = 0

        @on(WindowCloseEvent)
        def closing(self, event):
            self.asked += 1
            return self.asked == 1      # refuse once, then let it close

        def on_update(self, dt):
            if self.app.frame in (2, 4):
                self.app.request_close()

    app = make_app()
    guard = app.push_layer(Guard)
    app.run(max_frames=50)
    assert guard.asked == 2
    assert app.frame == 4               # asked in frame 4, obeyed before a fifth frame is made


def test_unhandled_close_stops(make_app):
    app = make_app()
    app.window.post(WindowCloseEvent())
    app.run(max_frames=50)
    assert app.frame == 0               # stopped while polling, before the first frame was drawn


def test_defer_runs_on_the_next_frame_and_delays_wait(make_app):
    calls = []

    class Layer(appshell.Layer):
        def on_update(self, dt):
            frame = self.app.frame
            if frame == 1:
                self.app.defer(calls.append, ("soon", frame))
                self.app.defer(lambda: calls.append(("later", self.app.frame)), delay=0.05)
            calls.append(("update", frame))
            if any(name == "later" for name, _ in calls):
                self.app.stop()
            time.sleep(0.01)

    app = make_app()
    app.push_layer(Layer)
    app.run(max_frames=500)
    assert calls[:3] == [("update", 1), ("soon", 1), ("update", 2)]     # deferred: ran before frame 2's update
    later = next(frame for name, frame in calls if name == "later")
    assert later >= 4                   # at least 50 ms of 10 ms frames


def test_background_work_reports_on_the_main_thread(make_app):
    main_thread = threading.current_thread()
    results = []

    def slow(a, b):
        assert threading.current_thread() is not main_thread
        time.sleep(0.02)
        return a + b

    def broken():
        raise ValueError("nope")

    class Layer(appshell.Layer):
        def on_attach(self):
            self.app.run_in_background(slow, 2, 3, on_done=self.done)
            self.app.run_in_background(broken, on_error=self.failed)

        def done(self, value):
            results.append(("done", value, threading.current_thread() is main_thread))

        def failed(self, error):
            results.append(("failed", str(error), threading.current_thread() is main_thread))

        def on_update(self, dt):
            if len(results) == 2:
                self.app.stop()
            time.sleep(0.002)

    app = make_app()
    app.push_layer(Layer)
    app.run(max_frames=2000)
    assert sorted(results) == [("done", 5, True), ("failed", "nope", True)]


def test_queue_event_from_another_thread(make_app):
    seen = []

    class Layer(appshell.Layer):
        def on_attach(self):
            threading.Thread(target=lambda: self.app.queue_event(KeyPressEvent(Key.Q))).start()

        def on_event(self, event):
            seen.append((type(event).__name__, threading.current_thread() is threading.main_thread()))
            self.app.stop()

        def on_update(self, dt):
            time.sleep(0.002)

    app = make_app()
    app.push_layer(Layer)
    app.run(max_frames=2000)
    assert seen == [("KeyPressEvent", True)]


def test_shutdown_callbacks_run_after_layers_detach(make_app, recorder):
    log = []
    app = make_app()
    app.push_layer(recorder("a", log))
    app.on_shutdown(lambda: log.append(("shutdown", app.window.created)))
    app.run(max_frames=1)
    assert log[-2:] == ["a.detach", ("shutdown", True)]         # the window is still there for them


class PlacementWindow(HeadlessWindow):
    restored = None
    placement = None

    def set_placement(self, placement):
        assert self.created
        self.restored = placement

    def get_placement(self):
        return self.placement


def placement_app(**kwargs):
    spec = appshell.ApplicationSpec(name="Notes", window_class=PlacementWindow, **kwargs)
    spec.ui.enabled = False
    return appshell.Application(spec)


@pytest.mark.parametrize("explicit", [False, True])
def test_placement_across_launches(tmp_path, explicit):
    folder = tmp_path / "profile" if explicit else tmp_path / "home" / "Notes"
    override = str(folder) if explicit else None
    first = placement_app(user_dir=override)
    first.window.placement = {"x": 20, "width": 900}
    first.run(max_frames=1)
    assert first.window.restored is None
    assert json.loads((folder / "window.json").read_text()) == first.window.placement
    second = placement_app(user_dir=override)
    second.run(max_frames=1)
    assert second.window.restored == first.window.placement
    if explicit:
        assert not (tmp_path / "home").exists()


@pytest.mark.parametrize("explicit", [False, True])
def test_placement_lookup_leaves_missing_directory_absent(tmp_path, explicit):
    folder = tmp_path / "profile" if explicit else tmp_path / "home" / "Notes"
    app = placement_app(user_dir=folder if explicit else None)
    app.run(max_frames=1)
    assert not folder.exists()
    created = app.user_dir
    assert created == folder and created.is_dir() and app.user_dir is created


@pytest.mark.parametrize("contents", [b"{bad json", b"[]", b"\xff"])
def test_bad_placement_is_ignored(tmp_path, contents):
    (tmp_path / "window.json").write_bytes(contents)
    app = placement_app(user_dir=tmp_path)
    app.run(max_frames=1)
    assert app.window.restored is None


def test_disabled_placement_skips_both_read_and_write(tmp_path):
    path = tmp_path / "window.json"
    path.write_bytes(b'{"x":1}')
    app = placement_app(user_dir=tmp_path, remember_window=False)
    app.window.placement = {"x": 2}
    app.run(max_frames=1)
    assert app.window.restored is None and path.read_bytes() == b'{"x":1}'


def test_failed_placement_save_does_not_interrupt_shutdown(tmp_path, monkeypatch, recorder):
    log = []

    def fail_replace(source, destination):
        log.append("save")
        raise PermissionError("destination in use")

    monkeypatch.setattr("os.replace", fail_replace)
    app = placement_app(user_dir=tmp_path)
    app.window.placement = {"x": 20}
    app.push_layer(recorder("layer", log))
    app.on_shutdown(lambda: log.append("shutdown"))
    app.run(max_frames=1)
    assert log[-3:] == ["save", "layer.detach", "shutdown"]
    assert not app.window.created and appshell.Application.instance() is None
    assert not list(tmp_path.iterdir())


def test_refresh_renders_while_events_are_being_polled(make_app):
    """ What a live window resize does: the OS asks for redraws from inside the event pump. """
    frames = []

    class Layer(appshell.Layer):
        def on_event(self, event):
            if isinstance(event, WindowResizeEvent):
                self.app.window.refresh()
                frames.append(("during poll", self.app.frame))

        def on_render(self):
            frames.append(("render", self.app.frame))

    app = make_app()
    app.push_layer(Layer)
    app.window.post(WindowResizeEvent(800, 600))
    app.run(max_frames=2)
    assert frames == [("render", 1), ("during poll", 1), ("render", 2)]


def test_input_polling_follows_events(make_app):
    seen = {}

    class Layer(appshell.Layer):
        def on_update(self, dt):
            seen[self.app.frame] = (Input.is_key_down(Key.W), Input.is_key_pressed(Key.W),
                                    Input.is_key_released(Key.W), Input.mouse_position(),
                                    Input.is_mouse_button_down(MouseButton.RIGHT))
            window = self.app.window
            if self.app.frame == 1:
                window.post(KeyPressEvent(Key.W))
                window.post(MouseMoveEvent(40, 30, 40, 30))
                window.post(MouseButtonPressEvent(40, 30, MouseButton.RIGHT))
            elif self.app.frame == 3:
                window.post(KeyReleaseEvent(Key.W))
            elif self.app.frame == 4:
                window.post(WindowFocusEvent(False))

    app = make_app()
    app.push_layer(Layer)
    app.run(max_frames=5)
    assert seen[1] == (False, False, False, (0.0, 0.0), False)
    assert seen[2] == (True, True, False, (40, 30), True)           # pressed: only in the frame it happened
    assert seen[3] == (True, False, False, (40, 30), True)
    assert seen[4] == (False, False, True, (40, 30), True)
    assert seen[5][4] is False                                      # losing focus lets go of everything
    assert Input.is_key_down(Key.W) is False                 # and without an application: nothing is down


def test_layers_added_before_run_can_be_found(make_app):
    class Mine(appshell.Layer):
        pass

    app = make_app()
    mine = app.push_layer(Mine)
    assert app.get_layer(Mine) is mine and app.get_layer(appshell.Layer) is mine
    with pytest.raises(TypeError):
        app.push_layer(object())
    with pytest.raises(TypeError):
        app.push_layer(mine.__class__, 1, 2, 3)                     # Mine takes no arguments
