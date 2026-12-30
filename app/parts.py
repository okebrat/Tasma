"""Uzilgan kodlashni davom ettirish.

Kodlanayotgan bo'laklar <video>.part papkasida yig'iladi. Server o'chib yonsa yoki xizmat to'xtasa, u yerda qolgan
butun bo'laklar saqlanadi va ffmpeg aynan keyingi kadrdan boshlanadi: vaqtlari, chegaralari va kadrlari uzluksiz ishdagidek chiqadi.
"""
import json
import math
import os
import re
import shutil

NOTE = "ish.json"                                  # qaysi fayl uchun ekani, siqish darajalari, oxirgi urinish boshida nechta bo'lak bor edi
HEAD = "bor.json"                                  # shu sifatning oldingi urinishlarda tayyor bo'lgan bo'laklari


def load(path, other):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return other


def save(path, data):
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump(data, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".new", path)


def begin(home, sign):
    """Papkani ochadi. Boshqa fayl uchun qolgan bo'lsa, tozalanadi. Eslatmani qaytaradi."""
    note = load(os.path.join(home, NOTE), {})
    if note.get("sign") != sign:
        shutil.rmtree(home, ignore_errors=True)
        note = {"sign": sign}
    os.makedirs(home, exist_ok=True)
    save(os.path.join(home, NOTE), note)
    return note


def ready(home):
    """Hamma sifatda jami nechta bo'lak butun."""
    n = 0
    for name in os.listdir(home) if os.path.isdir(home) else []:
        if re.fullmatch(r"v\d+", name):
            have, end = gather(os.path.join(home, name))
            n += len(have) if end else max(0, len(have) - 1)       # oxirgisi har safar qaytadan kodlanadi
    return n


def moved(home):
    """Oxirgi urinishda ish oldinga siljiganmi: shunday bo'lsa, uzilishlar soniga qaramay davom ettiriladi."""
    return ready(home) > load(os.path.join(home, NOTE), {}).get("seen", 0)


def read_list(path):
    """([(soniya, fayl), ...], oxirigacha yozilganmi)"""
    out, secs, end = [], None, False
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("#EXTINF:"):
                    secs = line[8:].split(",")[0]
                elif line == "#EXT-X-ENDLIST":
                    end = True
                elif line and not line.startswith("#") and secs is not None:
                    out.append([secs, line])
                    secs = None
    except (OSError, UnicodeDecodeError):
        return [], False
    return out, end


def whole(path):
    """Bo'lak diskka to'liq yozilganmi: tok birdan o'chsa, oxirgi fayllar bo'sh yoki nol bilan to'lgan bo'lishi mumkin."""
    try:
        size = os.path.getsize(path)
        if not size or size % 188:
            return False
        with open(path, "rb") as f:
            for at in (0, size // 376 * 188, size - 188):
                f.seek(at)
                if f.read(1) != b"G":
                    return False
        return True
    except OSError:
        return False


def gather(folder):
    """Oldingi urinishdan qolgan butun bo'laklar: (ro'yxat, tugaganmi)."""
    index = os.path.join(folder, "index.m3u8")
    old = load(os.path.join(folder, HEAD), [])
    new, end = read_list(index)
    if new and new[0][1] != "%05d.ts" % len(old):  # yopilgan ro'yxat (boshidan), yoki tartib buzilgan
        old = [] if new[0][1] == "00000.ts" else old[:int(new[0][1].split(".")[0])]
    have = old + new
    if [x[1] for x in have] != ["%05d.ts" % i for i in range(len(have))]:
        return [], False
    for i in range(len(have)):
        # Boshidagilari allaqachon diskda, oxirgi o'ttiztasi tekshiriladi
        if i >= len(have) - 30 and not whole(os.path.join(folder, have[i][1])) or not os.path.exists(os.path.join(folder, have[i][1])):
            return have[:i], False
    return have, end and bool(have)


def cut(folder, have):
    """Faqat berilgan bo'laklar qoladi, ortiqchasi o'chadi."""
    os.makedirs(folder, exist_ok=True)
    names = {x[1] for x in have}
    save(os.path.join(folder, HEAD), have)
    for name in os.listdir(folder):
        if name != HEAD and name not in names:
            os.remove(os.path.join(folder, name))


def close(folder):
    """Hamma bo'laklar tayyor: umumiy ro'yxat yoziladi."""
    have, end = gather(folder)
    if not end:
        raise OSError("the list of pieces is incomplete")
    lines = ["#EXTM3U", "#EXT-X-VERSION:6", "#EXT-X-TARGETDURATION:%d" % max(math.ceil(float(x[0])) for x in have), "#EXT-X-MEDIA-SEQUENCE:0",
             "#EXT-X-PLAYLIST-TYPE:VOD", "#EXT-X-INDEPENDENT-SEGMENTS"]
    for secs, name in have:
        lines += ["#EXTINF:%s," % secs, name]
    path = os.path.join(folder, "index.m3u8")
    with open(path + ".new", "w", encoding="utf-8") as f:
        f.write("\n".join(lines + ["#EXT-X-ENDLIST"]) + "\n")
    os.replace(path + ".new", path)
    try:
        os.remove(os.path.join(folder, HEAD))
    except FileNotFoundError:
        pass


def edges(cuts, fps, duration, seg):
    """Bo'laklar qaysi kadrdan boshlanadi (birinchisidan tashqari)."""
    if cuts:
        return [math.ceil(float(x) * float(fps) - 1e-6) for x in cuts if float(x) > 0]
    return [math.ceil(k * seg * fps) for k in range(1, int((duration or 0) / seg) + 2)]


def usable(have, marks, fps):
    """Shu bo'laklardan nechtasining chegarasi kutilgan joyda: davomi aynan o'sha kadrdan boshlanishi uchun."""
    t = 0.0
    for i, (secs, _) in enumerate(have):
        t += float(secs)
        if i >= len(marks) or abs(t * float(fps) - marks[i]) > 0.6:
            return i
    return len(have)
