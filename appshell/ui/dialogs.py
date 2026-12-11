"""
Modal dialogs, queued: ask from anywhere (a layer's update, an event handler, a callback
from a worker thread's result) and the answer arrives through a callback.

    app.ui.dialogs.confirm("Delete project?", "This cannot be undone.", on_yes=self.delete,
                           yes="Delete", danger=True)
    app.ui.dialogs.message("Export finished", f"Wrote {count} files.")
    app.ui.dialogs.prompt("Rename", "Name", on_submit=self.rename, value=item.name)
    app.ui.dialogs.ask("Unsaved changes", "Save before closing?",
                       [("Save", self.save_and_close, "primary"), ("Don't Save", app.stop), ("Cancel", None)])

One dialog shows at a time; more wait their turn. Enter picks the primary button, Escape
the last one.

A dialog normally stays inside the main window. To let the user drag one out into an OS
window of its own (it stays modal: the main window waits for the answer either way):

    app.ui.dialogs.message("About", text).detachable = True     # this one
    app.ui.dialogs.detachable = True                            # all of them
"""
from dataclasses import dataclass, field
from typing import Any, Callable

from imgui_bundle import imgui

from . import appearance, icons, widgets

Button = tuple  # (label, callback or None[, "primary" | "danger"])

_KIND_ICONS = {"info": icons.INFO, "success": icons.CHECK, "warning": icons.WARNING, "error": icons.ERROR,
               "question": icons.HELP}


@dataclass(eq=False)
class Dialog:
    title: str
    text: str = ""
    buttons: list[Button] = field(default_factory=list)
    kind: str = ""                                   # an icon beside the text: "info", "warning", "error"...
    draw: Callable[[], Any] | None = None            # custom content, drawn under the text
    # Text field (prompt): None means no field.
    value: str | None = None
    label: str = ""
    validate: Callable[[str], str | None] | None = None   # returns an error message, or None when fine
    width: float = 0.0                               # content width in em; 0 fits the text and the buttons
    # Whether it can be dragged out of the main window into its own OS window (needs
    # UISpec.viewports). None: whatever `Dialogs.detachable` says.
    detachable: bool | None = None
    detached: bool = False                           # it currently is in its own OS window
    _opened: bool = False
    _closed: bool = False
    _serial: int = 0

    @property
    def window_name(self) -> str:
        """ The ImGui name of the dialog's window, e.g. for `imgui.set_window_pos(name, pos)`. """
        return f"{self.title}###appshell_dialog_{self._serial}"

    def close(self) -> None:
        """ Close without calling any button's callback (from custom content). """
        self._closed = True


