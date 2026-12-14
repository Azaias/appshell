"""
The UI kit on the headless window: real ImGui frames, nothing presented. Input reaches ImGui
by adding events to its IO, the way a platform backend does.
"""
import pytest

import appshell
from appshell import ui
from appshell.core.event import KeyPressEvent, MouseButtonPressEvent, TextInputEvent
from appshell.core.input import Key, Mod, MouseButton
from appshell.platform import HeadlessWindow
from appshell.storage import paths
from appshell.ui import imgui
from appshell.ui.shortcuts import parse_chord


class Script(appshell.Layer):
    """ Runs `steps[frame]()` in on_update and counts the key presses that reach layers. """

    def __init__(self, steps: dict, draw=None):
        self.steps = steps
        self.draw = draw
        self.keys = []
        self.clicks = []

    def on_update(self, dt):
        step = self.steps.get(self.app.frame)
        if step is not None:
            step()

    def on_ui_render(self):
        if self.draw is not None:
            self.draw()

    def on_event(self, event):
        if isinstance(event, KeyPressEvent):
            self.keys.append(event.key)
        elif isinstance(event, MouseButtonPressEvent):
            self.clicks.append((event.x, event.y))


def test_ui_runs_headless_and_cleans_up(make_app):
    frames = []

    def draw():
        imgui.begin("Window")
        ui.widgets.section("Section")
        ui.widgets.label("Label")
        imgui.button("x")
        ui.widgets.toggle("Toggle", True)
        ui.widgets.badge("badge")
        ui.widgets.spinner()
        ui.widgets.progress_bar(0.5, "half")
        ui.widgets.search_box("search", "text")
        ui.widgets.empty_state(ui.icons.FOLDER, "Empty", "Nothing here")
        imgui.end()
        frames.append(app.ui.fonts.regular is not None)

    app = make_app(ui=True)
    app.push_layer(Script({}, draw))
    assert app.ui.backdrop_color == (*ui.themes.rgb(ui.themes.DARK.backdrop), 1.0)     # known before the window
    app.run(max_frames=3)
    assert frames == [True, True, True]
    assert not app.ui.is_active and ui.appearance.fonts.regular is None        # the context is gone, and so are its fonts


def test_panels_are_drawn_and_tracked(make_app):
    log = []

    class Outline(ui.Panel):
        title = "Outline"
        dock = "left"

        def on_attach(self):
            log.append("attach")

        def on_detach(self):
            log.append("detach")

        def draw(self):
            log.append(f"draw {app.frame}")

    app = make_app(ui=True)
    panels = app.ui.panels
    outline = panels.add(Outline)
    assert outline.ui is app.ui and panels.get("Outline") is outline and panels.get(Outline) is outline
    with pytest.raises(ValueError):
        panels.add(Outline())                       # titles identify panels

    @panels.panel("Stats", dock="right", closable=False)
    def stats():
        log.append("stats")

    assert len(panels) == 2 and panels.get("Stats").closable is False
    with pytest.raises(TypeError):
        panels.panel("Bad", no_such_option=1)(lambda: None)

    def close():
        outline.open = False

    app.push_layer(Script({2: close, 3: outline.focus}))
    app.run(max_frames=3)
    assert [entry for entry in log if entry.startswith("draw")] == ["draw 1", "draw 3"]     # closed in frame 2
    assert log.count("stats") == 3
    assert log[0] == "attach" and log[-1] == "detach"       # detached when the UI shut down
    assert outline.ui is None


def test_look_changes_take_effect_on_the_next_frame(make_app):
    seen = {}
    app = make_app(ui=True)

    def change():
        app.ui.theme = "light"
        app.ui.scale = 1.5
        app.ui.accent = (1.0, 0.0, 0.0)
        seen["during"] = (app.ui.palette.name, app.ui.fonts.size)       # not yet

    def look():
        seen["after"] = (app.ui.palette.name, app.ui.fonts.size, app.ui.palette.accent, app.ui.palette.dark)

    app.push_layer(Script({1: change, 2: look}))
    app.run(max_frames=2)
    assert seen["during"] == ("dark", 16.0)
    assert seen["after"] == ("light", 24.0, (1.0, 0.0, 0.0), False)
    with pytest.raises(KeyError):
        app.ui.theme = "no such theme"
    assert app.ui.theme == "light"


