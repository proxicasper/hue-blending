"""Any brush for any tool: the brush tool paints with it, the smudge tool blends and the eraser erases.

In Krita it is the brush that decides whether it paints or blends. So when a brush cannot do what the
tool is for, one of Krita's own brushes that can (see CARRIERS) gets its tip and grain for as long as
that takes. put_back() undoes that. Erasing is a switch of Krita's that it remembers for every brush,
so it is set again each time.
"""
from krita import Preset

from . import krita_app
from .brush_settings import BrushSettings
from .resources import resources

CARRIERS = {"colorsmudge": ("k) Blender Basic", "k) Blender Smear"), "paintbrush": ("b) Basic-1", "b) Basic-5 Size")}
CHANGES_PAINT = ("deformbrush", "filter")       # they blend in a way of their own


class State:
    tool = None         # "brush", "smudge" or "eraser"; None leaves brushes as they are
    worn = None         # (the brush that was chosen, the carrier that has its tip, the carrier's own settings)
    active = None       # Krita's name for the brush in use after the last change here
    erasing = False
    lent = False        # another brush or colour is in hand for a moment, see strokes. It is not what the user chose


def name():
    """The brush that was chosen."""
    view = krita_app.view()
    preset = view.currentBrushPreset() if view is not None else None
    if preset is None:
        return None
    return State.worn[0] if State.worn and preset.name() == State.worn[1] else preset.name()


def engine_for(brush, tool):
    """The kind of brush it must become for that tool, or None if it can stay as it is."""
    blends = brush.engine == "colorsmudge" and not (brush.is_on("PressureColorRate") and brush.number("ColorRateValue"))
    if tool == "smudge":
        return None if blends or brush.engine in CHANGES_PAINT else "colorsmudge"
    if tool == "brush":
        return "paintbrush" if blends or brush.text("CompositeOp") == "erase" else None
    if tool == "eraser":
        return "paintbrush" if brush.engine in CHANGES_PAINT + ("colorsmudge", "duplicate") else None
    return None


def take(brush, tool, size=None, opacity=None):
    """Use that brush for that tool."""
    view, found = krita_app.view(), resources("preset")
    if view is None or brush not in found:
        return
    put_back()
    State.tool = tool
    view.activateResource(found[brush])
    size, opacity = size or view.brushSize(), opacity or view.paintingOpacity()
    if tool is not None:
        own = BrushSettings(Preset(view.currentBrushPreset()).toXML())
        carrier = next((n for n in CARRIERS.get(engine_for(own, tool), ()) if n in found), None)
        if carrier is not None:
            erase(False)
            view.activateResource(found[carrier])
            preset = Preset(view.currentBrushPreset())
            State.worn = brush, carrier, preset.toXML()
            dressed = BrushSettings(State.worn[2])
            dressed.dress_as(own)
            preset.fromXML(dressed.xml())
        erase(tool == "eraser")
    view.setBrushSize(size)
    view.setPaintingOpacity(opacity)
    State.active = view.currentBrushPreset().name()


def erase(on):
    action = krita_app.action("erase_action")
    if action is not None and action.isChecked() != on:
        action.trigger()
    State.erasing = action is not None and action.isChecked()


def put_back():
    """Give the carrier its own settings again."""
    if State.worn is not None:
        _brush, carrier, settings = State.worn
        State.worn = None
        Preset(resources("preset")[carrier]).fromXML(settings)


def plain():
    """The chosen brush itself, for changing or saving it. again() goes back to the tool."""
    view, chosen = krita_app.view(), name()
    if view is None or chosen is None:
        return
    size, opacity = view.brushSize(), view.paintingOpacity()
    if State.worn is not None:
        put_back()
        view.activateResource(resources("preset")[chosen])
        view.setBrushSize(size)
        view.setPaintingOpacity(opacity)
    if State.tool is not None:
        erase(False)


def again():
    view = krita_app.view()
    if State.tool is not None and view is not None:
        take(name(), State.tool, view.brushSize(), view.paintingOpacity())
