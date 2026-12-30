"""Running small programs on the graphics card, out of sight and without disturbing Krita's own drawing."""
import ctypes
from contextlib import contextmanager

from PyQt5.QtGui import (QOffscreenSurface, QOpenGLContext, QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat,
                         QOpenGLShader, QOpenGLShaderProgram, QSurfaceFormat, QVector2D, QVector3D)

# OpenGL's own numbers, which PyQt does not list
FLOAT_PICTURE, PICTURE, FIRST_UNIT, BLENDING, STRIP = 0x881A, 0x0DE1, 0x84C0, 0x0BE2, 5
ACROSS, DOWN, STOP_AT_THE_EDGE = 0x2802, 0x2803, 0x812F
SHRINK, ENLARGE, SMOOTH, RGBA, BYTES = 0x2801, 0x2800, 0x2601, 0x1908, 0x1401
FIRST_RESULT = 0x8CE0
CARD, DRIVER = 0x1F01, 0x1F02
FUNCTIONS = {"glViewport": 4, "glDisable": 1, "glActiveTexture": 1, "glBindTexture": 2,
             "glTexParameteri": 3, "glDrawArrays": 3, "glFinish": 0}

# A program with two results says "layout(location = 0) out vec4 ..." and so on.
DESKTOP = "#version 130\n#extension GL_ARB_explicit_attrib_location : enable\n"
MOBILE = "#version 300 es\nprecision highp float; precision highp sampler2D;\n"    # also Windows

CORNERS = """
in vec2 corner; out vec2 at;
void main() { at = corner; gl_Position = vec4(corner * 2.0 - 1.0, 0.0, 1.0); }
"""


class Card:
    """Raises RuntimeError if there is no OpenGL. share: a context whose pictures are used too"""

    def __init__(self, share=None):
        wanted = QSurfaceFormat()
        wanted.setRenderableType(QSurfaceFormat.defaultFormat().renderableType())
        self.context = QOpenGLContext()
        self.context.setFormat(wanted)
        if share is not None:
            self.context.setShareContext(share)
        if not self.context.create():
            raise RuntimeError("no OpenGL")
        self.surface = QOffscreenSurface()
        self.surface.setFormat(self.context.format())
        self.surface.create()
        with self.in_use():
            for name, inputs in FUNCTIONS.items():
                setattr(self, name, self.function(name, [ctypes.c_int] * inputs))
            self.glDrawBuffers = self.function("glDrawBuffers", [ctypes.c_int, ctypes.c_void_p])
            self.read = self.function("glReadPixels", [ctypes.c_int] * 6 + [ctypes.c_void_p])

    @contextmanager
    def in_use(self):
        """Krita draws with OpenGL too, so give it back what it was using."""
        before = QOpenGLContext.currentContext()
        surface = before.surface() if before is not None else None
        if not self.context.makeCurrent(self.surface):
            raise RuntimeError("OpenGL stopped working")
        try:
            yield
        finally:
            if surface is not None:
                before.makeCurrent(surface)
            else:
                self.context.doneCurrent()

    def name(self):
        """Which card and which version of its driver."""
        with self.in_use():
            ask = self.function("glGetString", [ctypes.c_uint], ctypes.c_char_p)
            return " ".join((ask(which) or b"?").decode(errors="replace") for which in (CARD, DRIVER))

    def function(self, name, inputs, gives=None):
        address = self.context.getProcAddress(name.encode())
        if not address:
            raise RuntimeError(name + " is missing")
        return ctypes.CFUNCTYPE(gives, *inputs)(int(address))

    def program(self, code):
        first = MOBILE if self.context.isOpenGLES() else DESKTOP
        made = QOpenGLShaderProgram()
        if not (made.addShaderFromSourceCode(QOpenGLShader.Vertex, first + CORNERS)
                and made.addShaderFromSourceCode(QOpenGLShader.Fragment, first + code) and made.link()):
            raise RuntimeError(made.log())
        made.places = {}        # where its inputs are, by name
        made.given = {}         # what they are now. The card remembers that, so only what is new has to be said
        made.corner = made.attributeLocation("corner")
        return made

    def canvas(self, size, exact=True, results=1):
        """results: how many pictures a program can draw at once there; textures() has them all"""
        kind = QOpenGLFramebufferObjectFormat()
        if exact:
            kind.setInternalTextureFormat(FLOAT_PICTURE)
        made = QOpenGLFramebufferObject(size, kind)
        for _ in range(results - 1):
            made.addColorAttachment(size, kind.internalTextureFormat())
        if not made.isValid():
            raise RuntimeError("no room on the graphics card")
        for picture in made.textures():
            self.glBindTexture(PICTURE, picture)
            for when in (SHRINK, ENLARGE):
                self.glTexParameteri(PICTURE, when, SMOOTH)
            for way in (ACROSS, DOWN):
                self.glTexParameteri(PICTURE, way, STOP_AT_THE_EDGE)
        return made

    def draw(self, program, onto, pictures, numbers, part):
        """Run a program over one part of a picture. numbers: a number, (x, y) or (x, y, z) each"""
        width, height = onto.width(), onto.height()
        onto.bind()
        results = len(onto.textures())
        self.glDrawBuffers(results, (ctypes.c_int * results)(*range(FIRST_RESULT, FIRST_RESULT + results)))
        self.glViewport(0, 0, width, height)
        self.glDisable(BLENDING)
        program.bind()
        for unit, (name, picture) in enumerate(pictures.items()):
            self.glActiveTexture(FIRST_UNIT + unit)
            self.glBindTexture(PICTURE, picture)
            self.give(program, name, unit)
        for name, value in numbers.items():
            self.give(program, name, float(value) if isinstance(value, (bool, int)) else value)
        left, right = part.left() / width, (part.right() + 1) / width
        top, bottom = part.top() / height, (part.bottom() + 1) / height
        program.enableAttributeArray(program.corner)
        program.setAttributeArray(program.corner, [(left, top), (right, top), (left, bottom), (right, bottom)])
        self.glDrawArrays(STRIP, 0, 4)
        program.disableAttributeArray(program.corner)

    @staticmethod
    def give(program, name, value):
        if program.given.get(name) == value:
            return
        program.given[name] = value
        if name not in program.places:
            program.places[name] = program.uniformLocation(name)
        if isinstance(value, tuple):
            value = (QVector2D if len(value) == 2 else QVector3D)(*value)
        program.setUniformValue(program.places[name], value)