def test_custom_themes(make_app):
    ui.themes.register(ui.themes.Theme(
        name="forest", dark=True, text="#DDE5DC", text_dim="#7F8C7E", window="#1B211C", chrome="#141915",
        backdrop="#101411", popup="#222A23", border="#2F3A30", border_soft="#283229",
        frame=("#263027", "#2E3A2F", "#364437"), button=("#2A352B", "#354236", "#404F41"), accent=(0.36, 0.78, 0.47)))
    spec = appshell.ApplicationSpec(name="Themed", window_class=HeadlessWindow)
    spec.ui.theme = "forest"
    app = appshell.Application(spec)
    colours = {}

    def read():
        colours["window"] = tuple(imgui.get_style().color_(imgui.Col_.window_bg.value))
        colours["old"] = app.ui.palette.name

    app.push_layer(Script({1: read}))
    app.run(max_frames=1)
    assert colours["old"] == "forest"
    assert colours["window"] == pytest.approx((*ui.themes.rgb("#1B211C"), 1.0))
    assert {"dark", "light", "midnight", "forest"} <= set(ui.themes.names())


def test_parse_chord():
    assert parse_chord("Ctrl+S") == (Key.S, True, False, False)
    assert parse_chord("ctrl + shift + alt + f5") == (Key.F5, True, True, True)
    assert parse_chord("Delete") == (Key.DELETE, False, False, False)
    assert parse_chord("Ctrl+,") == (Key.COMMA, True, False, False)
    assert parse_chord("Ctrl++") == (Key.EQUAL, True, False, False)
    assert parse_chord("Alt+1") == (Key.NUM_1, False, False, True)
    assert parse_chord("Esc")[0] is Key.ESCAPE
    for bad in ("Ctrl+", "Ctrl+Nope", ""):
        with pytest.raises(ValueError):
            parse_chord(bad)


def test_shortcuts_run_before_layers_and_respect_scopes(make_app):
    fired = []
    app = make_app(ui=True)
    shortcuts = app.ui.shortcuts
    save = shortcuts.add("Ctrl+S", "Save", lambda: fired.append("save"))
    shortcuts.add("Delete", "Delete", lambda: fired.append("panel delete"), scope="Outline")
    shortcuts.add("Delete", "Delete", lambda: fired.append("global delete"))
    shortcuts.add(Key.F5, "Refresh", lambda: fired.append("refresh"), enabled=lambda: False)
    assert save.keys == "Ctrl+S" and [s.description for s in shortcuts.by_scope()["Outline"]] == ["Delete"]

    window = app.window

    def press(key, mods=Mod.NONE, repeat=False):
        return lambda: window.post(KeyPressEvent(key, mods, repeat))

    def scoped():
        shortcuts.activate("Outline")           # what a focused panel does every frame
        window.post(KeyPressEvent(Key.DELETE))

    script = app.push_layer(Script({
        1: press(Key.S, Mod.CTRL),
        2: press(Key.S),                        # no modifier: not the shortcut
        3: press(Key.DELETE),                   # the scope is not active: the global one
        4: scoped,                              # still frame 4's presses come with frame 5's poll
        5: press(Key.F5),                       # disabled: falls through to the layers
        6: press(Key.S, Mod.CTRL, repeat=True),
        7: press(Key.F1),
    }))
    app.run(max_frames=9)
    assert fired == ["save", "global delete", "panel delete"]
    assert script.keys == [Key.S, Key.F5, Key.S]                    # only what no shortcut took
    assert shortcuts.window.open is True                            # F1 opens the cheat sheet
    shortcuts.remove(save)
    assert "Ctrl+S" not in [s.keys for s in shortcuts]


