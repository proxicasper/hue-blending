"""Hue blending for Krita's own brushes."""
from krita import DockWidgetFactory, DockWidgetFactoryBase, Extension, Krita

from . import diary, settings

settings.GROUP = "HueBlending"      # before anything is read

from .blender import Blender
from .panel import NAME, Panel

blender = Blender()
ACTIONS = {"hue_blending_switch": (NAME, blender.switch, "tools/scripts"),
           "hue_blending_mode": (NAME + ": next mode", blender.next_mode, ""),
           "hue_blending_layers": (NAME + ": blend across layers", blender.switch_layers, "")}


class HueBlending(Extension):
    def setup(self):
        pass

    def createActions(self, window):
        for name, (label, call, place) in ACTIONS.items():
            window.createAction(name, label, place).triggered.connect(lambda _checked=False, run=call: run())


diary.start()
krita = Krita.instance()
krita.addExtension(HueBlending(krita))
krita.addDockWidgetFactory(DockWidgetFactory("hue_blending", DockWidgetFactoryBase.DockRight, lambda: Panel(blender)))
