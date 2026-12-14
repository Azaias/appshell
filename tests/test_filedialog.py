"""
File dialogs without the operating system's: `filedialog._native.show`, where every request ends
up, is replaced. (The real dialogs are exercised in test_window.py.)
"""
import logging
import threading
import time
from pathlib import Path

import pytest

import appshell
from appshell import filedialog
from appshell.core.event import KeyPressEvent
from appshell.core.input import Key
from appshell.filedialog import _native
from appshell.platform import HeadlessWindow
from appshell.ui import imgui


@pytest.fixture
def shown(monkeypatch):
    """ Replaces the OS dialogs: records each request and answers with `shown.replies[mode]`. """
    class Shown(list):
        replies: dict = {}
        gate = None                 # a threading.Event to hold the answer back until it is set

    calls = Shown()

    def show(mode, title, folder, name, filters, owner):
        calls.append({"mode": mode, "title": title, "folder": folder, "name": name, "filters": filters,
                      "owner": owner, "thread": threading.current_thread()})
        if calls.gate is not None:
            assert calls.gate.wait(10)
        reply = calls.replies.get(mode, [])
        if isinstance(reply, Exception):
            raise reply
        return list(reply)

    monkeypatch.setattr(_native, "show", show)
    return calls


class Steps(appshell.Layer):
    """ Runs `steps[frame]()`, counts the keys that reach layers, and stops the application once `done()`. """

    def __init__(self, steps: dict, done):
        self.steps = steps
        self.done = done
        self.keys = []

    def on_update(self, dt):
        step = self.steps.get(self.app.frame)
        if step is not None:
            step()
        if self.done():
            self.app.stop()
        else:
            time.sleep(0.001)       # worker threads get a turn

    def on_event(self, event):
        if isinstance(event, KeyPressEvent):
            self.keys.append(event.key)


def test_filters_are_normalized():
    assert _native.normalize_filters(None) == []
    assert _native.normalize_filters([("Images", "*.png *.jpg;*.gif, bmp"), ("Text", [".txt", "README*"]),
                                         ("All files", "*")]) == [
        ("Images", ["*.png", "*.jpg", "*.gif", "*.bmp"]), ("Text", ["*.txt", "README*"]), ("All files", ["*"])]
    for bad in (["*.png"], [("Images", "")], [("Images", [])], [("a", "b", "c")]):
        with pytest.raises(ValueError):
            _native.normalize_filters(bad)


def test_blocking_functions(shown, tmp_path):
    shown.replies = {"open": [tmp_path / "a.png"], "open_multiple": [tmp_path / "a.png", tmp_path / "b.png"],
                     "folder": [tmp_path]}
    assert filedialog.open_file("Open Image", tmp_path, [("Images", "png jpg")], owner=1234) == tmp_path / "a.png"
    assert filedialog.open_files() == [tmp_path / "a.png", tmp_path / "b.png"]
    assert filedialog.save_file(name="scene.json") is None              # cancelled
    assert filedialog.pick_folder() == tmp_path
    assert [call["mode"] for call in shown] == ["open", "open_multiple", "save", "folder"]
    first, _, save, folder = shown
    assert (first["title"], first["folder"], first["filters"], first["owner"]) == (
        "Open Image", tmp_path, [("Images", ["*.png", "*.jpg"])], 1234)
    assert (save["title"], save["name"], save["owner"]) == ("Save As", "scene.json", None)     # no application: no owner
    assert folder["filters"] == []


def test_dialogs_belong_to_the_application_window(shown, make_app):
    app = make_app()
    filedialog.open_file()
    filedialog.open_file(owner=app.window)
    filedialog.open_file(owner=42)
    assert [call["owner"] for call in shown] == [None, None, 42]        # (a headless window has no OS handle)
    app.window.__class__ = type("Native", (HeadlessWindow,), {"native_handle": 77})
    filedialog.open_file()
    assert shown[-1]["owner"] == 77


def test_where_a_dialog_starts(tmp_path):
    file = tmp_path / "notes.txt"
    file.write_text("x")
    assert _native._start_folder(None) == ""
    assert _native._start_folder(tmp_path) == str(tmp_path)
    assert _native._start_folder(file) == str(tmp_path)              # a file: beside it
    assert _native._start_folder(tmp_path / "not yet.txt") == str(tmp_path)
    assert _native._start_folder(tmp_path / "no" / "such" / "folder") == ""


