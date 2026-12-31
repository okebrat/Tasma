"""Every text in the code has a translation in every language, and the placeholders match."""
import ast
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
sys.path.insert(0, APP)
import i18n                                                          # noqa: E402

errors = []


def check(ok, text):
    if not ok:
        errors.append(text)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


used = {json.loads('"%s"' % k) for f in glob.glob(APP + "/static/*.js") for k in re.findall(r'\btr\("((?:[^"\\]|\\.)*)"', read(f))}
used |= {k for f in glob.glob(APP + "/templates/*.html") for k in re.findall(r'\bt\("([^"]+)"\)', read(f))}
used |= {k for f in glob.glob(APP + "/static/*.js") for pair in re.findall(r'\btr\([\w.]+ \? "([^"]*)" : "([^"]*)"', read(f)) for k in pair}
strings = set()
for f in glob.glob(APP + "/*.py"):
    strings |= {n.value for n in ast.walk(ast.parse(read(f))) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
shell = read(ROOT + "/deploy/tasma") + read(ROOT + "/install.sh")
shell = shell.replace("$1", "%s").replace("$BK", "%s")

base = i18n.BOOK["uz"]
for code, book in i18n.BOOK.items():
    for part, hole in (("ui", r"\{\d\}"), ("server", r"%[.\d]*[a-z]")):
        check(book[part].keys() == base[part].keys(), "%s/%s: keys differ: %s" % (code, part, sorted(book[part].keys() ^ base[part].keys())[:5]))
        for en, text in book[part].items():
            a, b = re.findall(hole, en), re.findall(hole, text)
            check(sorted(a) == sorted(b) if part == "ui" else a == b, "%s: placeholders: %r -> %r" % (code, en, text))
            check(text.strip() != "", "%s: empty: %r" % (code, en))
            check(not re.search(r"\s[.,:;!?](\s|$)", text), "%s: a space before the punctuation mark: %r" % (code, text))
            if part == "server":
                check(i18n.tr(en, "en") == en or "%" in en, "not recognised: %r" % en)
    check(not used - book["ui"].keys(), "%s: no translation: %s" % (code, sorted(used - book["ui"].keys())))
check(not base["ui"].keys() - used, "unused: %s" % sorted(base["ui"].keys() - used))
lost = [k for k in base["server"] if k not in strings and re.sub(r"%s$", "", k) not in strings and k not in shell]
check(not lost, "unused on the server: %s" % sorted(lost))

# whatever is raised or answered for the panel must be in the dictionary; what only the log and the terminal see is listed here
QUIET = {"cluster.py", "vault.py", "probe.py", "stats.py", "geo.py", "selftest.py"}
for f in glob.glob(APP + "/*.py"):
    for n in ast.walk(ast.parse(read(f))):
        if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) in ("bad", "Refused", "Bad", "Broken", "ValueError", "say") and os.path.basename(f) not in QUIET:
            for x in ast.walk(n):
                text = x.value if isinstance(x, ast.Constant) and isinstance(x.value, str) else ""
                if re.search(r"[a-z]{3,} [a-z]{2,}", text):
                    check(text in base["server"] or text + "%s" in base["server"], "%s: not translated: %r" % (os.path.basename(f), text))

# messages are recognised with their values, including the Uzbek ones stored by older versions
for text, code, want in (
        ("Yuklash to‘xtatildi.", "en", "The download was stopped."),
        ("Diskda joy yetmaydi: fayl 4.0 GB, bo‘sh joy 1.5 GB.", "en", "Not enough disk space: the file is 4.0 GB, free space is 1.5 GB."),
        ("There is no file at this link (404).", "uz", base["server"]["There is no file at this link (404)."]),
        ("“How many before the film”: enter a number from 0 to 4.", "ru", "«Сколько перед фильмом»: впишите число от 0 до 4."),
        ("holiday.mkv", "ru", "holiday.mkv"), (None, "ru", None), ("", "uk", "")):
    got = i18n.tr(text, code)
    check(got == want, "tr(%r, %s) = %r" % (text, code, got))
