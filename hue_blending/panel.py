"""The panel with the switch. It looks like Krita's other panels."""
from krita import DockWidget
from PyQt5.QtWidgets import QButtonGroup, QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .mixed_colours import STYLES
from .paint_smudge import mixing_style
from .settings import setting

NAME = "Hue Blending"
HIGH = 32           # of the buttons, so that a finger can hit them
LOOK = """
QPushButton { background: palette(button); color: palette(button-text); border: none; border-radius: 8px; }
QPushButton:hover { background: palette(light); }
QPushButton:checked { background: palette(highlight); color: palette(highlighted-text); }
"""                 # in the colours of Krita's theme, but one can see which is pressed
MODES = {"Paint": "Blends evenly, like real paint",
         "Prismatic": "Passes the hues in between, like a rainbow"}


class Panel(DockWidget):
    def __init__(self, blender, updates):
        super().__init__()
        self.blender, self.updates = blender, updates
        self.setWindowTitle(NAME)
        self.switch = self.button("Blend with my brush", "Your brush blends the colours on the picture instead of painting")
        self.switch.clicked.connect(lambda _checked: self.press(blender.switch))
        self.modes, modes = QButtonGroup(self), QHBoxLayout()
        modes.addWidget(QLabel("Mode"))
        for name in STYLES:
            choice = self.button(name, MODES.get(name, ""))
            choice.clicked.connect(lambda _checked, chosen=name: blender.set_mode(chosen))
            self.modes.addButton(choice)
            modes.addWidget(choice, 1)
        self.layers = QCheckBox("Blend across layers")
        self.layers.setMinimumHeight(HIGH)
        self.layers.setToolTip("Also picks up the colours of the other layers, and paints them on the one you are on")
        self.layers.clicked.connect(lambda _checked: blender.switch_layers())
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.news = self.button("", "Brings new versions of this add-on from GitHub")
        self.news.setCheckable(False)
        self.news.clicked.connect(lambda _checked: updates.open())
        inside = QWidget()
        inside.setStyleSheet(LOOK)
        rows = QVBoxLayout(inside)
        rows.addWidget(self.switch)
        rows.addLayout(modes)
        rows.addWidget(self.layers)
        rows.addWidget(self.status)
        rows.addStretch(1)
        rows.addWidget(self.news)
        self.setWidget(inside)
        blender.changed.connect(self.follow)
        self.follow()

    @staticmethod
    def button(name, hint):
        made = QPushButton(name)
        made.setCheckable(True)
        made.setMinimumHeight(HIGH)
        made.setToolTip(hint)
        return made

    def press(self, call):
        call()
        self.follow()       # the button changed by itself, even if nothing else did

    def follow(self):
        self.switch.setChecked(self.blender.on)
        for choice in self.modes.buttons():
            choice.setChecked(choice.text() == mixing_style())
        self.layers.setChecked(setting("blend_layers", True))
        self.status.setText(self.blender.status())
        self.news.setText(self.updates.label())

    def canvasChanged(self, _canvas):
        pass
