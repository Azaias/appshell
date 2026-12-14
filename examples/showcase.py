"""
A complete small application: a shader scene with tools around it.

It shows how the pieces fit together:

    SceneLayer     renders with OpenGL into the middle of the window and takes the mouse
                   there (clicks make ripples, the wheel zooms); knows nothing about the UI
    EditorLayer    the tools: menus in the title bar, dockable panels, shortcuts, status bar,
                   preferences, a background job, the OS file dialogs (importing and exporting
                   the settings), and "unsaved changes" on close
    Settings       what survives a restart (look, scene parameters)

The two layers talk through events: the scene raises `RippleEvent`, the editor answers by
changing the scene's public state.

    python -m examples.showcase
"""
import math
import random
import time
from dataclasses import dataclass, field, replace

import moderngl

import appshell
from appshell.core.event import Event, FileDropEvent, MouseButtonPressEvent, MouseScrollEvent, WindowCloseEvent, on
from appshell.core.input import MouseButton
from appshell.storage import Settings
from appshell.ui import Panel, appearance, icons, imgui, panels, themes, widgets

from examples._run import run

APP_NAME = "Appshell Showcase"


# ---------- What is remembered between runs ---------- #
@dataclass
class ShowcaseSettings(Settings):
    theme: str = "dark"
    scale: float = 0.0                              # 0: follow the monitor
    accent: list[float] | None = None
    speed: float = 1.0
    zoom: float = 1.0
    color_a: list[float] = field(default_factory=lambda: [0.10, 0.35, 0.80])
    color_b: list[float] = field(default_factory=lambda: [0.95, 0.40, 0.55])


# ---------- A custom event ---------- #
@dataclass(slots=True, eq=False)
class RippleEvent(Event):
    """ The scene was clicked. """
    x: float = 0.0
    y: float = 0.0
    count: int = 0


# ---------- The scene ---------- #
_VERTEX = """
#version 330
out vec2 uv;
void main() {
    vec2 corner = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
    uv = corner;
    gl_Position = vec4(corner * 2.0 - 1.0, 0.0, 1.0);
}
"""

_FRAGMENT = """
#version 330
in vec2 uv;
out vec4 color;
uniform float u_time;
uniform float u_zoom;
uniform float u_aspect;
uniform vec3 u_color_a;
uniform vec3 u_color_b;
uniform vec3 u_base;
uniform vec3 u_ripples[8];      // x, y (0..1), age in seconds
uniform int u_ripple_count;

void main() {
    vec2 p = (uv - 0.5) * vec2(u_aspect, 1.0) * 3.0 / u_zoom;
    float t = u_time * 0.4;
    float v = sin(p.x * 1.7 + t) + sin(p.y * 2.3 - t * 1.3) + sin((p.x + p.y) * 1.3 + t * 0.7)
            + sin(length(p) * 2.5 - t * 2.0);
    float blend = smoothstep(-2.0, 2.0, v);
    vec3 c = mix(u_color_a, u_color_b, blend);
    c = mix(u_base, c, 0.35 + 0.65 * smoothstep(-3.0, 3.5, v + sin(t) * 0.5));
    for (int i = 0; i < u_ripple_count; i++) {
        vec3 r = u_ripples[i];
        float d = length((uv - r.xy) * vec2(u_aspect, 1.0));
        float ring = smoothstep(0.012, 0.0, abs(d - r.z * 0.35));
        c += ring * max(0.0, 1.0 - r.z * 0.6);
    }
    color = vec4(c, 1.0);
}
"""


