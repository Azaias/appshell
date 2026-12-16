# appshell

Layered desktop applications in Python: a window, a main loop, a stack of layers and events
between them, plus an ImGui-based UI kit that makes the result look like a finished program
(custom title bar with menus, docking, themes, crisp fonts at any display scale, status bar,
toasts, dialogs, the operating system's file dialogs, keyboard shortcuts).

It is the reusable core of an application: you write layers, it runs them. The architecture
follows The Cherno's *C++ Application Architecture* series (core vs. app, `Application`,
layers, events), adapted to Python.

![The showcase example: custom title bar with menus, docked panels, a log and the status bar](https://raw.githubusercontent.com/Azaias/appshell/main/docs/showcase.png)

```python
import appshell
from appshell.ui import imgui


class Hello(appshell.Layer):
    def on_ui_render(self):
        imgui.begin("Hello")
        imgui.text(f"{self.app.fps:.0f} fps")
        if imgui.button("Click me"):
            self.ui.notify("Clicked", "success")
        imgui.end()


app = appshell.Application(appshell.ApplicationSpec(name="Hello"))
app.push_layer(Hello)
app.run()
```

## Installation

```bash
pip install appshell
```

**Upgrading from 0.3.0?** Import `paths` from `appshell.core` and `Settings` from
`appshell.storage`. See the [0.4.0 release notes](https://github.com/Azaias/appshell/blob/v0.4.0/docs/release-notes.md)
for the import changes. Existing settings, window placement and layouts still work.

**Upgrading from 0.2.x?** Version 0.3.0 moves many imports, including events, input codes
and UI widgets. See the [0.3.0 migration guide](https://github.com/Azaias/appshell/blob/v0.3.0/docs/migrating-to-0.3.0.md)
for the old and new names. Saved settings and window layouts still work.

Python 3.12 or newer. This installs `glfw`, `moderngl`, `pillow`, `imgui-bundle==1.6.3`
(pinned: the UI kit relies on that version's binding signatures) and, on Windows,
`glfw-extended` for the custom title bar. An application that sets `spec.ui.enabled = False`
never imports ImGui.

appshell is developed and tested on Windows. Nothing in it is Windows-only except the custom
title bar (elsewhere windows keep the OS title bar and the menus move to a menu bar), but
macOS and Linux are untested so far.

The examples are in the [repository](https://github.com/Azaias/appshell/tree/main/examples);
from a clone:

```bash
python -m examples.hello          # the smallest application
python -m examples.layers_demo    # layers, transitions, suspend/resume, events; OpenGL only, no UI kit
python -m examples.showcase       # a complete small application
```

## Where things are

The root has what the smallest application needs: `Application`, `ApplicationSpec` and
`Layer`. The rest is grouped by who needs it:

| Import | For |
| --- | --- |
| `appshell.core` | the application model: `Application`, `ApplicationSpec`, `Layer`, `LayerStack`, `Clock`, `Window` (the contract a window implements) |
| `appshell.core.event` | every event class, `EventDispatcher` and `on`; your own events subclass `Event` |
| `appshell.core.input` | polling (`Input`, `InputState`) and the codes `Key`, `Mod`, `MouseButton`, `CursorMode` |
| `appshell.core.paths` | application and bundle locations, resources and per-user files (`app_home`, `resource_path`, `user_dir`) |
| `appshell.core.spec` | `ApplicationSpec`, `WindowSpec`, `GraphicsSpec`, `UISpec`, `FontSpec` |
| `appshell.platform` | `HeadlessWindow`; `appshell.platform.glfw.GlfwWindow`; `imgui_backend.UIBackend` for backend authors |
| `appshell.storage` | `Settings`, a dataclass base for user preferences saved as JSON |
| `appshell.log`, `appshell.filedialog` | logging helpers; the operating system's file dialogs, blocking |
| `appshell.ui` | the UI kit: `UI`, `Panel`, `imgui`, and the modules `widgets`, `appearance`, `themes`, `icons`, `chrome`, `panels`, `dialogs`, `notifications`, `shortcuts`, `dragdrop` |

`appshell.storage` and `appshell.ui` load on first use. An application can remember its
window placement with the UI disabled without loading either module.

```python
from appshell import Application, ApplicationSpec, Layer
from appshell.core.event import KeyPressEvent, on
from appshell.core.input import Key
from appshell.platform import HeadlessWindow

class Editor(Layer):
    @on(KeyPressEvent)
    def key(self, event):
        if event.key == Key.ESCAPE:
            self.app.request_close()
            return True

spec = ApplicationSpec(name="Editor", window_class=HeadlessWindow, remember_window=False)
spec.ui.enabled = False
app = Application(spec)
app.push_layer(Editor)
app.window.post(KeyPressEvent(Key.ESCAPE))
app.run(max_frames=3)
```

## The idea

| Concept (C++ series) | Here |
| --- | --- |
| Core vs. App: reusable engine code, thin `main()` | `appshell` is the core; your layers are the app; `main()` configures, pushes layers, calls `run()` |
| `Application` owns the window and the loop, one instance, global access | `appshell.Application`, `Application.get()`; inside a layer `self.app` |
| `ApplicationSpecification`, `WindowSpecification` | `ApplicationSpec` → `WindowSpec` (→ `GraphicsSpec`), `UISpec` (→ `FontSpec`): dataclasses with defaults, `to_dict` / `from_dict` |
| `Window` wraps GLFW, knows nothing about the application | `appshell.core.Window` (abstract), `GlfwWindow`, `HeadlessWindow`; reports through an event callback |
| `Layer` with `OnEvent` / `OnUpdate` / `OnRender` | `appshell.Layer`: `on_attach`, `on_detach`, `on_event`, `on_update(dt)`, `on_render`, `on_ui_render`, `on_suspend`, `on_resume` |
| Layer stack, overlays on top | `appshell.core.LayerStack`: `push_layer`, `push_overlay` |
| `TransitionTo<T>()`, deferred to a safe point | `layer.transition_to(Other, *args)`; every stack change waits for the start of the next frame |
| Suspending a layer instead of destroying it | `layer.suspend_to(Other)`, later `other.transition_to(that_instance)` |
| Events, `EventDispatcher`, `Handled` stops propagation | `appshell.core.event`: event classes, `EventDispatcher`, `@on(Type)`, `match`; returning `True` consumes |
| Event queue for other threads | `app.queue_event(event)`, `app.defer(func)`, `app.run_in_background(func, on_done=...)` |

What changed on the way to Python:

- **Lifetime is explicit.** There is no RAII: a layer creates its resources in `on_attach`
  (the window and OpenGL exist by then) and releases them in `on_detach`. Layers pushed
  before `run()` are only recorded; nothing attaches before the window exists.
- **An event's type is its class.** No `EventType` enum and no `GetStaticType`: `isinstance`,
  `match event:` and `@on(KeyPressEvent)` do the dispatching. Your own events are
  dataclasses deriving from `appshell.core.event.Event`.
- **Updates run top to bottom**, like events (the topmost layer decides first); rendering runs
  bottom to top, so overlays draw last. Attaching is bottom to top, detaching the reverse.
- **Polling is built from events**, so `appshell.core.input.Input` works with any window backend.

### One frame

```
deferred calls   (layer pushes/pops/transitions, calls from other threads, timers)
poll events      -> each event: Input, then UI shortcuts / UI capture, then layers top to bottom
on_update(dt)    top to bottom; every layer updates before any layer renders
clear, on_render bottom to top; OpenGL into the window's framebuffer
UI frame         chrome and panels -> on_ui_render bottom to top -> dialogs and toasts
present
```

The window is created hidden and shown after two frames, so it never flashes empty. While
the user drags the window border the OS blocks the event pump; frames keep being drawn from
the window's refresh callback (`WindowSpec.redraw_on_resize`).

## Layers

```python
import appshell
from appshell.core.input import Input, Key


class Game(appshell.Layer):
    def __init__(self, level):              # plain constructor: no window yet
        self.level = level

    def on_attach(self):                    # window and OpenGL exist: create resources
        self.program = self.app.window.gl.program(vertex_shader=VS, fragment_shader=FS)

    def on_detach(self):                    # release them
        self.program.release()

    def on_update(self, dt):
        if self.player_died:
            self.transition_to(GameOver, score=self.score)      # replaces this layer next frame
        elif Input.is_key_pressed(Key.P):
            self.suspend_to(PauseMenu, self)                    # this layer stays alive, frozen

    def on_render(self): ...


app.push_layer(Game, level=1)       # a class plus constructor arguments, or an instance
app.push_overlay(DebugOverlay)      # above every layer, whenever it was pushed
app.get_layer(Game)                 # look one up by class
```

`transition_to` and `suspend_to` return the new layer's instance. A suspended layer gets
`on_suspend`, receives no events or updates, and is resumed (`on_resume`, state intact) when
something transitions back to that instance. Everything still in the stack, suspended layers
included, is detached at shutdown, also when a layer raised.

## Events

```python
import appshell
from appshell.core.event import (
    EventDispatcher, FileDropEvent, KeyPressEvent, MouseScrollEvent, WindowCloseEvent, WindowResizeEvent, on,
)
from appshell.core.input import Key


class Editor(appshell.Layer):
    # 1. Marked methods: the default on_event calls them for their types.
    @on(KeyPressEvent)
    def key(self, event):
        if event.key == Key.S and event.ctrl:
            self.save()
            return True                     # consumed: layers below never see it

    @on(WindowCloseEvent)
    def closing(self, event):
        if self.unsaved:
            self.ui.dialogs.confirm("Discard changes?", on_yes=self.app.stop)
            return True                     # consuming a close request keeps the window open


class Overlay(appshell.Layer):
    # 2. One function with pattern matching, or 3. the classic dispatcher.
    def on_event(self, event):
        match event:
            case MouseScrollEvent(dy=dy):
                self.zoom(dy)
                return True
            case FileDropEvent(paths=paths):
                self.open(paths)
        dispatcher = EventDispatcher(event)
        dispatcher.dispatch(WindowResizeEvent, self.resized)
        return event.handled
```

Built in: `WindowClose/Resize/Move/Focus/Minimize/Maximize/ContentScale`, `FileDrop`,
`KeyPress` (with `repeat`), `KeyRelease`, `TextInput`, `MouseMove`, `MouseScroll`,
`MouseButtonPress/Release`, all in `appshell.core.event` (`from appshell.core import event`
then `event.KeyPressEvent` works too). Each has a `category` for coarse filtering
(`event.in_category(EventCategory.MOUSE)`).

Layers talk to each other the same way: `self.raise_event(ScoreChanged(10))` sends your own
event through the stack now; `app.queue_event(...)` at the start of the next frame, from any
thread. `app.request_close()` raises a `WindowCloseEvent` like the close button does.

For state rather than moments, poll: `Input.is_key_down(Key.W)` (from `appshell.core.input`), `is_key_pressed`
(this frame only), `mouse_position()`, `mouse_delta()`, `scroll()`, `set_cursor_mode(...)`.

## Work off the main thread

```python
self.app.run_in_background(export, path, on_done=self.exported, on_error=self.failed)
self.app.defer(self.refresh)                 # next frame, on the main thread; safe from any thread
self.app.defer(self.autosave, delay=60.0)    # a one-shot timer
```

`on_done(result)` and `on_error(exception)` run on the main thread, where touching layers,
the UI and OpenGL is allowed.

## The UI kit

`app.ui` exists when `spec.ui.enabled` (the default). It runs the ImGui frame and draws the
chrome around your layers' own `on_ui_render`; everything in it is optional (`UISpec`).

```python
import appshell
from appshell.ui import Panel, icons, imgui, panels, widgets

class Outline(Panel):
    title, icon, dock = "Outline", icons.LIST, "left"      # slots: left, right, top, bottom, center; None floats

    def draw(self):
        widgets.section("Document")
        widgets.label("Name")                               # form row: label column, field fills the rest
        _, self.name = imgui.input_text("##name", self.name)
        if widgets.primary_button("Apply"):
            self.ui.notify("Applied", "success")            # self.ui: the running app.ui

class EditorLayer(appshell.Layer):
    def on_attach(self):
        u = self.ui
        self.outline = u.panels.add(Outline())
        u.panels.add(panels.LogPanel())                     # shows appshell.log output
        save = u.shortcuts.add("Ctrl+S", "Save", self.save, owner=self, allow_while_typing=True)
        u.menus.add("File", lambda: save.menu_item(), owner=self)
        u.statusbar.add_text(lambda: f"{self.app.fps:.0f} fps", side="right", owner=self)

    def on_detach(self):
        self.ui.panels.remove(self.outline)
        for registry in (self.ui.shortcuts, self.ui.menus, self.ui.statusbar):
            registry.remove_all(self)
```

In the list below `ui` is the running `app.ui` (or `self.ui` in a layer or panel); the
classes behind it are in `appshell.ui.chrome`, `panels`, `dialogs`, `notifications` and
`shortcuts`.

- **Title bar and menus** (`ui.menus`, `ui.titlebar`): menus are registered, so several
  layers can contribute; `order` sorts them. With a custom title bar they sit in it, next to
  the logo (`UISpec.logo`, else the window icon), the window title and the caption buttons;
  otherwise in a menu bar under the OS title bar. A "Window" menu listing the panels appears
  by itself (`UISpec.window_menu`).
- **Dock space and panels** (`ui.dock`, `ui.panels`): the first run (and *Reset Layout*)
  builds the default layout from the panels' slots and `ui.dock.ratios`; after that the
  user's arrangement is saved in the user directory. `ui.dock.builder` takes a function for
  layouts the slots can't express. Windows you draw yourself with `imgui.begin` dock too
  (`ui.dock.assign("Title", "bottom")` gives them a default slot).
- **Look**: `ui.theme = "light"`, `ui.scale = 1.5` (0 follows the monitor), `ui.accent = (r, g, b)`;
  all take effect at the next frame and never compound. Built-in themes: `dark`, `light`,
  `midnight`, and ImGui's own three. A theme is a dozen colours, registered with
  `themes.register(themes.Theme(name="forest", ...))` (`from appshell.ui import themes`).
  Fonts are rebuilt at the effective scale instead of being stretched; read
  `ui.fonts.regular / bold / title / mono` each time you use them. Font Awesome 6 is merged into every font: `f"{icons.SAVE}  Save"`.
- **Feedback**: `ui.notify("Saved", "success")` (toast), `ui.status("Ready")` (status bar
  message), `ui.dialogs.message / confirm / ask / prompt / custom` (modal, queued, answered
  through callbacks; Enter picks the primary button, Escape the last).
  Dialogs stay inside the main window unless told otherwise: `dialog.detachable = True` (or
  `ui.dialogs.detachable = True` for all) lets the user drag one out into its own OS window,
  where it is still modal. For something that shouldn't block at all, use a floating panel
  (`dock = None`), like the showcase's Preferences.
- **File dialogs**: `ui.dialogs.open_file / open_files / save_file / pick_folder` show the
  operating system's own; see [File dialogs](#file-dialogs).
- **Shortcuts** (`ui.shortcuts`): one registry dispatches them, labels menu items
  (`shortcut.menu_item()`) and fills the cheat sheet (F1). `scope="Outline"` limits one to
  while that panel has focus. A shortcut that runs consumes its key press.
- **Widgets** (`appshell.ui.widgets`): `icon_button`, `toggle_button`, `primary_button`,
  `danger_button`, `toggle`, `search_box`, `label`, `section`, `heading`, `badge`,
  `help_marker`, `empty_state`, `spinner`, `progress_bar`, `ellipsize`, the context managers
  `font`, `colors`, `style`, `disabled`. `appshell.ui.appearance` has sizes in `em()`, palette
  colours with `color("warning")`, `accent()` and `fonts`; `appshell.ui.dragdrop` drags
  Python objects.

### The UI and your own rendering

The middle of the dock space is see-through (`UISpec.dock_passthrough`): what layers draw in
`on_render` shows there, and `ui.content_rect` is that rectangle (see `examples/showcase.py`).
While the cursor is over a panel, or the user types in a field, mouse and key events are kept
from layers (`UISpec.block_events`); releases always pass. A panel that displays the layer's
own rendering calls `ui.allow_events()` each frame it is hovered to get them anyway.
`ui.wants_mouse / wants_keyboard / wants_text` tell the same story to polling code.

## File dialogs

Picking a file to open, several, where to save, or a folder is the operating system's job:
its dialog knows the user's places and looks like every other program's.

```python
class EditorLayer(appshell.Layer):
    def open(self):
        self.ui.dialogs.open_file("Open Image", self.load,
                                  filters=[("Images", "*.png *.jpg"), ("All files", "*")])

    def load(self, path):               # a pathlib.Path; not called when the user cancels
        ...

self.ui.dialogs.open_files("Add Files", self.add)                   # gets a list of paths
self.ui.dialogs.save_file("Export", self.export, name="scene.json", filters=[("JSON", "*.json")])
self.ui.dialogs.pick_folder("Project Folder", self.set_folder, folder=self.project)
```

They are asked for like the other dialogs and wait in the same queue. The answer comes
through the callback, on the main thread; `on_cancel` is called instead when the user backs
out. `folder` is where the dialog starts (left out: where the user was last), and a filter
is a label with patterns, bare extensions included (`("Images", "png jpg")`). The
application keeps running while the dialog is up, dimmed and not taking input.

`appshell.filedialog` has the same four as plain functions that block and return the path
(`None`, or an empty list, when cancelled), for scripts and for applications without the UI
kit, which run them on a worker thread so the loop goes on:

```python
path = appshell.filedialog.save_file("Export", name="scene.json")
self.app.run_in_background(appshell.filedialog.open_file, "Load Level", on_done=self.load)
```

On Windows these are the Explorer dialogs, modal to the application's window. On macOS and
Linux they go through portable-file-dialogs, which comes with `imgui-bundle` and asks the
desktop (osascript; zenity or kdialog, one of which must be installed); like everything
else there, that path is untested so far.

## Settings and files

```python
from dataclasses import dataclass, field

from appshell import ApplicationSpec
from appshell.core import paths
from appshell.storage import Settings

@dataclass
class MySettings(Settings):
    theme: str = "dark"
    recent: list[str] = field(default_factory=list)

spec = ApplicationSpec(name="My App")
spec.window.icon = paths.resource_path("assets", "icon.png")
settings = MySettings.load(spec.name)    # defaults if settings.json is missing or unreadable
spec.ui.theme = settings.theme

# When the user changes the theme:
settings.theme = "light"
settings.save()
```

`paths.user_dir(name)` is `%APPDATA%/name` on Windows, `~/Library/Application Support/name`
on macOS, `$XDG_CONFIG_HOME/name` elsewhere. The window's size, position and maximized state
(`window.json`) and the panel layout (`layout.ini`) live there too. Set the `APPSHELL_HOME`
environment variable to change the base directory, e.g. in tests. Use
`paths.user_dir(name, create=False)` to look up the directory without creating it.

`spec.user_dir` sets the complete directory for window placement and layout.
Settings can load before the application exists, so `MySettings.load(name)` always
uses the default per-user location. To share an explicit override, pass
`MySettings.load(path=Path(spec.user_dir) / "settings.json")` when `spec.user_dir` is set
(`Path` comes from `pathlib`).

`appshell.log` has two loggers, `"appshell"` (the package) and `"app"` (yours:
`appshell.log.info(...)`); `appshell.log.init("INFO", file=...)` prints them, coloured by level.

## Custom title bar

Drawing the title bar yourself needs the OS to ask the application where the draggable area
is. Stock GLFW can't; the `glfw-extended` package ships a GLFW build that can, for Windows,
and is installed with appshell there. So on Windows an application with the UI kit gets the
custom title bar out of the box (`WindowSpec.custom_titlebar = None`, the default, means
"whenever possible"; `False` keeps the OS one). On other platforms, or if you copied the
package without installing `glfw-extended`, the OS title bar is used and the menus move to
a menu bar. Nothing else changes.

One rule: **import `appshell` before `imgui_bundle`**. A process uses whichever `glfw3` library
is loaded first, and `imgui_bundle` ships a stock one. (`from appshell.ui import imgui` is the
easy way to get it right.) Imported the wrong way round, the application still runs, with the
OS title bar.

## Rendering

`app.window.gl` is a `moderngl` context (also `moderngl.get_context()`), OpenGL 3.3 core by
default (`GraphicsSpec`). In `on_render` the window's framebuffer is bound, sized and cleared
to `WindowSpec.clear_color` (default: the theme's backdrop). `app.screenshot(path)` saves the
next frame. A different windowing library plugs in as an `appshell.core.Window` subclass
(`ApplicationSpec.window_class`); its ImGui binding derives from
`appshell.platform.imgui_backend.UIBackend`.

## Testing

`appshell.platform.HeadlessWindow` runs the whole loop, UI frames included, without a window or a GPU:

```python
import appshell
from appshell.core.event import KeyPressEvent
from appshell.core.input import Key
from appshell.platform import HeadlessWindow

spec = appshell.ApplicationSpec(name="Test", window_class=HeadlessWindow)
app = appshell.Application(spec)
layer = app.push_layer(MyLayer)
app.window.post(KeyPressEvent(Key.ENTER))    # as if the OS had sent it
app.run(max_frames=3)
```

This package's own tests:

```bash
python -m pytest              # headless, about a second
python -m pytest -m window    # also opens real windows for a moment (examples, placement, title bar)
```

## Freezing

With PyInstaller on Windows, include the package fonts, the GLFW library and any
application resources. For example, to ship the icon from the settings example:

```bash
pyinstaller app.py --collect-data appshell --collect-binaries glfw_extended --add-data "assets/icon.png:assets"
```

From source, `paths.resource_path("assets", "icon.png")` looks beside the main script.
In a frozen app it first checks `assets/icon.png` beside the executable (`paths.app_home()`).
Remove that file to use the bundled copy under `paths.app_root()` again. If neither file
exists, the function still returns the bundle path.

The UI uses `appshell.core.paths.data_path` for the package's own fonts. External
application files cannot override them. If you copied the `appshell/` folder into your
project, use `--add-data "path/to/appshell/data:appshell/data"` in place of
`--collect-data appshell`.

## Layout

```
appshell/
  _atomic_file.py  atomic text replacement for window placement and settings
  core/          the application model: application, clock, layer, layer stack, window contract
    event/       event base and dispatch, keyboard, mouse and window events (one public namespace)
    input.py     polling, and the Key, Mod, MouseButton and CursorMode codes
    paths.py     application, bundle, package data and per-user locations
    spec.py      ApplicationSpec, WindowSpec, GraphicsSpec, UISpec, FontSpec
  platform/      headless.py, imgui_backend.py (shared UIBackend), glfw/ (window + ImGui backend)
  storage.py     Settings base class and JSON persistence
  filedialog/    the blocking calls, the shared native implementation, Windows and portable adapters
  log.py         loggers and LogBuffer
  ui/            _session (app.ui), dialogs, notifications, shortcuts, themes, appearance (fonts and
                 scale), widgets, icons, dragdrop
    chrome/      titlebar (with MenuBar), statusbar, dock
    panels/      base (Panel, FunctionPanel, PanelManager), log_panel
  data/fonts/    Noto Sans (SIL OFL 1.1), Font Awesome 6 Free Solid (SIL OFL 1.1); licenses beside them
examples/        hello, layers_demo, showcase
tests/
```

A new panel goes in `ui/panels/`, a new widget in `ui/widgets.py`, and a new window event in
`core/event/_window.py`, exported from `core/event/__init__.py`.

## License

MIT. The bundled fonts (Noto Sans, Font Awesome 6 Free Solid) are under the SIL Open Font
License 1.1; their license texts ship beside them in `appshell/data/fonts`.
