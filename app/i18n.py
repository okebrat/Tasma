"""Languages of the panel and the player.

English is the source: it is written right in the code and serves as the key. Translations live in lang/<code>.json:
"ui" – panel and player (JavaScript, {0} placeholders), "server" – messages of the server itself (%s, %d placeholders).
Errors are stored in the database in English and translated only when shown, so switching the language changes them too.
Versions before 1.22 stored Uzbek texts: those are recognised as well.
"""
import json
import os
import re
from functools import lru_cache

HERE = os.path.dirname(os.path.abspath(__file__))
LANGS = {"en": "English", "uz": "O‘zbekcha", "kk": "Қазақша", "ru": "Русский", "be": "Беларуская", "uk": "Українська"}
HOLE = re.compile(r"%[.\d]*[a-z]")


def _load(code):
    with open(os.path.join(HERE, "lang", code + ".json"), encoding="utf-8") as f:
        return json.load(f)


BOOK = {code: _load(code) for code in LANGS if code != "en"}


def _shape(text):
    """'No file: %s' -> a pattern that recognises the finished message and gives back its parts."""
    out, at = "", 0
    for m in HOLE.finditer(text):
        kind = m.group(0)[-1]
        out += re.escape(text[at:m.start()]) + (r"(-?\d+)" if kind == "d" else r"(-?\d+\.\d+)" if kind == "f" else "(.*?)")
        at = m.end()
    return re.compile(out + re.escape(text[at:]) + r"\Z", re.S)


def _shapes():
    rows = []
    for old in (False, True):
        for en, uz in BOOK["uz"]["server"].items():
            text = uz if old else en
            if HOLE.search(text):
                rows.append((len(HOLE.sub("", text)), _shape(text), en))
    for book in BOOK.values():                       # default track names may have been saved in any language
        for en in ("Audio %d", "Subtitles %d"):
            rows.append((0, _shape(book["server"][en]), en))
    return [r[1:] for r in sorted(rows, key=lambda r: -r[0])]


SHAPES = _shapes()
OLD = {uz: en for en, uz in BOOK["uz"]["server"].items()}


@lru_cache(4096)
def tr(text, lang):
    """A finished message in another language. An unknown text (a file name, for example) stays as it is."""
    if not text:
        return text
    book = {} if lang == "en" else BOOK[lang]["server"]
    key = text if text in BOOK["uz"]["server"] else OLD.get(text)
    if key:
        return book.get(key, key)
    for shape, en in SHAPES:
        m = shape.match(text)
        if m:
            parts = iter(m.groups())
            return HOLE.sub(lambda _: tr(next(parts), lang), book.get(en, en))
    return text


def ui(text, lang):
    return re.sub(r"::\d$", "", text if lang == "en" else BOOK[lang]["ui"].get(text, text))


def _keys(*names):
    keys = set()
    for name in names:
        path = os.path.join(HERE, "static", name + ".js")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                keys |= {json.loads('"%s"' % k) for k in re.findall(r'\btr\("((?:[^"\\]|\\.)*)"', f.read())}
    return keys


PLAYER, CAMERA, EVENT = _keys("player", "roll", "tv", "text"), _keys("camera"), _keys("event")
GUEST, STUDIO = _keys("room", "guest"), _keys("room", "studio")


def player_book(lang, keys=PLAYER):
    """Only what the player (or the page for going live) itself needs: it is sent inside the page, without one more request."""
    return {} if lang == "en" else {k: BOOK[lang]["ui"][k] for k in sorted(keys) if k in BOOK[lang]["ui"]}


def best(accept):
    """The viewer's language by the browser; English if there is none of ours."""
    for code, _ in accept:
        code = code.split("-")[0].lower()
        if code in LANGS:
            return code
    return "en"