def test_typing_keeps_keys_from_layers_and_shortcuts(make_app):
    fired = []
    app = make_app(ui=True)
    app.ui.shortcuts.add("Ctrl+S", "Save", lambda: fired.append("save"), allow_while_typing=True)
    app.ui.shortcuts.add("Delete", "Delete", lambda: fired.append("delete"))
    state = {"text": "", "typing": []}

    def draw():
        imgui.begin("Form")
        if app.frame == 1:
            imgui.set_keyboard_focus_here()
        _, state["text"] = imgui.input_text("##name", state["text"])
        imgui.end()
        state["typing"].append(app.ui.wants_text)

    def keys():
        app.window.post(KeyPressEvent(Key.A))
        app.window.post(KeyPressEvent(Key.DELETE))
        app.window.post(KeyPressEvent(Key.S, Mod.CTRL))
        app.window.post(TextInputEvent("a"))

    script = app.push_layer(Script({4: keys}, draw))
    app.run(max_frames=6)
    assert state["typing"][-1] is True
    assert fired == ["save"]                    # Delete belongs to the text field while typing
    assert script.keys == []


def test_mouse_goes_to_the_ui_only_where_the_ui_is(make_app):
    app = make_app(ui=True)

    def draw():
        imgui.set_next_window_pos(imgui.ImVec2(100, 100))
        imgui.set_next_window_size(imgui.ImVec2(200, 200))
        imgui.begin("Floating", None, imgui.WindowFlags_.no_docking.value)
        imgui.end()

    def hover(x, y):
        return lambda: imgui.get_io().add_mouse_pos_event(x, y)

    def click(x, y):
        return lambda: app.window.post(MouseButtonPressEvent(x, y, MouseButton.LEFT))

    script = app.push_layer(Script({
        1: hover(150, 150), 3: click(150, 150),         # over the window: the UI's
        4: hover(700, 400), 6: click(700, 400),         # over the empty dock space: passes through
    }, draw))
    wants = {}
    app.push_overlay(Script({4: lambda: wants.update(over=app.ui.wants_mouse),
                             7: lambda: wants.update(away=app.ui.wants_mouse)}))
    app.run(max_frames=8)
    assert wants == {"over": True, "away": False}
    assert script.clicks == [(700, 400)]

    # With blocking off, layers get everything.
    app = make_app(ui=True)
    app.ui.block_events = False
    script = app.push_layer(Script({1: hover(150, 150), 3: click(150, 150)}, draw))
    app.run(max_frames=5)
    assert script.clicks == [(150, 150)]


def test_dialogs_queue_and_answer(make_app):
    answers = []
    app = make_app(ui=True)
    dialogs = app.ui.dialogs

    def key(which, down):
        return lambda: imgui.get_io().add_key_event(which, down)

    def ask():
        dialogs.confirm("First?", "Really?", on_yes=lambda: answers.append("yes 1"), on_no=lambda: answers.append("no 1"))
        dialogs.confirm("Second?", on_yes=lambda: answers.append("yes 2"), on_no=lambda: answers.append("no 2"))
        dialogs.prompt("Name", "Name", on_submit=lambda text: answers.append(f"name {text}"), value="abc")

    blocked = app.push_layer(Script({
        1: ask,
        4: key(imgui.Key.enter, True), 5: key(imgui.Key.enter, False),          # Enter: the primary button
        8: key(imgui.Key.escape, True), 9: key(imgui.Key.escape, False),        # Escape: the last button
        10: lambda: app.window.post(KeyPressEvent(Key.A)),                      # a dialog is modal for layers too
        12: key(imgui.Key.enter, True), 13: key(imgui.Key.enter, False),        # submits the prompt
    }))
    titles = {}
    app.push_overlay(Script({3: lambda: titles.update(first=dialogs.current.title),
                             7: lambda: titles.update(second=dialogs.current.title),
                             11: lambda: titles.update(third=dialogs.current.title)}))
    app.run(max_frames=16)
    assert titles == {"first": "First?", "second": "Second?", "third": "Name"}
    assert answers == ["yes 1", "no 2", "name abc"]
    assert not dialogs.is_open and blocked.keys == []


