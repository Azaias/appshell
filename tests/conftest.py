import pytest

import appshell
from appshell.platform import HeadlessWindow


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """ Per-user files go to a temporary folder, and no application leaks into the next test. """
    monkeypatch.setenv("APPSHELL_HOME", str(tmp_path / "home"))
    yield
    appshell.Application._instance = None


@pytest.fixture
def make_app():
    """ An application on the headless window: `make_app()` without UI, `make_app(ui=True)` with. """
    def make(ui: bool = False, name: str = "Test") -> appshell.Application:
        spec = appshell.ApplicationSpec(name=name, window_class=HeadlessWindow)
        spec.ui.enabled = ui
        return appshell.Application(spec)
    return make


class Recorder(appshell.Layer):
    """ Appends "<name>.<hook>" to a shared list for every hook, and consumes the event types given. """

    def __init__(self, name: str, log: list, consume: tuple = ()):
        self.name = name
        self.log = log
        self.consume = consume

    def on_attach(self):
        self.log.append(f"{self.name}.attach")

    def on_detach(self):
        self.log.append(f"{self.name}.detach")

    def on_suspend(self):
        self.log.append(f"{self.name}.suspend")

    def on_resume(self):
        self.log.append(f"{self.name}.resume")

    def on_event(self, event):
        self.log.append(f"{self.name}.event:{type(event).__name__}")
        return isinstance(event, self.consume) if self.consume else False

    def on_update(self, dt):
        self.log.append(f"{self.name}.update")

    def on_render(self):
        self.log.append(f"{self.name}.render")


@pytest.fixture
def recorder():
    return Recorder
