"""Subtitr matnlari: SRT, ASS/SSA va WebVTT o'qiladi, playerga doim bir xil sodda WebVTT beriladi."""
import html
import re

from langs import CODE

LIMIT = 5 << 20                                    # bitta subtitr fayli bundan katta bo'lmaydi
CUES = 30000
STAMP = r"(?:(\d{1,3}):)?(\d{1,2}):(\d{2})[.,](\d{1,3})"
TIMING = re.compile(r"\s*%s\s*-->\s*%s(.*)" % (STAMP, STAMP))
TAG = re.compile(r"</?([a-zA-Z][^\s>/]*)[^>]*>")
OVER = re.compile(r"\{([^{}]*)\}")
CYRILLIC = re.compile("[а-яёА-ЯЁўқғҳЎҚҒҲ]")


def decode(data):
    """Matn kodlashini o'zi aniqlaydi: eski .srt fayllar ko'pincha Windows-1251 da bo'ladi."""
    for mark, name in ((b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):
        if data.startswith(mark):
            return data.decode(name, "replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    text = data.decode("cp1251", "replace")
    letters = [x for x in text if x.isalpha()]
    # Kirill matnda harflarning ko'pi kirill bo'ladi, lotin matnda esa faqat bir nechta maxsus harf shunday chiqadi
    if sum(1 for x in letters if CYRILLIC.match(x)) > len(letters) * 0.4:
        return text
    return data.decode("cp1254", "replace")


def seconds(h, m, s, ms):
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def clean(text, ass=False):
    """(sodda matn, tepadami): qiyshiq, qalin va tagi chizilgan yozuv qoladi, rang va shriftlar tashlanadi."""
    top, drawing, out, slanted = False, False, [], False
    for k, piece in enumerate(OVER.split(text)):
        if k % 2:
            if not piece.startswith("\\") and not ass:
                out.append("{%s}" % piece)                  # SRT ichidagi oddiy qavs
                continue
            for x in re.findall(r"\\(an?\d+|p\d+|i[01]|r)", piece):
                if x[0] == "a":
                    n = int(re.sub(r"\D", "", x))
                    top = n in (7, 8, 9) if x.startswith("an") else n in (5, 6, 7)
                elif x[0] == "p":
                    drawing = x != "p0"
                elif (x == "i1") != slanted:
                    slanted = not slanted
                    out.append("<i>" if slanted else "</i>")
        elif not drawing:
            out.append(piece)
    text = "".join(out) + ("</i>" if slanted else "")
    if ass:
        text = text.replace("\\N", "\n").replace("\\n", "\n").replace("\\h", " ")
    text = TAG.sub(lambda m: "<%s%s>" % ("/" if m.group(0)[1] == "/" else "", m.group(1).lower()) if m.group(1).lower() in ("i", "b", "u") else "", text)
    text = re.sub(r"<(i|b|u)>(\s*)</\1>", r"\2", text)
    lines = [re.sub(r"[ \t\u00a0]+", " ", x).strip() for x in text.replace("\r", "").split("\n")]
    return "\n".join(x for x in lines if x), top


def parse(text):
    """[(boshi, oxiri, matn, tepadami)]; tanilmagan fayl uchun bo'sh ro'yxat."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    cues = ass_cues(text) if re.search(r"(?mi)^\s*\[events\]", text) else timed_cues(text)
    good, seen = [], set()
    for a, b, body, top in sorted(cues, key=lambda x: (x[0], x[1])):
        if body and b > a and (a, b, body) not in seen:
            seen.add((a, b, body))
            good.append((a, b, body, top))
    return good[:CUES]


def timed_cues(text):
    vtt, cues, now = text.lstrip().startswith("WEBVTT"), [], None

    def close():
        if not now:
            return
        body = now[3]
        if vtt:                                             # WebVTT'da matn birinchi bo'sh qatorgacha
            body = body[:body.index("")] if "" in body else body
        else:                                               # SRT'da matndan keyin keyingi yozuvning raqami turadi
            while body and not body[-1].strip():
                body.pop()
            if len(body) > 1 and body[-1].strip().isdigit() and not body[-2].strip():
                body.pop()
        words, top = clean(html.unescape("\n".join(body)) if vtt and "&" in "".join(body) else "\n".join(body))
        cues.append((now[0], now[1], words, top or now[2]))
    for line in text.split("\n"):
        m = TIMING.match(line)
        if m:
            close()
            g = m.groups()
            spot = re.search(r"\bline:(-?\d+)(%?)", g[8] or "")
            high = bool(spot) and (0 <= int(spot.group(1)) < (40 if spot.group(2) else 5))
            now = [seconds(*g[:4]), seconds(*g[4:8]), high, []]
        elif now:
            now[3].append(line.strip())
    close()
    return cues


def ass_cues(text):
    cues, names, inside = [], [], False
    for line in text.split("\n"):
        line = line.strip()
        if line.startswith("["):
            inside = line.lower() == "[events]"
        elif inside and line.lower().startswith("format:"):
            names = [x.strip().lower() for x in line[7:].split(",")]
        elif inside and line.lower().startswith("dialogue:") and "text" in names:
            row = dict(zip(names, line[9:].split(",", len(names) - 1)))
            a, b = (re.fullmatch(STAMP, (row.get(k) or "").strip()) for k in ("start", "end"))
            if a and b:
                cues.append((seconds(*a.groups()), seconds(*b.groups())) + clean(row.get("text") or "", True))
    return cues


def stamp(t):
    ms = max(0, int(round(t * 1000)))
    return "%02d:%02d:%02d.%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)


def dump(cues, shift=0):
    """WebVTT matni. shift: subtitr shuncha soniya kechroq chiqadi."""
    out = ["WEBVTT", ""]
    for a, b, body, top in cues:
        if b + shift <= 0:
            continue
        body = re.sub(r"&(?!(?:amp|lt|gt|nbsp|lrm|rlm);)", "&amp;", body)
        body = re.sub(r"<(?!/?[ibu]>)", "&lt;", body).replace("-->", "→")
        out += ["%s --> %s%s" % (stamp(a + shift), stamp(b + shift), " line:0" if top else ""), body, ""]
    return "\n".join(out)


def srt(cues):
    """Shu yozuvlarning SRT matni: kompyuterdagi playerlar va tahrirlash dasturlari uchun."""
    return "\n".join("%d\n%s --> %s\n%s\n" % (n, stamp(a).replace(".", ","), stamp(b).replace(".", ","), body) for n, (a, b, body, _) in enumerate(cues, 1))


WORDS = {"uz": ("uzbek", "ozbek", "o'zbek", "ўзбек", "узбек", "узбекский"), "ru": ("russian", "рус", "русский"), "en": ("english", "англ"), "tr": ("turkish", "turk"),
         "kk": ("kazakh",), "ky": ("kyrgyz",), "tg": ("tajik",), "ko": ("korean",), "ar": ("arabic",), "de": ("german",), "fr": ("french",), "es": ("spanish",),
         "uk": ("ukrainian",), "ja": ("japanese",), "zh": ("chinese",), "hi": ("hindi",), "it": ("italian",)}


def guess(filename, cues):
    """Til fayl nomidan (Film.uz.srt), bo'lmasa matnning o'zidan; bilib bo'lmasa bo'sh."""
    words = re.split(r"[^\w']+", filename.rsplit(".", 1)[0].lower().replace("‘", "'").replace("ʻ", "'").replace("_", " "))
    words = [w for w in words[1:] if w and w not in ("forced", "full", "sdh", "cc", "sub", "subs")]
    for w in words[-1:]:
        if w in CODE:
            return CODE[w]
        for code, longs in WORDS.items():
            if w in longs:
                return code
    text = " ".join(x[2] for x in cues[:400]).lower().replace("‘", "'").replace("ʻ", "'").replace("’", "'")
    letters = sum(1 for x in text if x.isalpha()) or 1
    cyr = len(CYRILLIC.findall(text))
    if cyr > letters * 0.5:
        if len(re.findall("[ўқғҳ]", text)) > cyr * 0.01:
            return "uz"
        return "uk" if len(re.findall("[іїєґ]", text)) > cyr * 0.01 else "ru" if not re.search("[әңөүұһ]", text) else ""
    found = {code: len(re.findall(r"\b(?:%s)\b" % words, text)) for code, words in
             (("uz", "va|bu|bilan|uchun|emas|kerak|men|sen|qayerda|nima|yo'q|ha|o'zi|ham"), ("en", "the|you|and|is|to|of|that|what|it's|i'm|not"), ("tr", "ve|bir|bu|için|değil|ne|ben|sen|evet|hayır|çok"))}
    best = max(found, key=found.get)
    total = sum(1 for _ in re.finditer(r"\w+", text)) or 1
    return best if found[best] > max(3, total * 0.03) and found[best] > 1.3 * sorted(found.values())[-2] else ""
