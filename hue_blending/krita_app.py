"""Asking Krita things and telling it what to do. Nothing in here draws or remembers anything."""
import time

from krita import Krita
from PyQt5 import sip
from PyQt5.QtCore import Q_ARG, QEventLoop, QMetaObject, QPoint, QRect, Qt, QTimer
from PyQt5.QtGui import QColor, qAlpha
from PyQt5.QtWidgets import QAbstractButton, QApplication, QDockWidget, QDoubleSpinBox, QMdiArea, QWidget

from . import diary

BRUSH_TOOL = "KritaShape/KisToolBrush"
CANVASES = ("KisOpenGLCanvas2", "KisQPainterCanvas")
_taking_back = False
instead = {}        # {command: something that may do it in its place, and then gives True}
_canvas = _area = None      # the ones found last; looking through all widgets is slow


# -- commands -------------------------------------------------------------------
def action(name):
    return Krita.instance().action(name)


def run(name):
    if name in instead and not _taking_back and instead[name]():
        return
    found = action(name)
    if found is not None and (name != "edit_undo" or found.isEnabled()):        # Qt would run it all the same
        forget_deleted()
        diary.note("run", name)
        found.trigger()


def can(name):
    """Whether that command can be used right now."""
    found = action(name)
    return found is not None and found.isEnabled()


def brush_shown():
    """Whether Krita draws the outline of the brush at the pointer."""
    return Krita.instance().readSetting("", "newOutlineStyle", "1") != "0"


# -- Krita's own widgets ----------------------------------------------------------
def slot(widget, name, *values):
    """Call one of Krita's own functions that have no Python name."""
    QMetaObject.invokeMethod(widget, name, Qt.DirectConnection, *(Q_ARG(type(v), v) for v in values))


def part(kind, within=None):
    widgets = within.findChildren(QWidget) if within is not None else QApplication.allWidgets()
    return next(w for w in widgets if w.metaObject().className() == kind)


# -- the drawing ----------------------------------------------------------------
def active_node(document=None):
    """The layer in use, or None.

    document.activeNode() lets everything run that waits its turn in Krita before it answers, also a timer or a stroke that
    waits for us in return, and then Krita freezes. The view answers at once. It only does not know which of many comes first, and it keeps a deleted one for a moment.
    """
    now = view()
    if document is None:
        document = now.document() if now is not None else None
    if document is None:
        return None
    if now is not None and now.document() == document:
        chosen = now.selectedNodes()
        if len(chosen) == 1 and chosen[0].parentNode() is not None:     # one without was just deleted
            return chosen[0]
    return document.activeNode()


class Pan:
    """Moves the view by parts of a pixel: Krita only takes whole ones, so what is left over is kept for the next time."""

    def __init__(self):
        self.x = self.y = 0.0

    def by(self, canvas, x, y):
        self.x, self.y = self.x + x, self.y + y
        whole = QPoint(int(self.x), int(self.y))
        self.x, self.y = self.x - whole.x(), self.y - whole.y()
        if not whole.isNull():
            canvas.pan(whole)


def drawings_area(window):
    """The part of Krita's window that has the drawings in it."""
    global _area
    if _area is None or sip.isdeleted(_area) or _area.window() is not window:
        _area = window.findChild(QMdiArea)
    return _area


def view():
    window = Krita.instance().activeWindow()
    found = window.activeView() if window else None
    if found is None or found.document() is None:
        return None
    area = drawings_area(window.qwindow())
    if area is not None and not area.subWindowList():
        return None         # Krita lists a closed drawing for as long as a script knows it
    return found


def is_pinned(node):
    """Whether it holds the pictures pinned to the canvas. Krita gives those as a vector layer with shapes of no kind."""
    if node.type() != "vectorlayer":
        return False
    shapes = node.shapes()
    return bool(shapes) and not any(shape.type() for shape in shapes)


def is_selected_area(node):
    """Krita keeps what is selected as a mask beside the layers, and does not list it either."""
    return node.type() == "selectionmask" and node.parentNode().parentNode() is None


def layers_in(parent):
    """The layers in a group or in document.rootNode(), the lowest first, as Krita's own list has them."""
    return [node for node in parent.childNodes() if not is_pinned(node) and not is_selected_area(node)]


def background_colour(document):
    """What the lowest layer is filled with, if that is one colour and nothing else. Otherwise None."""
    lowest = layers_in(document.rootNode())[:1]
    if not lowest or lowest[0].type() != "paintlayer" or lowest[0].childNodes():
        return None
    if not lowest[0].bounds().contains(QRect(0, 0, document.width(), document.height())):
        return None
    image = lowest[0].thumbnail(64, 64)
    dots = {image.pixel(x, y) for x in range(image.width()) for y in range(image.height())}
    colour = dots.pop() if len(dots) == 1 else 0
    return QColor(colour) if qAlpha(colour) == 255 else None


def is_canvas(widget):
    return widget is not None and widget.metaObject().className() in CANVASES


def canvas():
    """The widget the picture is drawn on."""
    global _canvas
    if _canvas is None or sip.isdeleted(_canvas) or not _canvas.isVisible():
        _canvas = next((w for w in QApplication.allWidgets() if is_canvas(w) and w.isVisible()), None)
    return _canvas


# -- the settings of Krita's current tool -----------------------------------------
def tool_dock():
    window = Krita.instance().activeWindow()
    return window.qwindow().findChild(QDockWidget, "sharedtooldocker") if window else None


def control(name):
    """One of the tool's settings, by its name inside Krita."""
    dock = tool_dock()
    return dock.findChild(QWidget, name) if dock is not None else None


_tools = {}         # {name: its button}


def is_tool(name):
    """Whether that tool of Krita's is in use. Its button in the toolbox knows, also when that is hidden."""
    window = Krita.instance().activeWindow()
    host = window.qwindow() if window else None
    button = _tools.get(name)
    if button is None or sip.isdeleted(button) or button.window() is not host:
        button = host.findChild(QAbstractButton, name) if host is not None else None      # slow: it looks through all of Krita
        _tools[name] = button
    return button is not None and button.isChecked()


def option(name, value=None):
    """Press that setting, or give it a value."""
    box = control(name)
    if box is None:
        return
    if value is None:
        box.click()
    else:
        box.setValue(value if isinstance(box, QDoubleSpinBox) else round(value))


# -- waiting ----------------------------------------------------------------------
def finish(document, seconds=60):
    """Lets Krita finish a change to the whole picture while it keeps redrawing.

    Waiting without that, and then changing the size again, makes Krita stop: it redraws parts that are gone.
    """
    end = time.monotonic() + seconds
    settle(60)
    while not document.tryBarrierLock():
        if time.monotonic() > end:
            return
        settle(20)
    document.unlock()
    settle(60)


def forget_deleted():
    """Krita keeps a deleted layer as the selected one until another is chosen, and its Transform tool can crash on it."""
    seen = view()
    if seen is None or all(node.parentNode() is not None for node in seen.selectedNodes()):
        return
    document = seen.document()
    active = active_node(document)
    if active is None:
        return
    other = next((node for node in layers_in(document.rootNode()) if node != active), None)
    if other is None:       # it is the only layer
        action("select_all_layers").trigger()
    else:
        document.setActiveNode(other)
        document.setActiveNode(active)


def settle(ms):
    """Krita starts some tools in the background; give it a moment without new input.

    Not with waitForDone(): that ends the transform which is just starting.
    """
    waiting = QEventLoop()
    QTimer.singleShot(ms, waiting.quit)
    waiting.exec_(QEventLoop.ExcludeUserInputEvents)
