"""
Tests that open a real window for a moment. Not part of the default run:

    pytest -m window
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import appshell
from appshell.storage import paths

pytestmark = pytest.mark.window

ROOT = Path(__file__).resolve().parent.parent


def run_example(module: str, tmp_path: Path, frames: int = 20) -> "tuple[tuple[int, int], int]":
    """ Run an example for a few frames; returns its screenshot's size and number of distinct colours. """
    from PIL import Image
    shot = tmp_path / "shot.png"
    env = {**os.environ, "APPSHELL_HOME": str(tmp_path / "home")}
    result = subprocess.run([sys.executable, "-m", module, "--frames", str(frames), "--screenshot", str(shot)],
                            cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr
    assert "Traceback" not in result.stderr, result.stderr
    with Image.open(shot) as image:
        return image.size, len(image.convert("RGB").getcolors(1 << 24))


@pytest.mark.parametrize("module, size, colours", [
    ("examples.hello", (800, 500), 20),
    ("examples.layers_demo", (960, 600), 200),
    ("examples.showcase", (1280, 760), 1000),
])
def test_examples_render(tmp_path, module, size, colours):
    actual, distinct = run_example(module, tmp_path)
    # The window is the requested size times the monitor's display scale.
    scale = actual[0] / size[0]
    assert scale >= 1.0 and actual[1] == pytest.approx(size[1] * scale, abs=2)
    assert distinct >= colours              # something was drawn, not a blank frame


def make_app(name: str, **window) -> appshell.Application:
    spec = appshell.ApplicationSpec(name=name)
    spec.window.width, spec.window.height = 640, 400
    spec.window.scale_to_monitor = False
    for key, value in window.items():
        setattr(spec.window, key, value)
    return appshell.Application(spec)


def os_caption_height(window) -> int | None:
    """
    How many pixels of OS-drawn caption sit above the client area, asked of Windows itself.
    (A screenshot of the framebuffer can't tell: it never contains the OS frame.) None where
    this can't be measured.
    """
    hwnd = window.native_handle
    if sys.platform != "win32" or not hwnd:
        return None
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    window_rect, origin = wintypes.RECT(), wintypes.POINT(0, 0)
    user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(window_rect))
    user32.ClientToScreen(wintypes.HWND(hwnd), ctypes.byref(origin))
    return origin.y - window_rect.top


class Probe(appshell.Layer):
    def __init__(self, steps: dict):
        self.steps = steps

    def on_update(self, dt):
        step = self.steps.get(self.app.frame)
        if step is not None:
            step()


def test_window_size_title_and_placement_are_remembered():
    seen = {}
    app = make_app("Placement")
    window = app.window

    def first():
        seen["size"] = window.get_size()
        seen["framebuffer"] = window.get_framebuffer_size()
        window.set_title("Renamed")
        seen["title"] = window.get_title()
        window.set_size(700, 450)
        window.set_position(120, 140)

    app.push_layer(Probe({2: first, 4: lambda: seen.update(resized=window.get_size())}))
    app.run(max_frames=5)
    assert seen["size"] == (640, 400)               # exactly the client size asked for, title bar or not
    assert seen["framebuffer"][0] >= 640 and seen["title"] == "Renamed"
    assert seen["resized"] == (700, 450)
    saved = json.loads((paths.user_dir("Placement") / "window.json").read_text())
    assert (saved["width"], saved["height"], saved["x"], saved["y"]) == (700, 450, 120, 140)

    app = make_app("Placement")
    app.push_layer(Probe({2: lambda: seen.update(restored=(app.window.get_size(), app.window.get_position()))}))
    app.run(max_frames=3)
    assert seen["restored"] == ((700, 450), (120, 140))