for accept, want in (([("ru-RU", 1), ("en", .9)], "ru"), ([("de", 1), ("uk", .5)], "uk"), ([("fr", 1)], "en"), ([], "en"), ([("uz-Latn-UZ", 1)], "uz")):
    check(i18n.best(accept) == want, "best(%r) = %s" % (accept, i18n.best(accept)))

# a panel that already worked stays Uzbek after the update; a new one is chosen at the first sign-in
import tempfile                                                       # noqa: E402
os.environ["TASMA_DATA"] = tempfile.mkdtemp()
os.environ.setdefault("TASMA_SECRET_KEY", "x")
os.environ.setdefault("TASMA_LINK_SECRET", "x")
import common                                                        # noqa: E402
common.init()
common.init()
con = common.db()
st = common.get_settings(con)
check((st["lang"], st["player_lang"]) == ("", "auto"), "a new installation: %s" % [st["lang"], st["player_lang"]])
con.execute("DELETE FROM settings WHERE key IN ('lang','player_lang')")
common.init()
st = common.get_settings(con)
check((st["lang"], st["player_lang"]) == ("uz", "uz"), "an updated one: %s" % [st["lang"], st["player_lang"]])

# no Uzbek text left in what people see
for f in glob.glob(APP + "/static/*.js"):
    if f.endswith(("davlatlar.js", "hls.min.js")):
        continue
    code = re.sub(r"(^|\s)//.*|/\*.*?\*/", "", read(f), flags=re.M)
    check(not re.search(r'"[^"\n]*[a-z][‘’][^"\n]*[‘][^"\n]*"', code), "Uzbek text in " + os.path.basename(f))

# a word known only from the Uzbek dictionary, written past tr(), is a forgotten text; these are names used inside the code
INNER = set("""asl asosiy davomi hammasi lenta qism saralash seriallar serial sokin sozlamalar statistika tanlov videolar efir yon serverlar domenlar korinish reklama
                yan fev mar apr may iyun iyul avg sen okt noy dek""".split())
WORD = re.compile(r"[a-z‘’]{3,}")
foreign = {w for t in base["ui"].values() for w in WORD.findall(t.lower())} - {w for t in base["ui"] for w in WORD.findall(t.lower())} - INNER | {"va", "ta", "dan", "gacha"}
for f in glob.glob(APP + "/static/*.js"):
    if not f.endswith(("davlatlar.js", "hls.min.js")):
        code = re.sub(r'\btr\("(?:[^"\\]|\\.)*"', "", re.sub(r"(^|\s)//.*|/\*.*?\*/", "", read(f), flags=re.M))
        for text in re.findall(r'"((?:[^"\\\n]|\\.)*)"', code):
            lost = set(re.findall(r"(?<![\w‘’#/.-])[a-z‘’]{2,}(?![\w‘’=-])", text.lower())) & foreign
            check(not lost, "%s: not translated: %r" % (os.path.basename(f), text))

# the panel shows the list of changes in its own language: the versions with translations have the same number of points everywhere
def points(path):
    return {p.split("\n")[0].strip(): len(re.findall(r"^- ", p, re.M)) for p in re.split(r"^## ", read(path), flags=re.M)[1:]}


english = points(ROOT + "/CHANGELOG.md")
check(read(APP + "/VERSION").strip() == next(iter(english)), "VERSION is not the first in CHANGELOG.md")
for code in i18n.LANGS:
    if code != "en":
        mine = points(ROOT + "/CHANGELOG.%s.md" % code)
        for v, n in english.items():
            if common.version_key(v) >= (1, 22, 0):
                check(mine.get(v) == n, "CHANGELOG.%s.md: %s has %s of %s points" % (code, v, mine.get(v), n))

print("\n".join("ERROR " + e for e in errors) or "Languages: %d interface and %d server texts in %d languages, all in place" % (len(base["ui"]), len(base["server"]), len(i18n.LANGS)))
sys.exit(1 if errors else 0)