class SceneLayer(appshell.Layer):
    def __init__(self, settings: ShowcaseSettings):
        self.settings = settings
        self.paused = False
        self.time = 0.0
        self.ripples: list[list[float]] = []        # [x, y, age]
        self.ripple_total = 0

    def on_attach(self):
        gl = self.app.window.gl
        self.program = gl.program(vertex_shader=_VERTEX, fragment_shader=_FRAGMENT)
        self.quad = gl.vertex_array(self.program, [])

    def on_detach(self):
        self.quad.release()
        self.program.release()

    def on_update(self, dt):
        if self.paused:
            return
        self.time += dt * self.settings.speed
        for ripple in self.ripples:
            ripple[2] += dt
        self.ripples = [r for r in self.ripples if r[2] < 2.0]

    def on_render(self):
        # Draw only where the UI leaves room: the dock space's central area.
        gl, window = self.app.window.gl, self.app.window
        x, y, width, height = self.app.ui.content_rect
        if width < 1 or height < 1:
            return
        fb_width, fb_height = window.get_framebuffer_size()
        k = fb_width / max(window.get_size()[0], 1)             # framebuffer pixels per window unit
        gl.viewport = (round(x * k), round(fb_height - (y + height) * k), round(width * k), round(height * k))
        program, settings = self.program, self.settings
        program["u_time"] = self.time
        program["u_zoom"] = settings.zoom
        program["u_aspect"] = width / height
        program["u_color_a"] = tuple(settings.color_a)
        program["u_color_b"] = tuple(settings.color_b)
        program["u_base"] = self.app.ui.backdrop_color[:3]
        shown = self.ripples[-8:]
        program["u_ripples"] = [tuple(r) for r in shown] + [(0.0, 0.0, 0.0)] * (8 - len(shown))
        program["u_ripple_count"] = len(shown)
        self.quad.render(moderngl.TRIANGLES, vertices=3)
        gl.viewport = (0, 0, fb_width, fb_height)

    def add_ripple(self, u: float, v: float) -> None:
        self.ripples.append([u, v, 0.0])
        self.ripple_total += 1

    # Mouse events only arrive here while the cursor is over the scene: over a panel the UI
    # keeps them (UISpec.block_events).
    @on(MouseButtonPressEvent)
    def _on_click(self, event: MouseButtonPressEvent):
        x, y, width, height = self.app.ui.content_rect
        if event.button != MouseButton.LEFT or not (x <= event.x < x + width and y <= event.y < y + height):
            return False
        u, v = (event.x - x) / width, 1.0 - (event.y - y) / height
        self.add_ripple(u, v)
        self.raise_event(RippleEvent(u, v, self.ripple_total))
        return True

    @on(MouseScrollEvent)
    def _on_scroll(self, event: MouseScrollEvent):
        self.settings.zoom = max(0.25, min(4.0, self.settings.zoom * (1.1 ** event.dy)))
        return True


# ---------- The tools ---------- #
class ControlsPanel(Panel):
    title = "Controls"
    icon = icons.SLIDERS
    dock = "left"

    def __init__(self, scene: SceneLayer, editor: "EditorLayer"):
        self.scene = scene
        self.editor = editor

    def draw(self):
        scene, settings = self.scene, self.scene.settings
        widgets.section("Animation")
        widgets.label("Running", "Space toggles this")
        changed, running = widgets.toggle("##running", not scene.paused)
        if changed:
            scene.paused = not running
        widgets.label("Speed")
        _, settings.speed = imgui.slider_float("##speed", settings.speed, 0.0, 4.0, "%.2fx")
        widgets.label("Zoom", "Also: mouse wheel over the scene")
        _, settings.zoom = imgui.slider_float("##zoom", settings.zoom, 0.25, 4.0, "%.2f")

        widgets.section("Colours")
        widgets.label("First")
        _, settings.color_a = imgui.color_edit3("##a", settings.color_a)
        widgets.label("Second")
        _, settings.color_b = imgui.color_edit3("##b", settings.color_b)
        imgui.dummy(imgui.ImVec2(0, appearance.em(0.3)))
        if imgui.button(f"{icons.REFRESH}  Shuffle", imgui.ImVec2(-1, 0)):
            self.editor.shuffle_colors()

        widgets.section("Ripples")
        imgui.text_disabled("Click the scene to drop one.")
        imgui.text(f"{scene.ripple_total} so far")
        if scene.ripples:
            imgui.same_line()
            widgets.badge(f"{len(scene.ripples)} active")

        widgets.section("Background work")
        job = self.editor.job
        with widgets.disabled(job is not None):
            if widgets.primary_button(f"{icons.BOLT}  Start a slow job", imgui.ImVec2(-1, 0)):
                self.editor.start_job()
        if job is not None:
            widgets.progress_bar(job["progress"], f"Step {job['step']} of {job['steps']}")