def test_custom_title_bar_buttons_stay_on_screen_when_maximized():
    from appshell.ui import imgui
    app = make_app("Titlebar")
    window, titlebar = app.window, app.ui.titlebar
    seen = {}

    def check():
        seen["custom"] = window.has_custom_titlebar
        seen["maximized"] = window.is_maximized()
        seen["insets"] = window.get_hidden_insets()
        seen["width"] = window.get_size()[0]
        seen["origin"] = imgui.get_main_viewport().pos.x        # where the window starts, in ImGui's coordinates
        seen["rects"] = dict(titlebar.button_rects)
        seen["height"] = titlebar.height

    app.push_layer(Probe({3: window.maximize, 8: check}))
    app.run(max_frames=9)
    if not seen["custom"]:
        pytest.skip("this platform or GLFW build has no custom title bar")
    assert seen["maximized"] and seen["height"] > 0
    assert set(seen["rects"]) == {"minimize", "maximize", "close"}
    left, top, right, bottom = seen["insets"]
    close_left, close_right = seen["rects"]["close"]
    # A maximized window hangs off-screen by its frame; the close button must end at the last
    # visible column, not under the screen edge.
    visible_right = seen["origin"] + seen["width"] - right
    assert close_right.x == pytest.approx(visible_right, abs=1)
    assert close_left.y >= seen["rects"]["minimize"][0].y >= 0


def test_custom_title_bar_replaces_the_os_caption():
    """ One title bar, never two: the OS caption must be gone for as long as the window lives. """
    app = make_app("Caption")
    window = app.window
    captions = {}

    def note(stage):
        return lambda: captions.update({stage: os_caption_height(window)})

    def resize():
        window.set_size(700, 450)
        window.set_position(150, 150)

    app.push_layer(Probe({
        2: note("hidden"), 4: note("shown"),
        5: resize, 7: note("resized"),
        8: window.maximize, 10: note("maximized"),
        11: window.restore, 13: note("restored"),
        14: lambda: window.set_title("Another title"), 16: note("retitled"),
    }))
    sizes = {}
    app.push_overlay(Probe({7: lambda: sizes.update(resized=window.get_size())}))
    app.run(max_frames=17)
    if not window.has_custom_titlebar or captions["shown"] is None:
        pytest.skip("this platform or GLFW build has no custom title bar")
    assert captions == {stage: 0 for stage in ("hidden", "shown", "resized", "maximized", "restored", "retitled")}
    assert sizes["resized"] == (700, 450)

    # A second run restores the saved placement: still no caption, and the same client size.
    app = make_app("Caption")
    app.push_layer(Probe({4: lambda: captions.update(second=os_caption_height(app.window), size=app.window.get_size())}))
    app.run(max_frames=5)
    assert captions["second"] == 0 and captions["size"] == (700, 450)


def test_os_title_bar_fallback_keeps_the_menus():
    app = make_app("Plain", custom_titlebar=False)
    app.ui.menus.add("File", lambda: None)
    seen = {}
    app.push_layer(Probe({3: lambda: seen.update(custom=app.window.has_custom_titlebar, bar=app.ui.titlebar.height,
                                                 size=app.window.get_size(), caption=os_caption_height(app.window))}))
    app.run(max_frames=4)
    assert seen["custom"] is False and seen["bar"] > 0      # an ordinary menu bar under the OS title bar
    assert seen["caption"] is None or seen["caption"] > 0   # which is really there
    assert seen["size"] == (640, 400)


def test_window_without_ui_renders_with_opengl():
    spec = appshell.ApplicationSpec(name="Bare")
    spec.ui.enabled = False
    spec.window.width, spec.window.height = 320, 200
    spec.window.scale_to_monitor = False
    spec.window.clear_color = (1.0, 0.0, 0.0, 1.0)
    app = appshell.Application(spec)
    pixels = {}

    class Reader(appshell.Layer):
        def on_render(self):
            if self.app.frame == 3:
                import moderngl
                assert moderngl.get_context() is self.app.window.gl
                data, size = self.app.window.read_pixels()
                pixels.update(size=size, first=tuple(data[:3]), ui=self.ui)

    app.push_layer(Reader)
    app.run(max_frames=3)
    assert pixels == {"size": (320, 200), "first": (255, 0, 0), "ui": None}


