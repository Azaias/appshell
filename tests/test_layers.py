import pytest

import appshell
from appshell.core import LayerStack
from appshell.core.event import (
    EventDispatcher, KeyEvent, KeyPressEvent, MouseButtonPressEvent, MouseScrollEvent, WindowResizeEvent, on,
)
from appshell.core.input import Key


def test_frame_order(make_app, recorder):
    log = []
    app = make_app()
    app.push_layer(recorder("a", log))
    app.push_overlay(recorder("top", log))
    app.push_layer(recorder("b", log))          # pushed after the overlay, still below it
    assert log == []                            # nothing attaches before the window exists
    app.run(max_frames=1)
    assert log == [
        "a.attach", "b.attach", "top.attach",   # bottom to top
        "top.update", "b.update", "a.update",   # top to bottom
        "a.render", "b.render", "top.render",   # bottom to top: overlays draw last
        "top.detach", "b.detach", "a.detach",   # the reverse of attaching
    ]


def test_events_go_top_down_until_consumed(make_app, recorder):
    log = []
    app = make_app()
    app.push_layer(recorder("bottom", log))
    app.push_layer(recorder("middle", log, consume=(KeyPressEvent,)))
    app.push_overlay(recorder("top", log))
    app.window.post(KeyPressEvent(Key.A))
    app.window.post(MouseScrollEvent(0, 0, 0, 1))
    app.run(max_frames=1)
    events = [entry for entry in log if ".event:" in entry]
    assert events == [
        "top.event:KeyPressEvent", "middle.event:KeyPressEvent",                    # bottom never sees it
        "top.event:MouseScrollEvent", "middle.event:MouseScrollEvent", "bottom.event:MouseScrollEvent",
    ]


def test_raise_event_reports_consumption(make_app, recorder):
    app = make_app()
    app.push_layer(recorder("a", [], consume=(KeyPressEvent,)))
    event = KeyPressEvent(Key.A)
    assert app.raise_event(event) is True and event.handled
    assert app.raise_event(MouseScrollEvent(0, 0, 0, 1)) is False


def test_on_decorator_and_dispatcher():
    seen = []

    class Base(appshell.Layer):
        @on(KeyPressEvent)
        def key(self, event):
            seen.append(("base key", event.key))
            return True

        @on(MouseButtonPressEvent, MouseScrollEvent)
        def mouse(self, event):
            seen.append(("mouse", type(event).__name__))

    class Child(Base):
        def key(self, event):               # overriding keeps it a handler
            seen.append(("child key", event.key))
            return False

    child = Child()
    event = KeyPressEvent(Key.B)
    assert not child.on_event(event) and not event.handled
    assert Base().on_event(KeyPressEvent(Key.C)) is True
    child.on_event(MouseScrollEvent(0, 0, 0, 1))
    child.on_event(WindowResizeEvent(10, 10))        # nobody listens
    assert seen == [("child key", Key.B), ("base key", Key.C), ("mouse", "MouseScrollEvent")]

    # The dispatcher on its own: only the matching type runs, and its result sets `handled`.
    event = KeyPressEvent(Key.D)
    dispatcher = EventDispatcher(event)
    assert dispatcher.dispatch(MouseScrollEvent, lambda e: True) is False
    assert dispatcher.dispatch(KeyPressEvent, lambda e: True) is True
    assert event.handled


def test_dispatch_to_an_event_base_class():
    event = KeyPressEvent(Key.A)
    dispatcher = EventDispatcher(event)
    assert dispatcher.dispatch(KeyEvent, lambda key: key is event)
    assert event.handled
    assert not dispatcher.dispatch(KeyPressEvent, lambda key: True)


def test_transition_is_deferred_and_takes_arguments(make_app):
    log = []

    class Second(appshell.Layer):
        def __init__(self, level, bonus=False):
            self.level, self.bonus = level, bonus

        def on_attach(self):
            log.append(f"second.attach level={self.level} bonus={self.bonus}")

        def on_update(self, dt):
            log.append("second.update")

    class First(appshell.Layer):
        def on_update(self, dt):
            if self.app.frame == 1:
                new = self.transition_to(Second, 3, bonus=True)
                assert isinstance(new, Second)
                assert self.is_attached and self.app.get_layer(Second) is None     # not yet
                log.append("first.asked")

        def on_render(self):
            log.append("first.render")      # still finishes its frame

        def on_detach(self):
            log.append("first.detach")

    app = make_app()
    app.push_layer(First)
    app.run(max_frames=2)
    assert log == ["first.asked", "first.render", "first.detach", "second.attach level=3 bonus=True", "second.update"]


