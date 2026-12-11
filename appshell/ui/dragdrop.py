"""
Drag-and-drop with arbitrary Python payloads.

The ImGui bindings can only carry an integer through a drag, so the object itself is parked
here under that integer while the drag is in flight.

    imgui.selectable(item.name, False)
    dragdrop.source("ITEM", item, preview=item.name)
    ...
    imgui.button("Trash")
    if (dropped := dragdrop.target("ITEM")) is not None:
        delete(dropped)
"""
from typing import Any

from imgui_bundle import imgui

_payloads: dict[int, Any] = {}


def payload(key: int) -> Any | None:
    """ The object parked under a delivered payload's integer (for custom drop targets). """
    return _payloads.get(key)


def source(payload_type: str, payload: Any, preview: str = "") -> bool:
    """ Call right after the item that can be dragged. Returns whether it is being dragged. """
    if not imgui.begin_drag_drop_source():
        return False
    key = id(payload) & 0x7FFFFFFF
    _payloads.clear()
    _payloads[key] = payload
    imgui.set_drag_drop_payload_py_id(payload_type, key)
    if preview:
        imgui.text(preview)
    imgui.end_drag_drop_source()
    return True


def target(payload_type: str) -> Any | None:
    """ Call right after the item that accepts drops. Returns the dropped object, if any. """
    result = None
    if imgui.begin_drag_drop_target():
        accepted = imgui.accept_drag_drop_payload_py_id(payload_type)
        if accepted is not None:
            result = _payloads.get(accepted.data_id)
        imgui.end_drag_drop_target()
    return result


def rect_target(payload_type: str, lo: imgui.ImVec2, hi: imgui.ImVec2, id: str) -> Any | None:
    """
    A drop target over a screen rectangle rather than the last item. Where it overlaps other
    targets that accept the payload, ImGui delivers it to the smallest one.
    """
    if not imgui.internal.begin_drag_drop_target_custom(imgui.internal.ImRect(lo, hi), imgui.get_id(id)):
        return None
    result = None
    accepted = imgui.accept_drag_drop_payload_py_id(payload_type)
    if accepted is not None:
        result = _payloads.get(accepted.data_id)
    imgui.end_drag_drop_target()
    return result


def hover_target(payload_type: str) -> tuple[Any | None, bool]:
    """
    Like `target`, but also reports hovering before the drop: returns `(payload, delivered)`
    while a matching drag is over the last item, so callers can draw their own drop indicator.
    """
    result, delivered = None, False
    if imgui.begin_drag_drop_target():
        flags = imgui.DragDropFlags_.accept_before_delivery.value | imgui.DragDropFlags_.accept_no_draw_default_rect.value
        accepted = imgui.accept_drag_drop_payload_py_id(payload_type, flags)
        if accepted is not None:
            result = _payloads.get(accepted.data_id)
            delivered = imgui.is_mouse_released(imgui.MouseButton_.left.value)
        imgui.end_drag_drop_target()
    return result, delivered
