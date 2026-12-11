"""
Toasts: short messages stacked in the bottom-right corner of the window that fade out by
themselves ("Saved notes.txt", "Export failed").

    app.ui.notify("Saved", "success")
"""
import time
from dataclasses import dataclass

from imgui_bundle import imgui

from . import appearance, icons

_ICONS = {"info": icons.INFO, "success": icons.CHECK, "warning": icons.WARNING, "error": icons.ERROR}
_FADE = 0.3
_MAX = 5


@dataclass
class Toast:
    message: str
    kind: str
    created: float
    duration: float

    def alpha(self, now: float) -> float:
        age = now - self.created
        return max(0.0, min(1.0, age / _FADE, (self.duration - age) / _FADE))


class Notifications:
    def __init__(self):
        self.toasts: list[Toast] = []

    def notify(self, message: str, kind: str = "info", duration: float | None = None) -> None:
        """ `kind` is "info", "success", "warning" or "error". Errors stay twice as long. """
        if duration is None:
            duration = 6.0 if kind == "error" else 3.0
        # Repeating the newest message restarts it instead of stacking duplicates.
        if self.toasts and self.toasts[-1].message == message:
            self.toasts.pop()
        self.toasts.append(Toast(message, kind if kind in _ICONS else "info", time.monotonic(), duration))
        del self.toasts[:-_MAX]

    def clear(self) -> None:
        self.toasts.clear()

    def draw(self) -> None:
        now = time.monotonic()
        self.toasts = [t for t in self.toasts if now - t.created < t.duration]
        if not self.toasts:
            return
        viewport = imgui.get_main_viewport()
        pad = imgui.get_style().window_padding
        margin = appearance.em(1.0)
        x = viewport.work_pos.x + viewport.work_size.x - margin
        y = viewport.work_pos.y + viewport.work_size.y - margin
        flags = (imgui.WindowFlags_.no_decoration.value | imgui.WindowFlags_.always_auto_resize.value
                 | imgui.WindowFlags_.no_saved_settings.value | imgui.WindowFlags_.no_focus_on_appearing.value
                 | imgui.WindowFlags_.no_nav.value | imgui.WindowFlags_.no_docking.value
                 | imgui.WindowFlags_.no_inputs.value)
        for index, toast in enumerate(reversed(self.toasts)):
            imgui.set_next_window_pos(imgui.ImVec2(x, y), imgui.Cond_.always.value, imgui.ImVec2(1.0, 1.0))
            imgui.set_next_window_viewport(viewport.id_)
            imgui.push_style_var(imgui.StyleVar_.alpha.value, toast.alpha(now))
            imgui.push_style_var(imgui.StyleVar_.window_rounding.value, appearance.em(0.4))
            imgui.push_style_var(imgui.StyleVar_.window_border_size.value, 1.0)
            imgui.push_style_var(imgui.StyleVar_.window_padding.value, imgui.ImVec2(pad.x * 1.5, pad.y * 1.2))
            imgui.push_style_color(imgui.Col_.window_bg.value, appearance.color("popup"))
            if imgui.begin(f"##toast{index}", None, flags)[0]:
                imgui.text_colored(appearance.color(toast.kind), _ICONS[toast.kind])
                imgui.same_line()
                imgui.text(toast.message)
                y -= imgui.get_window_height() + appearance.em(0.5)
            imgui.end()
            imgui.pop_style_color()
            imgui.pop_style_var(4)