def test_transition_keeps_the_slot(make_app, recorder):
    log = []
    app = make_app()
    bottom = app.push_layer(recorder("bottom", log))
    app.push_layer(recorder("above", log))
    replacement = recorder("new", log)

    class Trigger(appshell.Layer):
        def on_update(self, dt):
            if self.app.frame == 1:
                bottom.transition_to(replacement)

    app.push_overlay(Trigger)
    app.run(max_frames=2)
    renders = [entry for entry in log if entry.endswith(".render")]
    assert renders == ["bottom.render", "above.render", "new.render", "above.render"]     # below "above", as before


def test_suspend_and_resume_keep_the_layer_alive(make_app):
    log = []

    class Game(appshell.Layer):
        def on_attach(self):
            self.score = 0
            log.append("game.attach")

        def on_detach(self):
            log.append("game.detach")

        def on_suspend(self):
            log.append("game.suspend")

        def on_resume(self):
            log.append(f"game.resume score={self.score}")

        def on_update(self, dt):
            self.score += 1
            if self.score == 2:
                self.suspend_to(Pause, self)

    class Pause(appshell.Layer):
        def __init__(self, game):
            self.game = game
            self.frames = 0

        def on_update(self, dt):
            self.frames += 1
            assert self.game.is_suspended and self.game.is_attached
            if self.frames == 3:
                self.transition_to(self.game)

        def on_detach(self):
            log.append("pause.detach")

    app = make_app()
    game = app.push_layer(Game)
    app.run(max_frames=7)
    # Frames 1-2 play, 3-5 are paused (no game updates), 6-7 play again with the state intact.
    assert log == ["game.attach", "game.suspend", "pause.detach", "game.resume score=2", "game.detach"]
    assert game.score == 4


def test_suspended_layers_are_detached_at_shutdown(make_app):
    log = []

    class Game(appshell.Layer):
        def on_update(self, dt):
            self.suspend_to(appshell.Layer)

        def on_detach(self):
            log.append("game.detach")

    app = make_app()
    app.push_layer(Game)
    app.run(max_frames=3)
    assert log == ["game.detach"]


def test_push_and_pop_while_running(make_app, recorder):
    log = []

    class Director(appshell.Layer):
        def on_update(self, dt):
            frame = self.app.frame
            if frame == 1:
                self.extra = self.app.push_layer(recorder("extra", log))
                assert not self.extra.is_attached            # joins at the start of the next frame
            elif frame == 3:
                self.app.pop_layer(self.extra)

    app = make_app()
    app.push_overlay(Director)
    app.run(max_frames=4)
    assert log == ["extra.attach", "extra.update", "extra.render", "extra.update", "extra.render", "extra.detach"]


def test_layer_stack_rules():
    stack = LayerStack()
    a, b, top = appshell.Layer(), appshell.Layer(), appshell.Layer()
    stack.push_layer(a)
    stack.push_overlay(top)
    stack.push_layer(b)
    assert stack.layers == (a, b) and stack.overlays == (top,)
    assert stack.is_overlay(top) and not stack.is_overlay(b)
    with pytest.raises(ValueError):
        stack.push_layer(a)
    stack.raise_to_top(a)
    assert stack.layers == (b, a) and stack.overlays == (top,)
    assert stack.pop_layer() is a and stack.pop_overlay() is top and stack.pop_overlay() is None
    assert stack.replace(a, appshell.Layer()) is False            # `a` is gone
    assert stack.get(appshell.Layer) is b and len(stack) == 1


def test_a_failing_layer_still_lets_everything_shut_down(make_app, recorder):
    log = []

    class Broken(appshell.Layer):
        def on_update(self, dt):
            raise RuntimeError("boom")

    app = make_app()
    app.push_layer(recorder("a", log))
    app.push_layer(Broken)
    with pytest.raises(RuntimeError, match="boom"):
        app.run()
    assert log[-1] == "a.detach"
    assert appshell.Application.instance() is None
    assert not app.window.created
