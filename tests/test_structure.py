"""
The package's shape: the public names of each namespace, what a fresh import loads, and which
parts may import which.
"""
import ast
import importlib
import importlib.util
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

import appshell
from appshell import core
from appshell.core import event

PACKAGE = Path(appshell.__file__).parent
ROOT = PACKAGE.parent
HEAVY = ("imgui_bundle", "appshell.ui", "moderngl")
APPLICATION_IMPORTS = ("appshell.core._application", "appshell.core.Application", "appshell.Application")


def run_python(code: str) -> str:
    """ Run `code` in a fresh interpreter from the repository root; returns its output. """
    result = subprocess.run([sys.executable, "-c", textwrap.dedent(code)], cwd=ROOT, capture_output=True,
                            text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


# ---------- Public names ---------- #
def test_the_export_lists():
    assert appshell.__all__ == [
        "Application", "ApplicationSpec", "Layer", "__version__",
        "core", "filedialog", "log", "platform", "storage",
    ]
    assert core.__all__ == [
        "Application", "ApplicationSpec", "Layer", "LayerStack", "Clock", "Window",
        "event", "input", "paths", "spec",
    ]
    assert appshell.storage.__all__ == ["Settings"]
    assert event.__all__ == [
        "Event", "EventCategory", "EventDispatcher", "on",
        "KeyEvent", "KeyPressEvent", "KeyReleaseEvent", "TextInputEvent",
        "MouseEvent", "MouseMoveEvent", "MouseScrollEvent", "MouseButtonEvent",
        "MouseButtonPressEvent", "MouseButtonReleaseEvent",
        "WindowEvent", "WindowCloseEvent", "WindowResizeEvent", "WindowMoveEvent",
        "WindowFocusEvent", "WindowMinimizeEvent", "WindowMaximizeEvent",
        "WindowContentScaleEvent", "FileDropEvent",
    ]
    ui = importlib.import_module("appshell.ui")
    assert ui.__all__ == [
        "UI", "Panel", "imgui",
        "appearance", "chrome", "dialogs", "dragdrop", "icons", "notifications",
        "panels", "shortcuts", "themes", "widgets",
    ]
    for module in (appshell, core, event, appshell.storage, ui):
        assert all(hasattr(module, name) for name in module.__all__)


def test_only_the_listed_names_are_public():
    def public(module):
        return {name for name in dir(module) if not name.startswith("_")}

    assert public(appshell) == set(appshell.__all__) - {"__version__"} | {"ui"}
    assert public(core) == set(core.__all__)
    assert public(event) == set(event.__all__)
    for name in ("keyboard", "mouse", "window", "dataclass", "TypeVar"):
        assert not hasattr(event, name)
    ui = importlib.import_module("appshell.ui")
    assert public(ui) == set(ui.__all__)


def test_the_old_spellings_are_gone():
    for name in ("KeyPressEvent", "Key", "Input", "events", "get_app", "get_window", "Clock", "LayerStack",
                 "Window", "HeadlessWindow", "Settings", "paths", "user_dir", "WindowSpec"):
        assert not hasattr(appshell, name), name
    assert not hasattr(core, "KeyPressEvent") and not hasattr(core, "make_layer")
    ui = importlib.import_module("appshell.ui")
    for name in ("primary_button", "font", "colors", "em", "accent", "Theme", "UIBackend", "LogPanel",
                 "MenuBar", "Dialogs", "Toast", "parse_chord"):
        assert not hasattr(ui, name), name
    for old in ("appshell.core.events", "appshell.core.application", "appshell.settings",
                "appshell.storage.paths", "appshell.storage.settings", "appshell.storage._jsonfile",
                "appshell.core.filedialog", "appshell.ui.backend", "appshell.ui.ui", "appshell.ui.panel",
                "appshell.platform.filedialog_win32"):
        with pytest.raises(ImportError):
            importlib.import_module(old)
    with pytest.raises(ImportError):
        from appshell.storage import paths
    assert not hasattr(appshell.storage, "user_dir")


def test_shared_classes_are_the_same_objects():
    from appshell.core import Layer, LayerStack     # noqa: F401
    from appshell.core.input import Key
    from appshell.platform.glfw import window as glfw_window
    from appshell.platform import headless
    ui = importlib.import_module("appshell.ui")

    assert appshell.Layer is core.Layer and appshell.Application is core.Application
    assert appshell.ApplicationSpec is core.ApplicationSpec is core.spec.ApplicationSpec
    assert core.input.KeyPressEvent is event.KeyPressEvent is glfw_window.KeyPressEvent
    assert headless.Event is event.Event
    assert core._codes.Key is Key is glfw_window.Key and core.input.Mod is core._codes.Mod
    assert event.KeyPressEvent(Key.A).key is Key.A
    assert ui.Panel is ui.panels.Panel
    assert ui.shortcuts.KeyPressEvent is event.KeyPressEvent


def test_event_families_keep_their_inheritance():
    assert event.TextInputEvent.__bases__ == (event.Event,)
    assert issubclass(event.FileDropEvent, event.WindowEvent)
    assert issubclass(event.MouseButtonPressEvent, event.MouseButtonEvent)
    assert event.MouseButtonPressEvent.category & event.EventCategory.MOUSE_BUTTON
    assert event.WindowCloseEvent.category == event.EventCategory.APPLICATION | event.EventCategory.WINDOW


def test_the_ui_package_is_advertised_but_lazy():
    assert "ui" in dir(appshell)
    assert "ui" not in appshell.__all__


# ---------- Fresh imports ---------- #
def test_storage_is_advertised_and_loaded_on_first_access():
    run_python(f"""
        import sys
        import appshell
        assert "storage" in dir(appshell) and "appshell.storage" not in sys.modules
        settings = appshell.storage.Settings
        assert settings is sys.modules["appshell.storage"].Settings
        assert not any(name in sys.modules for name in {HEAVY!r})
    """)


def test_star_import_loads_storage_but_no_ui_or_renderer():
    loaded = run_python(f"""
        import sys
        import appshell
        from appshell import *
        assert storage is sys.modules["appshell.storage"]
        print([name for name in {HEAVY!r} if name in sys.modules])
    """)
    assert loaded == "[]"


def test_paths_and_placement_without_storage_or_ui():
    run_python(f"""
        import sys
        from pathlib import Path
        cwd = Path.cwd()
        import appshell.core.paths as paths
        from appshell import Application, ApplicationSpec
        from appshell.platform import HeadlessWindow

        assert Path.cwd() == cwd
        assert not paths.user_dir("Notes", create=False).exists()

        class Window(HeadlessWindow):
            restored = None

            def get_placement(self):
                return {{"width": 900}}

            def set_placement(self, placement):
                self.restored = placement

        spec = ApplicationSpec(name="Notes", window_class=Window)
        spec.ui.enabled = False
        for expected in (None, {{"width": 900}}):
            app = Application(spec)
            app.run(max_frames=1)
            assert app.window.restored == expected
        assert "appshell.storage" not in sys.modules
        assert not any(name in sys.modules for name in {HEAVY!r})
    """)


def test_an_application_without_ui_loads_no_ui_or_renderer():
    loaded = run_python(f"""
        import sys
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
        print([name for name in {HEAVY!r} if name in sys.modules])
    """)
    assert loaded == "[]"


def test_glfw_is_loaded_before_imgui():
    order = run_python("""
        import sys
        import appshell.ui
        names = list(sys.modules)
        print(names.index("appshell.platform.glfw._lib") < names.index("imgui_bundle"), "moderngl" in sys.modules)
    """)
    assert order == "True False"


def test_a_headless_application_runs_without_glfw():
    frames = run_python("""
        import sys

        class NoGlfw:
            def find_spec(self, name, path=None, target=None):
                if name.split(".")[0] in ("glfw", "glfw_extended"):
                    raise ImportError(name)

        sys.meta_path.insert(0, NoGlfw())
        import appshell
        from appshell.platform import HeadlessWindow

        spec = appshell.ApplicationSpec(name="NoGlfw", window_class=HeadlessWindow, remember_window=False)
        spec.ui.enabled = False
        app = appshell.Application(spec)
        app.run(max_frames=3)
        print(app.frame, "glfw" in sys.modules)
    """)
    assert frames == "3 False"


# ---------- Boundaries ---------- #
def _modules():
    """ (dotted name, is a package, parsed source) of every module in the package. """
    for path in sorted(PACKAGE.rglob("*.py")):
        parts = path.relative_to(ROOT).with_suffix("").parts
        package = parts[-1] == "__init__"
        name = ".".join(parts[:-1] if package else parts)
        yield name, package, ast.parse(path.read_text(encoding="utf-8"), str(path))


def _imports(name: str, package: bool, tree: ast.AST) -> list[tuple[str, list[str]]]:
    """ Every import in the module, function-local and type-only ones included, as absolute names. """
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [(alias.name, []) for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = name if package else name.rpartition(".")[0]
                for _ in range(node.level - 1):
                    base = base.rpartition(".")[0]
                target = f"{base}.{node.module}" if node.module else base
            else:
                target = node.module
            found.append((target, [alias.name for alias in node.names]))
    return found


MODULES = {name: _imports(name, package, tree) for name, package, tree in _modules()}


def _targets(module: str) -> set[str]:
    """ The modules `module` imports, a `from x import y` counting as both x and x.y. """
    return {t for target, names in MODULES[module] for t in (target, *(f"{target}.{n}" for n in names))}


def _touches(module: str, *prefixes: str) -> set[str]:
    return {t for t in _targets(module) for p in prefixes if t == p or t.startswith(p + ".")}


def test_every_import_resolves():
    for module, imports in MODULES.items():
        for target, names in imports:
            if not target.startswith("appshell"):
                continue
            assert importlib.util.find_spec(target) is not None, f"{module}: {target}"
            loaded = importlib.import_module(target)
            for name in names:
                assert hasattr(loaded, name) or importlib.util.find_spec(f"{target}.{name}"), \
                    f"{module}: {target}.{name}"


def test_only_the_application_chooses_a_backend_or_ui():
    for module in MODULES:
        if module.startswith("appshell.core") and module != "appshell.core._application":
            assert not _touches(module, "appshell.platform", "appshell.ui"), module
    assert _touches("appshell.core._application", "appshell.platform") == {
        "appshell.platform.glfw", "appshell.platform.glfw.GlfwWindow"}
    assert _touches("appshell.core._application", "appshell.ui") == {
        "appshell.ui._session", "appshell.ui._session.UI"}


def test_platform_knows_nothing_of_the_application_or_ui_kit():
    for module in MODULES:
        if module.startswith("appshell.platform"):
            assert not _touches(module, *APPLICATION_IMPORTS, "appshell.ui", "appshell.core.input"), module


def test_events_stand_alone():
    families = ("_keyboard", "_mouse", "_window")
    for module in MODULES:
        if not module.startswith("appshell.core.event."):
            continue
        assert not _touches(module, *APPLICATION_IMPORTS, "appshell.core.input", "appshell.platform",
                            "appshell.ui", "appshell.core._window", "appshell.core.Window"), module
        internal = {t for t in _touches(module, "appshell.core.event") if t != "appshell.core.event._base"
                    and not t.startswith("appshell.core.event._base.")}
        assert not internal, f"{module} imports {internal}"
    assert not _touches("appshell.core.event._base", "appshell")
    for family in families:
        assert "appshell.core._codes" in _targets(f"appshell.core.event.{family}") or family == "_window"


def test_core_never_imports_storage():
    for module in MODULES:
        if module.startswith("appshell.core"):
            assert not _touches(module, "appshell.storage"), module


def test_paths_and_atomic_writes_use_only_the_standard_library():
    for module in ("appshell.core.paths", "appshell.core._atomic_file"):
        for target, _ in MODULES[module]:
            assert target.split(".")[0] in sys.stdlib_module_names, (module, target)
    assert {module for module in MODULES if _touches(module, "appshell.core._atomic_file")} == {
        "appshell.core._application", "appshell.storage",
    }


def test_storage_depends_only_on_paths_and_atomic_writes():
    assert _touches("appshell.storage", "appshell") == {
        "appshell.core.paths", "appshell.core.paths.user_dir",
        "appshell.core._atomic_file", "appshell.core._atomic_file.write_text_atomic",
    }


def test_independent_parts_import_no_framework():
    for module in MODULES:
        if module.startswith("appshell.log"):
            assert not _touches(module, "appshell.core", "appshell.platform", "appshell.ui",
                                "appshell.Application", "appshell.ApplicationSpec", "appshell.Layer"), module
    for module in ("appshell.core.spec", "appshell.core._codes", "appshell.core._clock"):
        assert not _touches(module, "appshell"), module


def test_only_the_native_dialog_picks_an_adapter():
    for module in MODULES:
        adapters = _touches(module, "appshell.filedialog._win32", "appshell.filedialog._pfd")
        if module == "appshell.filedialog._native":
            assert adapters
        else:
            assert not adapters, module
    for caller in ("appshell.filedialog._blocking", "appshell.ui.dialogs"):
        assert "appshell.filedialog._native" in _targets(caller)


@pytest.mark.parametrize("module", sorted(MODULES))
def test_every_module_imports(module):
    if module == "appshell.filedialog._win32" and sys.platform != "win32":
        pytest.skip("Windows only")
    importlib.import_module(module)
