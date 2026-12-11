"""
The smallest application: one layer, one window.

    python -m examples.hello
"""
import appshell
from appshell.ui import imgui

from examples._run import run


class Hello(appshell.Layer):
    def on_attach(self):
        self.clicks = 0

    def on_ui_render(self):
        imgui.begin("Hello")
        imgui.text(f"{self.app.fps:.0f} fps")
        if imgui.button("Click me"):
            self.clicks += 1
            self.ui.notify(f"Clicked {self.clicks} time{'s' if self.clicks != 1 else ''}", "success")
        imgui.end()


def main():
    spec = appshell.ApplicationSpec(name="Hello")
    spec.window.width, spec.window.height = 800, 500
    app = appshell.Application(spec)
    app.push_layer(Hello)
    run(app)            # app.run(), plus --frames / --screenshot for smoke tests


if __name__ == "__main__":
    main()