class GalleryPanel(Panel):
    title = "Widgets"
    icon = icons.CUBE
    dock = "right"

    def __init__(self):
        self.search = ""
        self.switch = True
        self.choice = 0
        self.text = "Editable text"
        self.tool = "select"

    def draw(self):
        app_ui = self.ui
        _, self.search = widgets.search_box("gallery_search", self.search, "Search widgets")
        names = ["Buttons", "Toggles", "Fields", "Feedback"]
        shown = [n for n in names if self.search.lower() in n.lower()]
        if not shown:
            widgets.empty_state(icons.SEARCH, "No widgets match", f'Nothing is called "{self.search}"')
            return

        if "Buttons" in shown:
            widgets.section("Buttons")
            if widgets.primary_button("Primary"):
                app_ui.notify("Primary action", "success")
            imgui.same_line()
            if imgui.button("Secondary"):
                app_ui.notify("Secondary action")
            imgui.same_line()
            if widgets.danger_button("Delete"):
                app_ui.dialogs.confirm("Delete everything?", "This is only a demonstration; nothing is deleted.",
                                       on_yes=lambda: app_ui.notify("Deleted (not really)", "warning"),
                                       yes="Delete", danger=True)
            for tool, icon in (("select", icons.ICON_FA_ARROW_POINTER), ("move", icons.ICON_FA_UP_DOWN_LEFT_RIGHT),
                               ("draw", icons.EDIT), ("erase", icons.ICON_FA_ERASER)):
                if widgets.icon_button(icon, tool.title(), active=self.tool == tool):
                    self.tool = tool
                imgui.same_line()
            imgui.text_disabled(f"tool: {self.tool}")

        if "Toggles" in shown:
            widgets.section("Toggles")
            _, self.switch = widgets.toggle("Switch", self.switch)
            widgets.help_marker("A switch is a checkbox that looks like what it does.")
            _, self.choice = imgui.combo("Combo", self.choice, ["First", "Second", "Third"])

        if "Fields" in shown:
            widgets.section("Fields")
            widgets.label("Name", "Labels sit in a column; the field takes the rest")
            _, self.text = imgui.input_text("##name", self.text)
            widgets.label("Status")
            imgui.align_text_to_frame_padding()
            widgets.badge("stable", appearance.color("success"))
            imgui.same_line()
            widgets.badge("v" + appshell.__version__)

        if "Feedback" in shown:
            widgets.section("Feedback")
            for kind in ("info", "success", "warning", "error"):
                if imgui.button(kind.title()):
                    app_ui.notify(f"This is a {kind} toast", kind)
                    getattr(appshell.log, kind if kind != "success" else "info")(f"A {kind} message")
                imgui.same_line()
            imgui.new_line()
            if imgui.button("Prompt"):
                app_ui.dialogs.prompt("Rename", "New name", value=self.text,
                                      on_submit=lambda name: setattr(self, "text", name),
                                      validate=lambda name: None if name.strip() else "A name is needed")
            imgui.same_line()
            if imgui.button("Message"):
                app_ui.dialogs.message("About", f"{APP_NAME}\nbuilt with appshell {appshell.__version__}")
            imgui.same_line()
            widgets.spinner()
            imgui.same_line()
            imgui.text_disabled("a spinner")


