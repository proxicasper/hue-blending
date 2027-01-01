"""The settings inside one of Krita's brushes, by plain names. Knows nothing about windows.

A brush has params, a tip (brush_definition) and options. An option is something like Size or Opacity:
a strength, and the sensors it changes with (pen pressure, speed, chance ...).
"""
import copy
import math
import re
import xml.etree.ElementTree as Tree

STRAIGHT = "0,0;1,1;"
STRAY = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")
ADDS = {"Scatter": "fuzzy", "h": "fuzzy", "s": "fuzzy", "v": "fuzzy", "Rotation": "drawingangle",
        "Mix": "pressure"}      # these do nothing at 0; the others do nothing at 100%
PATTERN, GRAIN_DEPTH, DEPTH = "Texture/Pattern/", "Texture/Strength/", "Texture/Strength/Value"
HAS = {"paintbrush": ("Size", "Opacity", "Flow", "Softness", "Ratio", "Rotation", "Scatter", "Spacing", "Darken",
                      "Mix", "h", "s", "v", "Mirror", "Rate", "Sharpness", GRAIN_DEPTH),
       "colorsmudge": ("Size", "Opacity", "SmudgeRate", "SmudgeRadius", "ColorRate", "Ratio", "Rotation", "Scatter",
                       "Spacing", "h", "s", "v", "Mirror", "Rate", GRAIN_DEPTH)}
LOOKS = ("Size", "Rotation", "Ratio", "Scatter", "Spacing", "Softness", "Texture/", "Mirror", "HorizontalMirror",
         "VerticalMirror", "requiredBrush")     # what the settings of a tip and its grain begin with
ALWAYS = ("Opacity", "Flow")    # have no switch of their own
SECOND, HALF = "MaskingBrush/", "MaskingBrush/Preset/"      # what the settings of the second brush in a double one begin with
MERGED = "Merged/"     # the tip of the first one, while the brush has a tip made out of both
LENT = MERGED + "SecondsGrain"  # whether that tip is made for the grain of the second one, see lent_grain
NORMAL = "normal"               # the way that needs such a tip; Krita knows the others itself
TIP_PARTS = ("brush_definition", "requiredBrushFile", "requiredBrushFilesList")
GRAIN = ("Texture/", "PressureTexture/")
MULTIPLY, SUBTRACT, HARD_MIX_SOFTER = "0", "1", "11"        # how Krita combines a grain with the tip
SECOND_HAS = ("Size", "Opacity", "Flow", "Ratio", "Rotation", "Scatter")        # the options Krita has for it
KINDS = {"png": "png_brush", "gbr": "gbr_brush", "gih": "gbr_brush", "svg": "svg_brush"}       # what Krita calls them


def lent_grain(params):
    """Settings for a grain that only shows in the second brush, for a tip with both in it. params: {name: text} of the brush

    Krita adds such a grain to the tip and leaves out what stays faint. So what is strongest in the tip has no grain, and
    The tip itself makes only the first brush that strong.
    """
    found = {name[len(HALF):]: text for name, text in params.items() if name.startswith(tuple(HALF + start for start in GRAIN))}
    number = lambda name, default: float(found.get(name) or default)
    bright, contrast = number(PATTERN + "Brightness", 0), max(0.05, number(PATTERN + "Contrast", 1))
    if found.get(PATTERN + "TexturingMode") == SUBTRACT:        # the same as multiplying with its opposite
        bright, found[PATTERN + "Invert"] = -bright, "false" if found.get(PATTERN + "Invert") == "true" else "true"
    return {**found, PATTERN + "Brightness": "%.5g" % (bright + 0.5 / contrast),
            PATTERN + "Contrast": "%.5g" % (number(DEPTH, 1) * contrast / 2), PATTERN + "TexturingMode": HARD_MIX_SOFTER,
            DEPTH: "1", "Texture/Strength/UseCurve": "false"}


def readable(xml):
    """Without the characters that old versions of Krita left in some brushes. Krita skips them, but they are not allowed."""
    return STRAY.sub("", xml if isinstance(xml, str) else xml.decode("utf-8", "replace"))