@pytest.mark.parametrize("detachable", [True, False])
def test_dialogs_leave_the_main_window_only_when_allowed(detachable):
    from appshell.platform.glfw import glfw
    from appshell.ui import imgui
    app = make_app("Dialogs")
    window = app.window
    answers, seen = [], {}

    class Mover(appshell.Layer):
        def on_attach(self):
            self.dialog = self.ui.dialogs.confirm("Sure?", "Really?", on_yes=lambda: answers.append("yes"))
            self.dialog.detachable = detachable

        def on_ui_render(self):
            frame = self.app.frame
            if frame == 6:
                # Dragged well past the main window's left edge.
                origin = imgui.get_main_viewport().pos
                imgui.set_window_pos(self.dialog.window_name, imgui.ImVec2(origin.x - 500, origin.y + 50))
            elif frame == 12:
                seen.update(detached=self.dialog.detached, os_windows=len(window.ui_backend.platform_windows()),
                            still_open=self.ui.dialogs.is_open)
                window._on_key(window.handle, glfw.KEY_ENTER, 0, glfw.PRESS, 0)       # answer it
            elif frame == 13:
                window._on_key(window.handle, glfw.KEY_ENTER, 0, glfw.RELEASE, 0)

    app.push_layer(Mover)
    app.run(max_frames=18)
    if not app.spec.ui.viewports:
        pytest.skip("viewports are off")
    assert seen == {"detached": detachable, "os_windows": 1 if detachable else 0, "still_open": True}
    assert answers == ["yes"]           # still a working modal dialog, wherever it is


def owned_dialog(owner: int) -> int | None:
    """ The OS dialog window that belongs to the window `owner`, once it is on screen (Windows). """
    import ctypes
    user32 = ctypes.WinDLL("user32")
    user32.GetWindow.restype = ctypes.c_void_p
    user32.GetWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
    user32.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def each(hwnd, _):
        name = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, name, 64)
        if name.value == "#32770" and user32.IsWindowVisible(hwnd) and user32.GetWindow(hwnd, 4) == owner:   # GW_OWNER
            found.append(hwnd)
        return True

    user32.EnumWindows(each, None)
    return found[0] if found else None


@pytest.mark.skipif(sys.platform != "win32", reason="drives the Windows dialogs")
def test_file_dialogs_are_the_os_ones_and_modal_to_the_window(tmp_path):
    """ Each dialog really opens; it is answered by posting its window what a click or Escape would. """
    import ctypes
    user32 = ctypes.WinDLL("user32")
    user32.IsWindowEnabled.argtypes = [ctypes.c_void_p]
    user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    WM_CLOSE, WM_COMMAND, IDOK = 0x0010, 0x0111, 1
    (tmp_path / "a.txt").write_text("a")
    (tmp_path / "b.txt").write_text("b")
    app = make_app("Files")
    window, dialogs = app.window, app.ui.dialogs
    answers, enabled = [], []

    class Driver(appshell.Layer):
        def on_attach(self):
            note = answers.append
            dialogs.save_file("Save", note, folder=tmp_path, name="scene", filters=[("JSON", "*.json"), ("All", "*")])
            dialogs.pick_folder("Folder", note, folder=tmp_path)
            dialogs.open_file("Open", note, on_cancel=lambda: note("cancelled"))
            # Typed into the dialog's name field, as a user selecting both files would have it.
            dialogs.open_files("Open several", note, folder=tmp_path).name = '"a.txt" "b.txt"'
            self.request, self.frames = None, 0

        def on_update(self, dt):
            if not dialogs.is_open:
                self.app.stop()
                return
            request = dialogs.current
            if request is not self.request:
                self.request, self.frames = request, 0
            dialog = owned_dialog(window.native_handle)
            if dialog is None:
                return
            self.frames += 1
            if self.frames == 20:                   # it has been up, and the application running, for a while
                enabled.append(bool(user32.IsWindowEnabled(window.native_handle)))
                if request.title == "Open":
                    user32.PostMessageW(dialog, WM_CLOSE, 0, 0)
                else:
                    user32.PostMessageW(dialog, WM_COMMAND, IDOK, 0)

    app.push_layer(Driver)
    app.run(max_frames=5000)
    assert answers == [tmp_path / "scene.json",             # the first filter's extension was added
                       tmp_path, "cancelled", [tmp_path / "a.txt", tmp_path / "b.txt"]]
    assert enabled == [False] * 4                           # modal: the window took no input meanwhile