class PreferencesPanel(Panel):
    title = "Preferences"
    icon = icons.SETTINGS
    dock = None                 # floats
    open = False
    in_menu = False
    size = (24, 14)
    flags = imgui.WindowFlags_.no_docking.value | imgui.WindowFlags_.no_collapse.value

    SCALES = [("Automatic", 0.0), ("100%", 1.0), ("125%", 1.25), ("150%", 1.5), ("200%", 2.0)]

    def __init__(self, settings: ShowcaseSettings):
        self.settings = settings

    def draw(self):
        app_ui, settings = self.ui, self.settings
        names = themes.names()
        widgets.label("Theme")
        changed, index = imgui.combo("##theme", names.index(app_ui.theme), [n.replace("_", " ").title() for n in names])
        if changed:
            app_ui.theme = settings.theme = names[index]

        widgets.label("Interface size", "Automatic follows the monitor's display scale")
        current = next((i for i, (_, value) in enumerate(self.SCALES) if value == settings.scale), 0)
        changed, index = imgui.combo("##scale", current, [name for name, _ in self.SCALES])
        if changed:
            app_ui.scale = settings.scale = self.SCALES[index][1]

        widgets.label("Accent")
        accent = list(app_ui.palette.accent)
        changed, accent = imgui.color_edit3("##accent", accent)
        if changed:
            app_ui.accent = settings.accent = [round(c, 3) for c in accent]
        imgui.dummy(imgui.ImVec2(0, appearance.em(0.3)))
        with widgets.disabled(settings.accent is None):
            if imgui.button("Use the theme's accent"):
                app_ui.accent = settings.accent = None


