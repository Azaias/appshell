"""
A panel that shows the application's log: level filters with counts, search, clear, copy
and follow-the-tail scrolling.

    app.ui.panels.add(appshell.ui.panels.LogPanel())      # collects the "appshell" and "app" loggers itself
    appshell.log.info("Ready")
"""
import logging

from imgui_bundle import imgui

from ... import log
from .. import appearance, icons, widgets
from .base import Panel

_LEVELS = (
    # (lowest level number, name, icon, palette colour)
    (logging.ERROR, "Errors", icons.ERROR, "error"),
    (logging.WARNING, "Warnings", icons.WARNING, "warning"),
    (logging.INFO, "Info", icons.INFO, "info"),
    (logging.DEBUG, "Debug", icons.BUG, "text_dim"),
)


def _bucket(level: int) -> int:
    for threshold, *_ in _LEVELS:
        if level >= threshold:
            return threshold
    return logging.DEBUG


class LogPanel(Panel):
    title = "Log"
    icon = icons.TERMINAL
    dock = "bottom"

    def __init__(self, buffer: "log.LogBuffer | None" = None, title: str | None = None):
        if title is not None:
            self.title = title
        # Without a buffer of its own to show, the panel collects both loggers while attached.
        self._owns_buffer = buffer is None
        self.buffer = buffer if buffer is not None else log.LogBuffer()
        self.search = ""
        self.shown = {threshold: threshold > logging.DEBUG for threshold, *_ in _LEVELS}
        self.follow = True
        self._seen_version = -1

    def on_attach(self) -> None:
        if self._owns_buffer:
            log.add_handler(self.buffer)

    def on_detach(self) -> None:
        if self._owns_buffer:
            log.remove_handler(self.buffer)

    def draw(self) -> None:
        entries = self.buffer.snapshot()
        self._toolbar(entries)
        imgui.separator()
        needle = self.search.lower()
        rows = [e for e in entries if self.shown[_bucket(e.level)] and (not needle or needle in e.message.lower())]
        if not imgui.begin_child("##log_lines", imgui.ImVec2(0, 0), 0, imgui.WindowFlags_.horizontal_scrollbar.value):
            imgui.end_child()
            return
        if not rows:
            widgets.empty_state("", "Nothing logged" if not entries else "Nothing matches the filter")
        else:
            was_at_bottom = imgui.get_scroll_y() >= imgui.get_scroll_max_y() - 1.0
            with widgets.font(appearance.fonts.mono):
                self._lines(rows)
            if self.follow and self.buffer.version != self._seen_version and (was_at_bottom or self._seen_version < 0):
                imgui.set_scroll_here_y(1.0)
        self._seen_version = self.buffer.version
        imgui.end_child()

    def _toolbar(self, entries) -> None:
        if widgets.icon_button(icons.DELETE, "Clear"):
            self.buffer.clear()
        imgui.same_line()
        if widgets.icon_button(icons.COPY, "Copy everything shown"):
            needle = self.search.lower()
            imgui.set_clipboard_text("\n".join(
                f"[{e.time}] {logging.getLevelName(e.level)}: {e.message}" for e in entries
                if self.shown[_bucket(e.level)] and (not needle or needle in e.message.lower())))
        imgui.same_line()
        _, self.follow = widgets.toggle_button(icons.ICON_FA_ANGLES_DOWN, self.follow, "Follow new messages")
        counts = {threshold: 0 for threshold, *_ in _LEVELS}
        for entry in entries:
            counts[_bucket(entry.level)] += 1
        for threshold, name, icon, colour in _LEVELS:
            imgui.same_line()
            on = self.shown[threshold]
            tint = appearance.color(colour) if on else widgets.style_color(imgui.Col_.text_disabled)
            with widgets.colors(text=tint, button=widgets.style_color(imgui.Col_.button) if on else imgui.ImVec4(0, 0, 0, 0)):
                if imgui.button(f"{icon} {counts[threshold]}##level{threshold}"):
                    self.shown[threshold] = not on
            widgets.tooltip(f"{'Hide' if on else 'Show'} {name.lower()}")
        imgui.same_line()
        _, self.search = widgets.search_box("log_search", self.search, "Filter")

    def _lines(self, rows) -> None:
        colours = {threshold: appearance.color(colour) for threshold, _, _, colour in _LEVELS}
        colours[logging.INFO] = widgets.style_color(imgui.Col_.text)
        dim = widgets.style_color(imgui.Col_.text_disabled)
        # Only the visible rows are submitted; messages can span several lines, so rows are
        # clipped by their first line and the rest is shown in a tooltip.
        clipper = imgui.ListClipper()
        clipper.begin(len(rows))
        while clipper.step():
            for index in range(clipper.display_start, clipper.display_end):
                entry = rows[index]
                first, _, more = entry.message.partition("\n")
                imgui.text_colored(dim, entry.time)
                imgui.same_line()
                imgui.text_colored(colours[_bucket(entry.level)], first + ("  …" if more else ""))
                if more and imgui.is_item_hovered():
                    imgui.set_tooltip(entry.message[:4000])
                if imgui.begin_popup_context_item(f"##log_row{entry.seq}"):
                    if imgui.menu_item("Copy", "", False)[0]:
                        imgui.set_clipboard_text(entry.message)
                    imgui.end_popup()
        clipper.end()