class Dialogs:
    def __init__(self):
        self._queue: list[Dialog] = []
        self._serial = 0
        # Dialogs may be dragged out of the main window, unless one says otherwise itself.
        self.detachable = False

    @property
    def is_open(self) -> bool:
        return bool(self._queue)

    @property
    def current(self) -> Dialog | None:
        return self._queue[0] if self._queue else None

    def show(self, dialog: Dialog) -> Dialog:
        self._serial += 1
        dialog._serial = self._serial
        self._queue.append(dialog)
        return dialog

    def message(self, title: str, text: str = "", kind: str = "info", on_close: Callable[[], Any] | None = None,
                button: str = "OK") -> Dialog:
        return self.show(Dialog(title, text, [(button, on_close, "primary")], kind))

    def error(self, title: str, text: str = "", on_close: Callable[[], Any] | None = None) -> Dialog:
        return self.message(title, text, "error", on_close)

    def confirm(self, title: str, text: str = "", on_yes: Callable[[], Any] | None = None,
                on_no: Callable[[], Any] | None = None, yes: str = "OK", no: str = "Cancel",
                danger: bool = False) -> Dialog:
        return self.show(Dialog(title, text, [(yes, on_yes, "danger" if danger else "primary"), (no, on_no)],
                                "warning" if danger else "question"))

    def ask(self, title: str, text: str, buttons: list[Button], kind: str = "question") -> Dialog:
        """ Any set of buttons, each `(label, callback or None)` or `(label, callback, "primary" | "danger")`. """
        return self.show(Dialog(title, text, list(buttons), kind))

    def prompt(self, title: str, label: str = "", on_submit: Callable[[str], Any] | None = None, value: str = "",
               text: str = "", ok: str = "OK", cancel: str = "Cancel",
               validate: Callable[[str], str | None] | None = None,
               on_cancel: Callable[[], Any] | None = None) -> Dialog:
        """ Ask for a line of text; `on_submit(text)` gets it. """
        return self.show(Dialog(title, text, [(ok, on_submit, "primary"), (cancel, on_cancel)], value=value,
                                label=label, validate=validate))

    def custom(self, title: str, draw: Callable[[], Any], buttons: list[Button] | None = None, text: str = "") -> Dialog:
        """ A dialog with your own content: `draw()` runs inside it. Close it with the buttons or `dialog.close()`. """
        return self.show(Dialog(title, text, list(buttons or [("Close", None)]), draw=draw))

    def cancel_all(self) -> None:
        self._queue.clear()

    # ---------- Drawing ---------- #
    def draw(self) -> None:
        dialog = self.current
        if dialog is None:
            return
        name = dialog.window_name
        if not dialog._opened:
            imgui.open_popup(name)
        viewport = imgui.get_main_viewport()
        imgui.set_next_window_pos(viewport.get_work_center(), imgui.Cond_.appearing.value, imgui.ImVec2(0.5, 0.5))
        detachable = self.detachable if dialog.detachable is None else dialog.detachable
        if not detachable:
            # Pinned to the main window: dragged past its edge the dialog is cut off, where
            # otherwise it would get an OS window of its own.
            imgui.set_next_window_viewport(viewport.id_)
        pad = appearance.em(1.0)
        # A fixed width and a height that fits: text wraps at the edge and the buttons line up
        # with it, without the window chasing its own content.
        inner = min(self._content_width(dialog), max(appearance.em(12), viewport.work_size.x - pad * 4))
        imgui.set_next_window_size(imgui.ImVec2(inner + pad * 2, 0))
        imgui.push_style_var(imgui.StyleVar_.window_padding.value, imgui.ImVec2(pad, pad * 0.85))
        # (An OS window has square corners.)
        imgui.push_style_var(imgui.StyleVar_.window_rounding.value, 0.0 if dialog.detached else appearance.em(0.4))
        flags = (imgui.WindowFlags_.no_resize.value | imgui.WindowFlags_.no_saved_settings.value
                 | imgui.WindowFlags_.no_collapse.value | imgui.WindowFlags_.no_docking.value
                 | imgui.WindowFlags_.no_scrollbar.value)
        opened = imgui.begin_popup_modal(name, None, flags)[0]
        imgui.pop_style_var(2)
        if not opened:
            if dialog._opened:          # closed from outside (all popups were closed)
                self._queue.remove(dialog)
            return
        first_frame = not dialog._opened
        dialog._opened = True
        dialog.detached = imgui.get_window_viewport().id_ != viewport.id_
        chosen = self._draw_contents(dialog, first_frame)
        if chosen is not None or dialog._closed:
            imgui.close_current_popup()
        imgui.end_popup()
        if chosen is not None or dialog._closed:
            self._queue.remove(dialog)
            if chosen is not None:
                self._finish(dialog, chosen)

    @staticmethod
    def _button_widths(dialog: Dialog) -> tuple[list[float], float]:
        style = imgui.get_style()
        widths = [max(appearance.em(5.5), imgui.calc_text_size(b[0]).x + style.frame_padding.x * 2)
                  for b in dialog.buttons]
        return widths, sum(widths) + style.item_spacing.x * max(0, len(widths) - 1)

    def _content_width(self, dialog: Dialog) -> float:
        if dialog.width > 0:
            return appearance.em(dialog.width)
        text_width = 0.0
        if dialog.text:
            icon = _KIND_ICONS.get(dialog.kind, "")
            icon_width = imgui.calc_text_size(icon).x + imgui.get_style().item_spacing.x if icon else 0.0
            text_width = max(imgui.calc_text_size(line).x for line in dialog.text.splitlines() or [""]) + icon_width
        field = appearance.em(24) if dialog.value is not None else 0.0
        return max(appearance.em(20), min(appearance.em(32), text_width), field, self._button_widths(dialog)[1])

    def _draw_contents(self, dialog: Dialog, first_frame: bool) -> Button | None:
        if dialog.text:
            icon = _KIND_ICONS.get(dialog.kind, "")
            if icon:
                colour = dialog.kind if dialog.kind in ("success", "warning", "error", "info") else "accent"
                imgui.text_colored(appearance.color(colour), icon)
                imgui.same_line()
            imgui.push_text_wrap_pos(0.0)
            imgui.text_unformatted(dialog.text)
            imgui.pop_text_wrap_pos()
            imgui.dummy(imgui.ImVec2(0, appearance.em(0.3)))

        submit = False
        problem = None
        if dialog.value is not None:
            if dialog.label:
                imgui.text_disabled(dialog.label)
            imgui.set_next_item_width(-1)
            if first_frame:
                imgui.set_keyboard_focus_here()
            entered, dialog.value = imgui.input_text("##value", dialog.value,
                                                     imgui.InputTextFlags_.enter_returns_true.value
                                                     | imgui.InputTextFlags_.auto_select_all.value)
            submit = entered
            if dialog.validate is not None:
                problem = dialog.validate(dialog.value)
                if problem:
                    imgui.text_colored(appearance.color("error"), problem)
            imgui.dummy(imgui.ImVec2(0, appearance.em(0.3)))

        if dialog.draw is not None:
            dialog.draw()
            imgui.dummy(imgui.ImVec2(0, appearance.em(0.3)))

        # Buttons, right-aligned; the primary one answers Enter, the last one Escape.
        buttons = dialog.buttons
        widths, total = self._button_widths(dialog)
        imgui.set_cursor_pos_x(imgui.get_cursor_pos_x() + max(0.0, imgui.get_content_region_avail().x - total))
        if dialog.value is not None:
            enter = submit
        else:
            enter = _pressed(imgui.Key.enter) or _pressed(imgui.Key.keypad_enter)
        clicked_button = default_button = None
        for index, (button, width) in enumerate(zip(buttons, widths)):
            role = button[2] if len(button) > 2 else ""
            blocked = bool(problem) and index == 0 and dialog.value is not None
            if index:
                imgui.same_line()
            imgui.begin_disabled(blocked)
            size = imgui.ImVec2(width, 0)
            if role == "primary":
                clicked = widgets.primary_button(button[0], size)
            elif role == "danger":
                clicked = widgets.danger_button(button[0], size)
            else:
                clicked = imgui.button(button[0], size)
            imgui.end_disabled()
            if blocked:
                continue
            if clicked:
                clicked_button = button
            if default_button is None and (role in ("primary", "danger") or len(buttons) == 1):
                default_button = button
        # A button activated with the keyboard counts as clicked, so it wins over the default.
        if clicked_button is not None:
            return clicked_button
        if enter and default_button is not None:
            return default_button
        if buttons and _pressed(imgui.Key.escape):
            return buttons[-1]
        return None

    @staticmethod
    def _finish(dialog: Dialog, button: Button) -> None:
        callback = button[1] if len(button) > 1 else None
        if callback is None:
            return
        if dialog.value is not None and button is dialog.buttons[0]:
            callback(dialog.value)
        else:
            callback()


def _pressed(key) -> bool:
    return imgui.is_key_pressed(key, False)
