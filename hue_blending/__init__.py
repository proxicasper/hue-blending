"""Hue blending for Krita's own brushes."""
from krita import DockWidgetFactory, DockWidgetFactoryBase, Extension, Krita

from . import diary, settings

settings.GROUP = "HueBlending"      # before anything is read

from .blender import Blender
from .panel import NAME, Panel
from .update_window import ACTION, UpdateWindow

blender = Blender()
updates = UpdateWindow(blender.changed.emit)
blender.changed.connect(lambda: None if blender.on else updates.begin(asks=True))       # asks once, and not while blending
ACTIONS = {"hue_blending_switch": (NAME, blender.switch, "tools/scripts"),
           "hue_blending_mode": (NAME + ": next mode", blender.next_mode, ""),
           "hue_blending_layers": (NAME + ": blend across layers", blender.switch_layers, ""),
           "hue_blending_updates": (ACTION, updates.open, "tools/scripts")}


class HueBlending(Extension):
    def setup(self):
        pass

    def createActions(self, window):
        for name, (label, call, place) in ACTIONS.items():
            window.createAction(name, label, place).triggered.connect(lambda _checked=False, run=call: run())


diary.start()
krita = Krita.instance()
krita.addExtension(HueBlending(krita))
krita.addDockWidgetFactory(DockWidgetFactory("hue_blending", DockWidgetFactoryBase.DockRight, lambda: Panel(blender, updates)))