def test_menus_and_status_bar_registries(make_app):
    app = make_app(ui=True)
    menus, bar = app.ui.menus, app.ui.statusbar
    owner = object()
    drawn = []
    menus.add("Help", lambda: None, order=1000)
    menus.add("File", lambda: None, owner=owner)
    menus.add("Edit", lambda: None, owner=owner)
    menus.add_widget(lambda: drawn.append("widget"), owner=owner)
    assert [entry.label for entry in menus] == ["File", "Edit", "", "Window", "Help"]
    assert not next(entry for entry in menus if entry.label == "Window").shown      # no panels: no Window menu

    assert not bar.visible                      # nothing in it yet
    bar.add_text(lambda: "ready", owner=owner)
    bar.add_text("right", side="right", owner=owner)
    bar.add(lambda: drawn.append("status"), owner=owner)
    with pytest.raises(ValueError):
        bar.add(lambda: None, side="middle")
    assert bar.visible

    heights = []
    app.push_layer(Script({3: lambda: heights.append((bar.height, app.ui.content_rect))}))
    app.run(max_frames=3)
    assert "widget" in drawn and "status" in drawn
    height, rect = heights[0]
    assert height > 0
    assert rect[1] > 0 and rect[1] + rect[3] <= 720 - height + 1        # between the menu bar and the status bar

    menus.remove_all(owner)
    bar.remove_all(owner)
    assert [entry.label for entry in menus] == ["Window", "Help"]
    menus.remove("Help")
    assert [entry.label for entry in menus] == ["Window"]


def test_content_rect_excludes_docked_panels(make_app):
    app = make_app(ui=True)
    app.ui.panels.add(ui.panels.FunctionPanel("Left", lambda: None, dock="left"))
    app.ui.panels.add(ui.panels.FunctionPanel("Bottom", lambda: None, dock="bottom"))
    rects = []
    app.push_layer(Script({3: lambda: rects.append(app.ui.content_rect)}))
    app.run(max_frames=3)
    x, y, width, height = rects[0]
    assert x == pytest.approx(1280 * 0.20, abs=8)           # the left slot's share of the window
    assert width == pytest.approx(1280 * 0.80, abs=8)
    assert 0 < height < 720 * 0.8


def test_notifications_stack_and_expire(make_app, monkeypatch):
    from appshell.ui import notifications as module
    now = [100.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: now[0])
    toasts = module.Notifications()
    toasts.notify("one")
    toasts.notify("two", "error")
    toasts.notify("two", "error")               # the same again: restarted, not stacked
    toasts.notify("three", "no such kind")
    assert [(t.message, t.kind, t.duration) for t in toasts.toasts] == [
        ("one", "info", 3.0), ("two", "error", 6.0), ("three", "info", 3.0)]
    assert toasts.toasts[0].alpha(100.0) == 0.0 and toasts.toasts[0].alpha(101.0) == 1.0
    for index in range(10):
        toasts.notify(f"more {index}")
    assert len(toasts.toasts) == 5              # the oldest fall off

    app = make_app(ui=True)
    app.ui.notify("hello", "success")
    app.ui.status("saved", "success")

    def later():
        now[0] += 10.0

    app.push_layer(Script({2: later}))
    app.run(max_frames=3)
    assert app.ui.notifications.toasts == []


def test_layout_is_remembered_between_runs(make_app):
    def run_once():
        app = make_app(ui=True, name="Layout")
        app.ui.panels.add(ui.panels.FunctionPanel("Left", lambda: None, dock="left"))
        built = []
        app.push_layer(Script({2: lambda: built.append(dict(app.ui.dock._nodes))}))
        app.run(max_frames=2)
        return built[0]

    first = run_once()
    assert set(first) == {"left", "center"}                 # no saved layout: the default one was built
    assert (paths.user_dir("Layout") / "layout.ini").read_text().count("Left") >= 1
    assert run_once() == {}                                 # the saved layout was loaded instead


def test_a_layer_failing_in_the_ui_leaves_a_usable_process(make_app):
    class Broken(appshell.Layer):
        def on_ui_render(self):
            imgui.begin("Left open")
            raise RuntimeError("ui boom")

    app = make_app(ui=True)
    app.push_layer(Broken)
    with pytest.raises(RuntimeError, match="ui boom"):
        app.run()
    assert appshell.Application.instance() is None

    app = make_app(ui=True)                     # a new application starts cleanly afterwards
    app.run(max_frames=2)
    assert app.frame == 2
