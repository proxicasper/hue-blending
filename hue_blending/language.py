"""Shows our words in Krita's own language, where there is a file for it in languages/. What is missing there stays English.

A file holds {"the English words": "the same in that language"}, with %s and %d where a name or a number goes. The words are
only exchanged where they are shown: everywhere else in the code they are the English ones.
"""
import builtins
import json
import os
import re

from PyQt5.QtCore import QLocale

FOLDER = os.path.join(os.path.dirname(__file__), "languages")
SLOT = re.compile(r"%(?:\.\d)?[sdf]|%%")
_words, _patterns, _known = {}, [], {}


def of_krita():
    """Krita puts the languages chosen in its menu, the best first, where all of its parts look for them."""
    chosen = os.environ.get("LANGUAGE", "").split(":")
    return [name for name in chosen if name] or QLocale.system().uiLanguages()


def load(names=None):
    """English is the end of the search: who prefers it to the next language gets it."""
    _words.clear()
    _known.clear()
    _patterns.clear()
    for name in names or of_krita():
        short = re.split("[-_.@]", name)[0].lower()
        file = os.path.join(FOLDER, short + ".json")
        if short == "en":
            return
        if os.path.exists(file):
            with open(file, encoding="utf-8") as words:
                _words.update(json.load(words))
            break
    for english in sorted((text for text in _words if SLOT.search(text)), key=len, reverse=True):
        parts = SLOT.split(english)
        slots = SLOT.findall(english)
        if any(re.search(r"\w", part) for part in parts):       # more than only a number
            _patterns.append((re.compile("".join(
                re.escape(part) + ("%" if slot == "%%" else "(.+?)" if slot else "")
                for part, slot in zip(parts, [*slots, ""])), re.S), _words[english]))


def theirs(text):
    """One of Krita's own texts, as it shows it."""
    return getattr(builtins, "i18n", str)(text)


def said(text):
    """These words as they are to be shown."""
    if not _words or not isinstance(text, str) or not text:
        return text
    if text not in _known:
        if len(_known) > 5000:      # names and numbers that change all the time
            _known.clear()
        _known[text] = _found(text)
    return _known[text]


def _found(text):
    if text in _words:
        return _words[text]
    for pattern, theirs in _patterns:
        match = pattern.fullmatch(text)
        if match:
            fills = iter(match.groups())
            return SLOT.sub(lambda slot: "%" if slot.group() == "%%" else said(next(fills)), theirs)
    return "\n".join(map(said, text.split("\n"))) if "\n" in text else text


load()
