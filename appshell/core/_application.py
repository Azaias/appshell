"""
The application: owns the window and the layer stack, and runs the main loop.

    def main():
        spec = appshell.ApplicationSpec(name="Notes")
        spec.window.width, spec.window.height = 1280, 800

        app = appshell.Application(spec)
        app.push_layer(EditorLayer)
        app.run()

Everything that makes this particular program what it is lives in layers; `main()` only
configures, assembles and launches.
"""
import heapq
import itertools
import logging
import queue
import threading
import time
from pathlib import Path
from typing import Any, Callable, ClassVar, TypeVar

from ..storage import paths
from ..storage._jsonfile import read_json, write_json
from ._clock import Clock
from ._layer import Layer
from ._layer_stack import LayerStack, make_layer
from ._window import Window
from .event import Event, EventCategory, WindowCloseEvent
from .input import InputState
from .spec import ApplicationSpec

_log = logging.getLogger("appshell")
_L = TypeVar("_L", bound=Layer)

# Frames rendered before the window is first shown, so it appears with its content laid
# out instead of flashing an empty frame.
_WARMUP_FRAMES = 2


class Application:
    _instance: ClassVar["Application | None"] = None

    def __init__(self, spec: ApplicationSpec | None = None):
        self.spec = spec if spec is not None else ApplicationSpec()
        if not self.spec.window.title:
            self.spec.window.title = self.spec.name

        window_class = self.spec.window_class
        if window_class is None:
            from ..platform.glfw import GlfwWindow
            window_class = GlfwWindow
        self._window: Window = window_class(self.spec.window, self.spec.ui)
        # The window reports events through this callback and knows nothing else about us.
        self._window.set_event_callback(self.raise_event)
        self._window.set_refresh_callback(self._on_refresh)

        self._layers = LayerStack()
        self._clock = Clock()
        self.input = InputState()

        self._inbox: queue.SimpleQueue = queue.SimpleQueue()    # deferred calls, from any thread
        self._timers: list[tuple[float, int, Callable[[], Any]]] = []
        self._sequence = itertools.count()
        self._shutdown_callbacks: list[Callable[[], Any]] = []
        self._screenshots: list[Path] = []
        self._user_dir: Path | None = None
        self._running = False
        self._polling = False
        self._in_frame = False
        self._frame_limit: int | None = None

        # The one instance, reachable from anywhere through `Application.get()`.
        Application._instance = self

        self.ui = None
        if self.spec.ui.enabled:
            from ..ui._session import UI
            self.ui = UI(self)

    # ---------- Global access ---------- #
    @classmethod
    def get(cls) -> "Application":
        """ The application. Raises when none exists (none was created, or `run()` has returned). """
        if cls._instance is None:
            raise RuntimeError("There is no Application: create one first (it is gone once run() returns)")
        return cls._instance

    @classmethod
    def instance(cls) -> "Application | None":
        """ The application, or None. """
        return cls._instance

    # ---------- State ---------- #
    @property
    def window(self) -> Window:
        return self._window

    @property
    def layers(self) -> LayerStack:
        """ The layer stack, to look at. Change it through the application's methods. """
        return self._layers

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def time(self) -> float:
        """ Seconds since `run()` began. """
        return self._clock.time

    @property
    def dt(self) -> float:
        """ The current frame's time step, in seconds. """
        return self._clock.dt

    @property
    def fps(self) -> float:
        return self._clock.fps

    @property
    def frame(self) -> int:
        """ Number of the frame being processed, from 1. """
        return self._clock.frame

    @property
    def user_dir(self) -> Path:
        """ Folder for this application's per-user files (created on first use). """
        if self._user_dir is None:
            if self.spec.user_dir is not None:
                self._user_dir = Path(self.spec.user_dir)
                self._user_dir.mkdir(parents=True, exist_ok=True)
            else:
                self._user_dir = paths.user_dir(self.spec.name)
        return self._user_dir

    # ---------- The main loop ---------- #
    def run(self, max_frames: int | None = None) -> None:
        """
        Open the window, attach the layers and loop until `stop()`. Blocks. The window and
        every layer are torn down before this returns, also when a layer raises.

        `max_frames` ends the loop by itself after that many frames (for tests and tools).
        """
        if self._running:
            raise RuntimeError("The application is already running")
        self._frame_limit = max_frames
        window = self._window
        try:
            window.create()
            self._restore_window()
            if self.ui is not None:
                self.ui._attach()
            self._running = True
            self._layers.attach_all()
            self._clock.start()
            shown = False
            while self._running:
                self._frame()
                if not shown and self._clock.frame >= _WARMUP_FRAMES:
                    window.show()
                    shown = True
        finally:
            self._shutdown()

    def _frame(self, poll: bool = True) -> None:
        window = self._window
        # The safe point: nothing is iterating the layer stack, so this is where layers are
        # pushed, popped and swapped, and where calls from other threads land.
        self._flush_deferred()
        if not self._running:
            return                              # a deferred call stopped the application

        if poll:
            self.input.begin_frame()
            self._polling = True
            try:
                window.poll_events()            # events reach layers from in here
            finally:
                self._polling = False
            if not self._running:
                return

        dt = self._clock.tick(self.spec.fps_limit)
        self._in_frame = True
        try:
            # Every layer updates before any layer renders, so none draws another's stale state.
            self._layers.update(dt)

            window.begin_frame(self._clear_color())
            self._layers.render()

            if self.ui is not None:
                window.bind_framebuffer()
                self.ui._begin_frame()
                try:
                    self._layers.ui_render()
                except BaseException:
                    self.ui._abort_frame()
                    raise
                self.ui._end_frame()

            if self._screenshots:
                self._save_screenshots()
            window.swap_buffers()
        finally:
            self._in_frame = False

        if self._frame_limit is not None and self._clock.frame >= self._frame_limit:
            self.stop()
        elif window.is_minimized():
            time.sleep(0.02)                    # nothing to present: don't spin

    def _on_refresh(self) -> None:
        # The OS runs its own loop while the user drags the window border, and
        # `poll_events` doesn't return until they let go. Render from in here meanwhile.
        if self._running and self._polling and not self._in_frame and self.spec.window.redraw_on_resize:
            self._frame(poll=False)

    def _clear_color(self) -> tuple[float, float, float, float]:
        color = self.spec.window.clear_color
        if color is not None:
            return tuple(color)
        if self.ui is not None:
            return self.ui.backdrop_color
        return (0.08, 0.08, 0.09, 1.0)

    def stop(self) -> None:
        """ End the main loop after the current frame. Any code may call this. """
        self._running = False

    def request_close(self) -> None:
        """
        Close politely: raises `WindowCloseEvent` (at the start of the next frame), which a
        layer may consume to keep the application open. Unconsumed, it stops the application.
        """
        self.queue_event(WindowCloseEvent())

    def on_shutdown(self, callback: Callable[[], Any]) -> None:
        """ Run `callback` during shutdown, after the layers detached and before the window closes. """
        self._shutdown_callbacks.append(callback)

    def _shutdown(self) -> None:
        """
        Tear down in reverse order of construction. Every step runs even if an earlier one
        fails: errors are logged, not raised, so they cannot mask the exception that may have
        ended the loop.
        """
        self._running = False
        steps: list[tuple[str, Callable[[], Any]]] = [
            ("save window placement", self._save_window),
            ("detach layers", self._layers.detach_all),
            *[("shutdown callback", callback) for callback in self._shutdown_callbacks],
        ]
        if self.ui is not None:
            steps.append(("ui shutdown", self.ui._detach))
        steps.append(("destroy window", self._window.destroy))
        for name, step in steps:
            try:
                step()
            except BaseException:
                _log.exception("Error during shutdown (%s)", name)
        if Application._instance is self:
            Application._instance = None

    # ---------- Events ---------- #
    def raise_event(self, event: Event) -> bool:
        """
        Send an event through the layer stack now, top to bottom, until a layer consumes it.
        Returns whether it was consumed. Must be called on the main thread; use
        `queue_event` from other threads.
        """
        if event.category & EventCategory.INPUT or event.category & EventCategory.WINDOW:
            self.input.feed(event)
        if self.ui is not None and self.ui._filter_event(event):
            event.handled = True                # the UI is using this input
            return True
        self._layers.dispatch_event(event)
        if isinstance(event, WindowCloseEvent):
            if event.handled:
                self._window.cancel_close()
            else:
                self.stop()
        return event.handled

    def queue_event(self, event: Event) -> None:
        """ Raise the event at the start of the next frame, on the main thread. Safe from any thread. """
        self.defer(self.raise_event, event)

    # ---------- Deferred work ---------- #
    def defer(self, func: Callable[..., Any], *args, delay: float = 0.0, **kwargs) -> None:
        """
        Call `func(*args, **kwargs)` on the main thread at the start of the next frame, or
        of the first frame at least `delay` seconds from now. Safe from any thread: this is
        how background work hands its results back.
        """
        due = time.perf_counter() + delay if delay > 0 else 0.0
        self._inbox.put((due, func, args, kwargs))

    def run_in_background(self, func: Callable[..., Any], *args, on_done: Callable[[Any], Any] | None = None,
                          on_error: Callable[[Exception], Any] | None = None, **kwargs) -> threading.Thread:
        """
        Run `func(*args, **kwargs)` on a worker thread, so a slow operation doesn't freeze
        the window. `on_done(result)` or `on_error(exception)` is then called on the main
        thread, where touching layers, the UI and OpenGL is allowed.
        """
        def work():
            try:
                result = func(*args, **kwargs)
            except Exception as error:
                if on_error is not None:
                    self.defer(on_error, error)
                else:
                    _log.exception("Background task %s failed", getattr(func, "__name__", func))
            else:
                if on_done is not None:
                    self.defer(on_done, result)

        thread = threading.Thread(target=work, name=f"appshell-{getattr(func, '__name__', 'task')}", daemon=True)
        thread.start()
        return thread

    def _flush_deferred(self) -> None:
        now = time.perf_counter()
        ready = []
        while True:
            try:
                due, func, args, kwargs = self._inbox.get_nowait()
            except queue.Empty:
                break
            if due > now:
                heapq.heappush(self._timers, (due, next(self._sequence), lambda f=func, a=args, k=kwargs: f(*a, **k)))
            else:
                ready.append(lambda f=func, a=args, k=kwargs: f(*a, **k))
        while self._timers and self._timers[0][0] <= now:
            ready.append(heapq.heappop(self._timers)[2])
        # Whatever these calls defer in turn waits for the next frame.
        for call in ready:
            call()

    def _mutate(self, func: Callable[..., Any], *args, **kwargs) -> None:
        """ Change the layer stack: at once while idle, at the next safe point while running. """
        if self._running:
            self.defer(func, *args, **kwargs)
        else:
            func(*args, **kwargs)

    # ---------- Layers ---------- #
    def push_layer(self, layer: "type[_L] | _L", *args, **kwargs) -> _L:
        """
        Add a layer above the other layers (overlays stay on top). `layer` is a class, built
        here with `*args, **kwargs`, or an instance. Returns the instance.

        Before `run()` the layer is only recorded and gets `on_attach` once the window
        exists. While running it joins at the start of the next frame.
        """
        instance = make_layer(layer, args, kwargs)
        self._mutate(self._layers.push_layer, instance)
        return instance

    def push_overlay(self, layer: "type[_L] | _L", *args, **kwargs) -> _L:
        """ Like `push_layer`, but on top of everything: overlays get events first and draw last. """
        instance = make_layer(layer, args, kwargs)
        self._mutate(self._layers.push_overlay, instance)
        return instance

    def pop_layer(self, layer: "Layer | type[Layer] | None" = None) -> None:
        """ Remove a layer or overlay (an instance or a class); None removes the topmost layer. """
        if layer is None:
            self._mutate(self._layers.pop_layer)
        else:
            self._mutate(self._layers.remove, layer)

    def pop_overlay(self, layer: "Layer | type[Layer] | None" = None) -> None:
        """ Remove an overlay; None removes the topmost one. """
        if layer is None:
            self._mutate(self._layers.pop_overlay)
        else:
            self._mutate(self._layers.remove, layer)

    def transition(self, old: "Layer | type[Layer]", new: "type[_L] | _L", *args,
                   suspend: bool = False, **kwargs) -> _L:
        """
        Replace `old` with `new` in the same slot of the stack; see `Layer.transition_to`
        and `Layer.suspend_to`, which call this. Returns the new layer's instance.
        """
        instance = make_layer(new, args, kwargs)
        self._mutate(self._transition, old, instance, suspend)
        return instance

    def _transition(self, old, new: Layer, suspend: bool) -> None:
        if not self._layers.replace(old, new, suspend=suspend):
            _log.warning("Cannot transition to %s: %r is not in the layer stack (did it transition twice?)",
                         type(new).__name__, old)

    def raise_to_top(self, layer: "Layer | type[Layer]") -> None:
        """ Move a layer above the other layers (an overlay above the other overlays). """
        self._mutate(self._layers.raise_to_top, layer)

    def get_layer(self, layer_type: type[_L], include_suspended: bool = False) -> _L | None:
        """ The layer of that class in the stack, or None. """
        return self._layers.get(layer_type, include_suspended=include_suspended)

    # ---------- Extras ---------- #
    def screenshot(self, path) -> None:
        """ Save the next rendered frame of the main window as an image (format by extension). """
        self._screenshots.append(Path(path))

    def _save_screenshots(self) -> None:
        targets, self._screenshots = self._screenshots, []
        try:
            from PIL import Image
            data, size = self._window.read_pixels()
            image = Image.frombytes("RGB", size, data)
            for path in targets:
                path.parent.mkdir(parents=True, exist_ok=True)
                image.save(path)
        except Exception:
            _log.exception("Could not save a screenshot")

    def _restore_window(self) -> None:
        if not self.spec.remember_window:
            return
        # (Looked up without creating the folder: only saving something makes it.)
        folder = Path(self.spec.user_dir) if self.spec.user_dir is not None \
            else paths.user_dir(self.spec.name, create=False)
        path = folder / "window.json"
        if not path.exists():
            return
        try:
            placement = read_json(path)
            if isinstance(placement, dict):
                self._window.set_placement(placement)
        except (OSError, ValueError, TypeError) as error:
            _log.warning("Ignoring unreadable window placement (%s)", error)

    def _save_window(self) -> None:
        if not self.spec.remember_window:
            return
        placement = self._window.get_placement()
        if placement:
            write_json(self.user_dir / "window.json", placement)