def test_the_portable_backend_asks_pfd(monkeypatch, tmp_path):
    import imgui_bundle
    from appshell.filedialog import _pfd as filedialog_pfd
    made = []

    class Opt:
        none, multiselect, force_path = "none", "multiselect", "force_path"

    def dialog(kind, answer):
        class Dialog:
            def __init__(self, *args):
                made.append((kind, *args))
                self.polls = 0

            def ready(self, timeout):
                assert timeout == 0             # never waits inside pfd
                self.polls += 1
                return self.polls > 2

            def result(self):
                return answer
        return Dialog

    fake = type("pfd", (), {"opt": Opt, "open_file": dialog("open", ["/a.png", "/b.png"]),
                            "save_file": dialog("save", "/out.json"), "select_folder": dialog("folder", "")})
    monkeypatch.setattr(imgui_bundle, "portable_file_dialogs", fake, raising=False)
    monkeypatch.setattr(filedialog_pfd.time, "sleep", lambda seconds: None)
    folder = str(tmp_path)
    filters = [("Images", ["*.png", "*.jpg"]), ("All files", ["*"])]
    start = folder.rstrip("\\/") + filedialog_pfd.os.sep
    assert filedialog_pfd.show("open_multiple", "Open", folder, "", filters, None) == ["/a.png", "/b.png"]
    assert filedialog_pfd.show("open", "Open", "", "", [], None) == ["/a.png", "/b.png"]
    assert filedialog_pfd.show("save", "Save", folder, "out.json", filters, None) == ["/out.json"]
    assert filedialog_pfd.show("folder", "Pick", folder, "", [], None) == []       # cancelled
    assert made == [
        ("open", "Open", start, ["Images", "*.png *.jpg", "All files", "*"], "multiselect"),
        ("open", "Open", "", None, "none"),
        ("save", "Save", start + "out.json", ["Images", "*.png *.jpg", "All files", "*"]),
        ("folder", "Pick", start, "force_path"),
    ]


def test_file_dialogs_queue_and_answer_through_callbacks(shown, make_app, tmp_path):
    shown.replies = {"open": [tmp_path / "a.png"], "open_multiple": [tmp_path / "a.png", tmp_path / "b.png"],
                     "folder": [tmp_path]}                              # (saving is cancelled)
    answers, seen = [], {}
    app = make_app(ui=True)
    dialogs = app.ui.dialogs

    def ask():
        dialogs.confirm("First?", on_yes=lambda: answers.append("confirmed"))
        seen["request"] = dialogs.open_file("Open Image", lambda path: answers.append(("open", path)),
                                            folder=tmp_path, filters=[("Images", "png jpg")])
        dialogs.open_files("Add", lambda paths: answers.append(("files", paths)))
        dialogs.save_file("Export", lambda path: answers.append(("save", path)), name="scene.json",
                          on_cancel=lambda: answers.append("save cancelled"))
        dialogs.save_file("Export again", lambda path: answers.append(("save", path)))     # cancelled, nobody told
        dialogs.pick_folder("Folder", lambda path: answers.append(("folder", path)))

    def key(which, down):
        return lambda: imgui.get_io().add_key_event(which, down)

    app.push_layer(Steps({
        1: ask,
        3: lambda: seen.update(waiting=(dialogs.current.title, len(shown))),     # the confirmation is up first
        4: key(imgui.Key.enter, True), 5: key(imgui.Key.enter, False),
    }, done=lambda: len(answers) == 5))
    app.run(max_frames=3000)
    assert seen["waiting"] == ("First?", 0)
    assert answers == ["confirmed", ("open", tmp_path / "a.png"), ("files", [tmp_path / "a.png", tmp_path / "b.png"]),
                       "save cancelled", ("folder", tmp_path)]
    assert [call["mode"] for call in shown] == ["open", "open_multiple", "save", "save", "folder"]
    first = shown[0]
    assert (first["title"], first["folder"], first["filters"]) == ("Open Image", tmp_path, [("Images", ["*.png", "*.jpg"])])
    assert shown[2]["name"] == "scene.json"
    assert isinstance(seen["request"], appshell.ui.dialogs.FileDialog) and not dialogs.is_open


def test_a_file_dialog_is_modal_and_off_the_main_thread(shown, make_app, tmp_path):
    shown.replies = {"folder": [tmp_path]}
    shown.gate = threading.Event()
    answers, seen = [], {}
    app = make_app(ui=True)
    dialogs = app.ui.dialogs

    def answered(path):
        answers.append((path, threading.current_thread() is threading.main_thread()))

    def look():
        seen.update(showing=dialogs.current.is_showing, open=dialogs.is_open, frame=app.frame)
        app.window.post(KeyPressEvent(Key.A))           # must not reach layers while the dialog is up

    steps = app.push_layer(Steps({
        1: lambda: dialogs.pick_folder("Folder", answered),
        4: look,
        8: shown.gate.set,
    }, done=lambda: bool(answers)))
    app.run(max_frames=3000)
    assert seen == {"showing": True, "open": True, "frame": 4}          # frames went on while it was up
    assert answers == [(tmp_path, True)]                                # the callback: on the main thread
    assert shown[0]["thread"] is not threading.main_thread()            # the dialog: not
    assert steps.keys == [] and not dialogs.is_open


def test_a_failing_file_dialog_counts_as_cancelled(shown, make_app, caplog):
    shown.replies = {"open": OSError("no dialogs here")}
    answers = []
    app = make_app(ui=True)
    app.ui.dialogs.open_file("Open", answers.append, on_cancel=lambda: answers.append("cancelled"))
    with pytest.raises(ValueError):
        app.ui.dialogs.open_file("Open", answers.append, filters=[("Images", "")])      # raised where it was asked
    app.push_layer(Steps({}, done=lambda: bool(answers)))
    with caplog.at_level(logging.ERROR, logger="appshell"):
        app.run(max_frames=3000)
    assert answers == ["cancelled"]
    assert "no dialogs here" in caplog.text
    with pytest.raises(RuntimeError):
        appshell.ui.dialogs.Dialogs().pick_folder()             # no application to run it