class EditorLayer(appshell.Layer):
    def __init__(self, scene: SceneLayer, settings: ShowcaseSettings):
        self.scene = scene
        self.settings = settings
        self.saved: dict | None = None
        self.job: dict | None = None

    # ----- Assembly ----- #
    def on_attach(self):
        app_ui = self.ui
        self.saved = self._snapshot()
        self.controls = app_ui.panels.add(ControlsPanel(self.scene, self))
        self.gallery = app_ui.panels.add(GalleryPanel())
        self.log_panel = app_ui.panels.add(panels.LogPanel())
        self.preferences = app_ui.panels.add(PreferencesPanel(self.settings))

        shortcuts = app_ui.shortcuts
        self.save_shortcut = shortcuts.add("Ctrl+S", "Save the settings", self.save, owner=self, allow_while_typing=True)
        self.import_shortcut = shortcuts.add("Ctrl+O", "Import settings from a file", self.ask_import, owner=self)
        self.export_shortcut = shortcuts.add("Ctrl+Shift+S", "Export the settings to a file", self.ask_export,
                                             owner=self)
        self.prefs_shortcut = shortcuts.add("Ctrl+,", "Preferences", self.preferences.focus, owner=self)
        self.pause_shortcut = shortcuts.add("Space", "Pause or resume the animation", self.toggle_pause, owner=self)
        self.shuffle_shortcut = shortcuts.add("Ctrl+R", "Shuffle the colours", self.shuffle_colors, owner=self)
        self.quit_shortcut = shortcuts.add("Ctrl+Q", "Quit", self.app.request_close, owner=self)
        shortcuts.window.extra["Mouse (scene)"] = [("Click", "Drop a ripple"), ("Wheel", "Zoom")]

        app_ui.menus.add("File", self._file_menu, owner=self)
        app_ui.menus.add("Scene", self._scene_menu, owner=self)
        app_ui.menus.add("Help", self._help_menu, order=1000, owner=self)

        bar = app_ui.statusbar
        bar.add(self._status_state, owner=self)
        bar.add_text(lambda: f"{self.scene.ripple_total} ripples", side="right", owner=self)
        bar.add_text(lambda: f"zoom {self.settings.zoom:.2f}", side="right", owner=self)
        bar.add_text(lambda: f"{self.app.fps:4.0f} fps", side="right", owner=self,
                     tooltip="Frames per second", on_click=self.log_panel.focus)
        appshell.log.info(f"{APP_NAME} is ready. Press F1 for the shortcuts.")

    def on_detach(self):
        app_ui = self.ui
        for panel in (self.controls, self.gallery, self.log_panel, self.preferences):
            app_ui.panels.remove(panel)
        app_ui.shortcuts.remove_all(self)
        app_ui.menus.remove_all(self)
        app_ui.statusbar.remove_all(self)

    # ----- State ----- #
    def _snapshot(self) -> dict:
        settings = self.settings
        return {"theme": settings.theme, "scale": settings.scale, "accent": settings.accent,
                "speed": round(settings.speed, 3), "zoom": round(settings.zoom, 3),
                "color_a": [round(c, 3) for c in settings.color_a], "color_b": [round(c, 3) for c in settings.color_b]}

    @property
    def dirty(self) -> bool:
        return self._snapshot() != self.saved

    def on_update(self, dt):
        title = f"{'• ' if self.dirty else ''}{APP_NAME}"
        if self.app.window.get_title() != title:
            self.app.window.set_title(title)

    # ----- Actions ----- #
    def save(self) -> bool:
        if self.settings.save():
            self.saved = self._snapshot()
            self.ui.status("Settings saved", "success")
            appshell.log.info("Settings saved")
            return True
        self.ui.notify("Could not save the settings", "error")
        return False

    # The OS's file dialogs: asked for like any other dialog, answered through a callback
    # with the path. Nothing is called when the user cancels.
    SETTINGS_FILES = [("Settings", "*.json"), ("All files", "*")]

    def ask_import(self):
        self.ui.dialogs.open_file("Import Settings", self.import_settings, filters=self.SETTINGS_FILES)

    def ask_export(self):
        self.ui.dialogs.save_file("Export Settings", self.export_settings, name="showcase-settings.json",
                                  filters=self.SETTINGS_FILES)

    def import_settings(self, path):
        loaded = ShowcaseSettings.load(path=path)       # forgiving: what the file lacks keeps its default
        for name in self._snapshot():
            setattr(self.settings, name, getattr(loaded, name))
        settings = self.settings
        if settings.theme not in themes.names():
            settings.theme = "dark"
        self.ui.theme, self.ui.scale = settings.theme, settings.scale
        self.ui.accent = tuple(settings.accent) if settings.accent else None
        self.ui.notify(f"Imported {path.name}", "success")
        appshell.log.info(f"Settings imported from {path}")

    def export_settings(self, path):
        # A copy is written, so that Save keeps going to the user directory.
        if replace(self.settings).save_as(path):
            self.ui.notify(f"Exported to {path.name}", "success")
            appshell.log.info(f"Settings exported to {path}")
        else:
            self.ui.dialogs.error("Export failed", f"Could not write {path}")

    def toggle_pause(self):
        self.scene.paused = not self.scene.paused

    def shuffle_colors(self):
        self.settings.color_a = [round(random.random(), 3) for _ in range(3)]
        self.settings.color_b = [round(random.random(), 3) for _ in range(3)]

    def start_job(self):
        """ Slow work goes to a worker thread; its result comes back on the main thread. """
        if self.job is not None:
            return
        self.job = job = {"progress": 0.0, "step": 0, "steps": 20}

        def work():
            total = 0.0
            for step in range(job["steps"]):
                time.sleep(0.15)                    # something slow
                total += math.sqrt(step)
                job["step"], job["progress"] = step + 1, (step + 1) / job["steps"]
            return total

        def done(result):
            self.job = None
            self.ui.notify(f"The job finished: {result:.1f}", "success")
            appshell.log.info(f"Background job result: {result:.3f}")

        def failed(error):
            self.job = None
            self.ui.dialogs.error("The job failed", str(error))

        self.app.run_in_background(work, on_done=done, on_error=failed)
        appshell.log.info("Background job started")

    # ----- Events ----- #
    @on(RippleEvent)
    def _on_ripple(self, event: RippleEvent):
        if event.count % 10 == 0:
            self.ui.notify(f"{event.count} ripples!", "info")
        return False            # others may want it too

    @on(WindowCloseEvent)
    def _on_close(self, event: WindowCloseEvent):
        if not self.dirty:
            return False        # nothing to lose: let the application close
        if not self.ui.dialogs.is_open:
            self.ui.dialogs.ask("Unsaved changes", "The settings were changed. Save them before closing?", [
                ("Save", lambda: self.save() and self.app.stop(), "primary"),
                ("Don't Save", self.app.stop),
                ("Cancel", None),
            ])
        return True             # consumed: the window stays open until the answer

    @on(FileDropEvent)
    def _on_drop(self, event: FileDropEvent):
        for path in event.paths:
            appshell.log.info(f"Dropped {path}")
        self.ui.notify(f"{len(event.paths)} file{'s' if len(event.paths) != 1 else ''} dropped")
        return True

    # ----- Menus and status ----- #
    def _file_menu(self):
        self.save_shortcut.menu_item(f"{icons.SAVE}  Save Settings")
        self.import_shortcut.menu_item(f"{icons.IMPORT}  Import Settings...")
        self.export_shortcut.menu_item(f"{icons.EXPORT}  Export Settings...")
        imgui.separator()
        self.prefs_shortcut.menu_item(f"{icons.SETTINGS}  Preferences...")
        imgui.separator()
        self.quit_shortcut.menu_item("Quit")

    def _scene_menu(self):
        self.pause_shortcut.menu_item("Resume" if self.scene.paused else "Pause")
        self.shuffle_shortcut.menu_item("Shuffle Colours")
        if imgui.menu_item("Reset View", "", False)[0]:
            self.settings.zoom, self.settings.speed = 1.0, 1.0
        imgui.separator()
        if imgui.begin_menu("Theme"):
            for name in themes.names():
                if imgui.menu_item(name.replace("_", " ").title(), "", self.ui.theme == name)[0]:
                    self.ui.theme = self.settings.theme = name
            imgui.end_menu()

    def _help_menu(self):
        if imgui.menu_item(f"{icons.KEYBOARD}  Keyboard Shortcuts", "F1", False)[0]:
            self.ui.shortcuts.window.open = True
        if imgui.menu_item("About", "", False)[0]:
            about = self.ui.dialogs.message("About", f"{APP_NAME}\nbuilt with appshell {appshell.__version__}")
            about.detachable = True     # may be dragged out of the main window, like a panel

    def _status_state(self):
        if self.job is not None:
            widgets.spinner()
            imgui.text(f"Working… {self.job['progress'] * 100:.0f}%")
        elif self.scene.paused:
            imgui.text_colored(appearance.color("warning"), f"{icons.PAUSE}  Paused")
        else:
            imgui.text_colored(appearance.color("success"), f"{icons.PLAY}  Running")
        if self.dirty:
            imgui.text_disabled("•  unsaved")


def main():
    appshell.log.init("INFO")
    settings = ShowcaseSettings.load(APP_NAME)

    spec = appshell.ApplicationSpec(name=APP_NAME)
    spec.window.width, spec.window.height = 1280, 760
    spec.window.min_width, spec.window.min_height = 640, 400
    spec.ui.theme = settings.theme if settings.theme in themes.names() else "dark"
    spec.ui.scale = settings.scale
    spec.ui.accent = tuple(settings.accent) if settings.accent else None
    spec.ui.fonts.large_icons = icons.SEARCH        # baked large, for the empty state

    app = appshell.Application(spec)
    scene = app.push_layer(SceneLayer, settings)
    app.push_layer(EditorLayer, scene, settings)
    run(app)            # app.run(), plus --frames / --screenshot for smoke tests


if __name__ == "__main__":
    main()
