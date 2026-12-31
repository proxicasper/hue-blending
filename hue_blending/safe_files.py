"""Opening files that come from other people. Everything brush files have in them goes through here.

Nothing in a file is ever run, and nothing in it decides where something is saved. What is too large to be real is
refused before it is opened, as a tiny file can claim to unpack into more than the computer can hold.
"""
import os
import re
import zipfile
import zlib

from PyQt5.QtCore import QBuffer, QByteArray, QIODevice
from PyQt5.QtGui import QImageReader

MEGABYTE = 1024 * 1024
LARGEST_FILE = 1024 * MEGABYTE
LARGEST_PART = 60 * MEGABYTE        # no part of a brush is anywhere near this big
UNPACKED = 2048 * MEGABYTE          # all the parts of a file together
MOST_PARTS = 20000
MOST_DOTS = 40 * 1000 * 1000        # in one picture
PNG = b"\x89PNG\r\n\x1a\n"


class NotBrushes(Exception):
    """The file cannot be read as brushes. The text is for the user."""


class Unsafe(NotBrushes):
    def __init__(self):
        super().__init__("This file does not look safe, so it was not opened.")


class Damaged(NotBrushes):
    def __init__(self):
        super().__init__("This file is damaged, so its brushes could not be read.")


def whole(path):
    if os.path.getsize(path) > LARGEST_FILE:
        raise NotBrushes("This file is too large.")
    with open(path, "rb") as file:
        return file.read(LARGEST_FILE)


def plain(name):
    """Without anything that a file name cannot have."""
    allowed = re.sub(r"[^\w .,()&+-]", "", str(name)[:200])
    return " ".join(allowed.split()).strip(" .")[:60].strip(" .") or "Brushes"


def picture(data):
    """Only PNG, as that is all brushes use: every other kind would be one more way in. None if it is not one."""
    if data[:8] != PNG:
        return None
    data = QByteArray(data)
    buffer = QBuffer(data)
    buffer.open(QIODevice.ReadOnly)
    reader = QImageReader(buffer, b"png")
    reader.setAutoDetectImageFormat(False)
    size = reader.size()
    if not size.isValid() or size.width() * size.height() > MOST_DOTS:
        return None
    image = reader.read()
    return None if image.isNull() else image


class Archive:
    """A zip. Its parts are only ever read, never put anywhere by the names they have. Close it, or use "with"."""

    def __init__(self, path):
        if os.path.getsize(path) > LARGEST_FILE:
            raise NotBrushes("This file is too large.")
        try:
            self.zip = zipfile.ZipFile(path)
        except (zipfile.BadZipFile, ValueError, NotImplementedError, EOFError, UnicodeError):
            raise Damaged() from None
        self.parts = {part.filename: part for part in self.zip.infolist() if not part.is_dir()}
        if len(self.zip.infolist()) > MOST_PARTS or sum(part.file_size for part in self.zip.infolist()) > UNPACKED:
            self.close()
            raise Unsafe()

    def __enter__(self):
        return self

    def __exit__(self, *_problem):
        self.close()

    def close(self):
        self.zip.close()

    def names(self):
        return list(self.parts)

    def read(self, name, most=LARGEST_PART):
        """KeyError if there is no such part."""
        part = self.parts[name]
        if part.flag_bits & 1:
            raise NotBrushes("This file is locked with a password.")
        if part.file_size > most:
            raise Unsafe()
        try:
            return self.zip.read(part)          # no more than the size it says, or Python complains
        except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, NotImplementedError, OSError, ValueError):
            raise Damaged() from None
