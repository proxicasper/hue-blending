"""The add-on's settings, kept in Krita's own settings file, and which screens it is for."""
import json

from krita import Krita

GROUP = "HueBlending"
_kept = {}      # read for every pen and mouse event, so do not ask Krita each time


def setting(name, default):
    if name not in _kept:
        try:
            _kept[name] = json.loads(Krita.instance().readSetting(GROUP, name, "null"))
        except ValueError:
            _kept[name] = None
    return default if _kept[name] is None else _kept[name]


def keep(name, value):
    _kept[name] = value
    Krita.instance().writeSetting(GROUP, name, json.dumps(value))