class BrushSettings:
    where = ""                  # what the names of its params begin with

    def __init__(self, xml):
        self.tree = Tree.fromstring(readable(xml))
        self.engine = self.tree.get("paintopid")
        self.params = {node.get("name"): node for node in self.tree.iter("param")}
        self.read_tip()
        if self.is_on(LENT):            # what it says about grain is not its own
            self.drop(*GRAIN)
        self.second = SecondSettings(self) if self.is_on(SECOND + "Enabled") or self.is_merged() else None
        self.alone = FirstSettings(self) if self.is_merged() else None

    def read_tip(self):
        tip = self.text("brush_definition")
        self.tip = Tree.fromstring(tip) if tip.strip() else None
        self.mask = self.tip.find("MaskGenerator") if self.tip is not None else None    # a tip Krita draws itself

    def keep_tip(self):
        if self.tip is not None:
            self.put("brush_definition", Tree.tostring(self.tip, encoding="unicode"))

    def xml(self):
        for brush in (self, self.second, self.alone):
            if brush is not None:
                brush.keep_tip()
        whole = self.tree
        if self.is_on(LENT) and self.lends_grain():
            whole = copy.deepcopy(self.tree)
            for name, text in lent_grain({name: node.text or "" for name, node in self.params.items()}).items():
                Tree.SubElement(whole, "param", {"name": name, "type": "string"}).text = text
        return Tree.tostring(whole, encoding="unicode")

    # -- params --------------------------------------------------------------------
    def text(self, name, default=""):
        node = self.params.get(self.where + name)
        return node.text or "" if node is not None else default

    def number(self, name, default=0.0):
        try:
            return float(self.text(name))
        except ValueError:
            return default

    def is_on(self, name):
        return self.text(name) == "true"

    def put(self, name, value):
        name = self.where + name
        node = self.params.get(name)
        if node is None:
            node = self.params[name] = Tree.Element("param", {"name": name, "type": "string"})
            self.tree.insert(0, node)
        node.text = str(value).lower() if isinstance(value, bool) else (
            "%.5g" % value if isinstance(value, float) else str(value))

    # -- options -------------------------------------------------------------------
    def has(self, option):
        return option in HAS.get(self.engine, ()) or "Pressure" + option in self.params

    def strength(self, option):
        if option in ADDS and not self.is_on("Pressure" + option):
            return 0.0
        return self.number(option + "Value", 1.0)

    def sensors(self, option):
        """{sensor: its curve}"""
        in_use = option in ALWAYS or self.is_on("Pressure" + option)
        # UseCurve is on unless the brush says otherwise
        if not in_use or self.text(option + "UseCurve", "true") == "false":
            return {}
        nodes, shared = self.sensor_nodes(option), self.shared_curve(option)
        return {sensor: shared or node.findtext("curve") or STRAIGHT for sensor, node in nodes.items()} or {
            "pressure": STRAIGHT}

    def sensor_nodes(self, option):
        """{sensor: all that Krita keeps about it}"""
        text = self.text(option + "Sensor").replace("<!DOCTYPE params>", "").strip()
        if not text:
            return {}
        root = Tree.fromstring(text)
        nodes = root.findall("ChildSensor") if root.get("id") == "sensorslist" else [root]
        return {node.get("id"): node for node in nodes}

    def shared_curve(self, option):
        """The one curve for everything it changes with, if it has that."""
        return self.text(option + "commonCurve") if self.text(option + "UseSameCurve", "true") == "true" else ""

    # -- switches of their own -------------------------------------------------------
    # -- the tip --------------------------------------------------------------------
    def is_spaced_by_krita(self):
        return self.tip.get("useAutoSpacing") == "1"

    def spacing(self):
        return float(self.tip.get("autoSpacingCoeff" if self.is_spaced_by_krita() else "spacing", 0.1))

    def spaced_over(self, size):
        """What the spacing is counted in, for a brush of that many pixels. Automatic grows slower than the brush does."""
        return math.sqrt(size) if self.is_spaced_by_krita() else size

    def gap(self, size):
        """Pixels from one dab to the next."""
        return self.spacing() * self.spaced_over(size)

    def dress_as(self, other):
        """Take over the tip and the grain of another brush, and how they change along a stroke."""
        self.put(PATTERN + "Enabled", False)
        self.put("CompositeOp", "normal")
        for node in Tree.fromstring(other.xml()).iter("param"):     # not other.params: it may have a grain that is lent
            name = node.get("name")
            if name.replace("Pressure", "", 1).startswith(LOOKS):
                if name in self.params:
                    self.tree.remove(self.params[name])
                self.tree.append(node)
                self.params[name] = node
        if other.tip is not None:
            self.tip, self.mask = other.tip, other.mask

    # -- double brushes ------------------------------------------------------------------
    def drop(self, *starts):
        """Forget all params that begin like that."""
        for name in [name for name in self.params if name.startswith(starts)]:
            self.tree.remove(self.params.pop(name))

    def is_merged(self):
        return MERGED + "brush_definition" in self.params

    def way(self):
        """How the two are combined."""
        return NORMAL if self.is_merged() else self.text(SECOND + "MaskingCompositeOp", "multiply")

    def has_grain(self):
        return self.is_on(PATTERN + "Enabled")

    def lends_grain(self):
        """Whether only the second one has a grain. In a tip made of both there is only room for one."""
        return self.second is not None and self.second.has_grain() and not self.has_grain()

    def grown(self):
        return self.number(MERGED + "Grown", 1.0)

    # -- the grain -------------------------------------------------------------------
class SecondSettings(BrushSettings):
    """The second brush inside a double one. It shares the params of the first and has no colour of its own."""
    where = HALF

    def __init__(self, first):
        self.first, self.tree, self.params, self.engine = first, first.tree, first.params, "paintbrush"
        self.second = self.alone = None
        self.read_tip()

    def has(self, option):
        """In a tip made of both it moves together with the first one."""
        return option in SECOND_HAS and not self.first.is_merged()


class FirstSettings(BrushSettings):
    """The first brush of a double one that has a tip made of both: its own tip, and all the rest as it is."""

    def __init__(self, whole):
        self.tree, self.params, self.engine = whole.tree, whole.params, whole.engine
        self.second = self.alone = None
        self.read_tip()

    def text(self, name, default=""):
        return super().text(MERGED + name if name in TIP_PARTS else name, default)

    def put(self, name, value):
        super().put(MERGED + name if name in TIP_PARTS else name, value)
