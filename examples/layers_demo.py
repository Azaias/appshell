"""
Layers, transitions and events, without any UI kit: the window is drawn with OpenGL only.

Two "scenes" share one slot of the layer stack and an overlay sits on top of both:

    1 / 2        switch between the Flame and the Void layer (transition_to: the old one is
                 detached and gone, the new one starts fresh)
    P            pause: the scene is *suspended* (kept alive, state intact) under a Pause
                 layer; P again resumes it where it was
    Space        the overlay consumes this one: the scene below never sees it
    click        the scene under the cursor reacts
    Esc          quit

    python -m examples.layers_demo
"""
import math

import moderngl

import appshell
from appshell.core.event import EventDispatcher, KeyPressEvent, MouseButtonPressEvent, WindowResizeEvent, on
from appshell.core.input import Input, Key

from examples._run import run

_VERTEX = """
#version 330
out vec2 uv;
void main() {
    // One triangle that covers the screen.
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
uniform vec2 u_pulse;       // where the last click was, 0..1
uniform float u_pulse_age;
uniform int u_mode;         // 0 flame, 1 void
uniform float u_dim;

void main() {
    vec2 p = uv - 0.5;
    vec3 c;
    if (u_mode == 0) {
        float flicker = sin(uv.x * 14.0 + u_time * 3.0) * 0.04 + sin(uv.x * 31.0 - u_time * 5.0) * 0.02;
        float heat = smoothstep(0.9, 0.0, uv.y + flicker);
        c = mix(vec3(0.05, 0.0, 0.0), vec3(1.0, 0.35, 0.05), heat) + vec3(0.9, 0.7, 0.2) * pow(heat, 4.0);
    } else {
        float r = length(p);
        float swirl = sin(atan(p.y, p.x) * 5.0 + r * 18.0 - u_time * 1.5);
        c = mix(vec3(0.02, 0.02, 0.07), vec3(0.25, 0.15, 0.6), smoothstep(-1.0, 1.0, swirl) * smoothstep(0.7, 0.0, r));
    }
    float ring = abs(length(uv - u_pulse) - u_pulse_age * 0.6);
    c += vec3(1.0) * smoothstep(0.02, 0.0, ring) * max(0.0, 1.0 - u_pulse_age);
    color = vec4(c * u_dim, 1.0);
}
"""


class SceneLayer(appshell.Layer):
    """ What Flame and Void share: a full-window shader and a click pulse. """
    MODE = 0
    NAME = ""

    def on_attach(self):
        # GPU resources are made here, when the window exists, and released in on_detach:
        # Python has no destructors to rely on.
        gl = self.app.window.gl
        self.program = gl.program(vertex_shader=_VERTEX, fragment_shader=_FRAGMENT)
        self.quad = gl.vertex_array(self.program, [])
        self.time = 0.0
        self.pulse = (0.5, 0.5)
        self.pulse_age = 10.0
        self.dim = 1.0
        self.app.window.set_title(f"{self.NAME}  (1 / 2 switch, P pause, Space, click, Esc)")
        appshell.log.info(f"{self.NAME} attached")

    def on_detach(self):
        self.quad.release()
        self.program.release()
        appshell.log.info(f"{self.NAME} detached after {self.time:.1f} s")

    def on_suspend(self):
        self.dim = 0.35             # still drawn, by the Pause layer, but frozen and dimmed
        appshell.log.info(f"{self.NAME} suspended at {self.time:.1f} s")

    def on_resume(self):
        self.dim = 1.0
        appshell.log.info(f"{self.NAME} resumed at {self.time:.1f} s")

    def on_update(self, dt):
        self.time += dt
        self.pulse_age += dt

    def on_render(self):
        self.program["u_time"] = self.time
        self.program["u_pulse"] = self.pulse
        self.program["u_pulse_age"] = self.pulse_age
        self.program["u_mode"] = self.MODE
        self.program["u_dim"] = self.dim
        self.quad.render(moderngl.TRIANGLES, vertices=3)

    # Handlers declared with @on run for their event type; returning True consumes it.
    @on(MouseButtonPressEvent)
    def _on_click(self, event: MouseButtonPressEvent):
        width, height = self.app.window.get_size()
        self.pulse = (event.x / max(width, 1), 1.0 - event.y / max(height, 1))
        self.pulse_age = 0.0
        return True

    @on(KeyPressEvent)
    def _on_key(self, event: KeyPressEvent):
        if event.repeat:
            return False
        if event.key == Key.NUM_1 and not isinstance(self, FlameLayer):
            self.transition_to(FlameLayer)
        elif event.key == Key.NUM_2 and not isinstance(self, VoidLayer):
            self.transition_to(VoidLayer)
        elif event.key == Key.P:
            self.suspend_to(PauseLayer, self)
        elif event.key == Key.SPACE:
            appshell.log.warning(f"{self.NAME} got Space: the overlay should have consumed it")
        else:
            return False
        return True


class FlameLayer(SceneLayer):
    MODE, NAME = 0, "Flame"


class VoidLayer(SceneLayer):
    MODE, NAME = 1, "Void"


class PauseLayer(appshell.Layer):
    """ Sits in the scene's slot while it is suspended, and keeps showing its last frame. """

    def __init__(self, scene: SceneLayer):
        self.scene = scene

    def on_attach(self):
        self.app.window.set_title(f"{self.scene.NAME}, paused  (P resumes)")

    def on_render(self):
        self.scene.on_render()

    def on_event(self, event):
        # The classic way to handle events: one function, dispatched by type.
        dispatcher = EventDispatcher(event)
        dispatcher.dispatch(KeyPressEvent, self._on_key)
        return event.handled

    def _on_key(self, event: KeyPressEvent) -> bool:
        if event.key == Key.P and not event.repeat:
            self.transition_to(self.scene)      # an instance: the suspended layer comes back
            return True
        return False


class OverlayLayer(appshell.Layer):
    """ On top of everything: sees every event first and draws last. """

    def on_attach(self):
        self.spaces = 0

    def on_event(self, event):
        # Structural pattern matching reads well for a handful of cases.
        match event:
            case KeyPressEvent(key=Key.SPACE, repeat=False):
                self.spaces += 1
                appshell.log.info(f"Overlay consumed Space ({self.spaces})")
                return True
            case KeyPressEvent(key=Key.ESCAPE):
                self.app.request_close()
                return True
            case WindowResizeEvent(width=width, height=height):
                appshell.log.debug(f"Resized to {width} x {height}")
        return False

    def on_update(self, dt):
        # Polling, for things that are states rather than moments.
        if Input.is_key_down(Key.LEFT_SHIFT) and math.fmod(self.app.time, 1.0) < dt:
            appshell.log.info("Shift is held")


def main():
    appshell.log.init("DEBUG")
    spec = appshell.ApplicationSpec(name="Layers Demo")
    spec.window.width, spec.window.height = 960, 600
    spec.ui.enabled = False             # no ImGui at all: the layers draw everything
    app = appshell.Application(spec)
    app.push_layer(FlameLayer)
    app.push_overlay(OverlayLayer)
    run(app)


if __name__ == "__main__":
    main()
