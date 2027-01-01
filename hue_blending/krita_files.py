"""The files Krita keeps its brushes, tips and patterns in. Its scripts only get small copies of the pictures."""
import os
import struct
import zipfile

from PyQt5.QtGui import QImage

from .krita_folder import resource_folder
from .resources import ask
from .safe_files import MOST_DOTS, NotBrushes, picture

FILES = """SELECT resources.name, resource_types.name, versioned_resources.filename, versioned_resources.md5sum,
    storages.location FROM versioned_resources
    JOIN resources ON resources.id = versioned_resources.resource_id
    JOIN resource_types ON resource_types.id = resources.resource_type_id
    JOIN storages ON storages.id = versioned_resources.storage_id
    WHERE resource_types.name IN ('paintoppresets', 'brushes', 'patterns') ORDER BY resources.status DESC, versioned_resources.version DESC"""
ONE = """SELECT versioned_resources.filename, storages.location FROM versioned_resources
    JOIN resources ON resources.id = versioned_resources.resource_id
    JOIN resource_types ON resource_types.id = resources.resource_type_id
    JOIN storages ON storages.id = versioned_resources.storage_id
    WHERE resource_types.name = ? AND ? IN (versioned_resources.filename, resources.name)
    ORDER BY resources.status DESC, versioned_resources.version DESC"""
GREYS = {1: QImage.Format_Grayscale8, 3: QImage.Format_RGB888, 4: QImage.Format_RGBA8888}      # by bytes for each dot


def files():
    """Every brush, tip and pattern Krita knows: [(name, kind, file name, md5, bundle)], newest first, with
    those that were deleted behind all others."""
    return ask(FILES) or []


def content(kind, name, home):
    folder = resource_folder()
    if not home:
        path = os.path.join(folder, kind, name)
        if os.path.exists(path):
            with open(path, "rb") as file:
                return file.read()
        return None
    path = os.path.join(folder, home)
    if not os.path.isfile(path):
        return None
    with zipfile.ZipFile(path) as archive:
        inside = kind + "/" + name
        return archive.read(inside) if inside in archive.namelist() else None


def picture_of_file(kind, name):
    """The whole picture of a tip or a pattern, dark where a tip paints. None if it cannot be read. kind: Krita's folder"""
    for file, home in ask(ONE, kind, name) or []:
        data = content(kind, file, home)
        if data is None:
            continue
        try:
            found = decoded(data, file.rsplit(".", 1)[-1].lower())
        except (NotBrushes, ValueError, IndexError, struct.error):
            continue
        if found is not None and not found.isNull():
            return found
    return None


def decoded(data, ending):
    if ending == "gih":         # Gimp's tips that change: the first of them, after two lines about all of them
        return gimps(data.split(b"\n", 2)[2], True)
    if ending in ("gbr", "pat"):
        return gimps(data, ending == "gbr")
    return QImage.fromData(data) if ending == "svg" else picture(data)


def gimps(data, tip):
    """A picture as Gimp writes them. In a grey tip it is bright where it paints."""
    start, _version, wide, high, each = struct.unpack_from(">5I", data)
    dots = data[start:start + wide * high * each]
    if each not in GREYS or not 0 < wide * high <= MOST_DOTS or len(dots) < wide * high * each:
        raise ValueError("no picture")
    found = QImage(dots, wide, high, wide * each, GREYS[each]).copy()        # or it would need the bytes to stay
    if tip and each == 1:
        found.invertPixels()
    return found
