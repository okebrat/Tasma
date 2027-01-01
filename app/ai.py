"""AI subtitr: videoning ovozidan vaqtli matn yaratadi. Hammasi shu serverning o'zida, hech narsa tashqariga yuborilmaydi.

Alohida xizmat (tasma-ai), eng past ustuvorlikda. Navbatdagi ishni bola jarayon bajaradi: xotira tugasa yoki dastur qulasa, faqat o'sha ish
to'xtaydi. Topilgan gaplar bittadan faylga yozib boriladi, shuning uchun server o'chsa yoki video tayyorlash boshlanib, ish chetga
surilsa, u qolgan joyidan davom etadi.

Fayllar video papkasida: meta/<video>/ai<ish>.jsonl – ketayotgan ish, ai<ish>.json – tahrirlanadigan matn.
"""
import array
import json
import os
import re
import select
import shutil
import signal
import subprocess
import sys
import time

import cluster
import common as c
import subs

BOX = os.environ.get("TASMA_AI", "/opt/tasma-ai")                  # aiset.py o'rnatadi
TAG = "cp%d%d" % sys.version_info[:2]
RATE = 16000
LONG, GAP, PAD = 18, 0.7, 0.25                                     # bir marta tinglanadigan bo'lak: eng uzuni, qo'shiladigan oraliq, ikki chetidagi zaxira (soniya)
WIDE, LAST, SHORT = 42, 6.5, 1.0                                   # subtitr qatoridagi harflar, bitta yozuv ekranda eng ko'pi va eng kami bilan turadigan vaqt
READ = 17                                                          # bir soniyada o'qiladigan harflar
EAR, LEVEL = 0.4, ""                                                # nutqni sezish chegarasi, tinglashdan oldingi ovoz balandligi
SPARE = 400                                                        # model xotirasidan tashqari bo'sh turishi kerak bo'lgan MB
TRIES = 3
MARK = "AI"                                                        # yo'lak nomidagi belgi: "O'zbekcha (AI)"

BUSY, MEMORY, DISK, AWAY = "video", "memory", "disk", "source"     # navbatdagi ish nega hozir boshlanmayapti
STALE = "The file of this video was replaced, so this text may not match it."
LOST = "Recognition stopped halfway %d times. The usual reason is that the server runs out of memory."
NO_SOUND = "The audio of this video could not be read."
NO_TEXT = "The text of this subtitle is not on this server."


def installed():
    """O'rnatilgan dastur va model haqida: {"engine", "model", "name", "ram", "langs", ...}; yo'q bo'lsa, None."""
    try:
        with open(os.path.join(BOX, "ready.json"), encoding="utf-8") as f:
            d = json.load(f)
        if d.get("py", TAG) != TAG:                                  # Ubuntu yangilanib, Python boshqa bo'lgan: dastur qismini qayta o'rnatish kerak
            return None
        return d if os.path.isdir(os.path.join(BOX, d["engine"])) and os.path.isdir(os.path.join(BOX, d["model"])) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def raw_path(job):
    return c.meta_path(job["video_id"], "ai%s.jsonl" % job["id"])


def text_path(job):
    return c.meta_path(job["video_id"], "ai%s.json" % job["id"])


def load_text(job):
    """Tahrirlanadigan matn: [[boshi, oxiri, matn], ...]; yo'q bo'lsa, None."""
    try:
        with open(text_path(job), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def forget(con, job):
    con.execute("DELETE FROM ai WHERE id=?", (job["id"],))
    for path in (raw_path(job), text_path(job)):
        try:
            os.remove(path)
        except OSError:
            pass


# ---- so'zlardan subtitr ----------------------------------------------------------

def spread(tokens, times, start, stop):
    """Model bergan bo'g'inlardan so'zlar: [(boshi, oxiri, so'z)]. Yangi so'z bo'sh joy bilan boshlanadi."""
    out, fresh = [], True                                          # fresh: bo'sh joyning o'zi alohida bo'g'in bo'lib kelgan
    for token, t in zip(tokens, times):
        token, t = token.replace("\u2581", " "), min(start + t, stop)
        fresh = fresh or token[:1] == " "
        if token.strip() and fresh:
            out.append([t, t, token.strip()])
            fresh = False
        elif token.strip():
            out[-1][2] += token.strip()
            if re.search(r"\w", token):                            # tinish belgisi so'zdan keyinroq chiqadi, lekin aytilmaydi
                out[-1][1] = t
    for k, x in enumerate(out):                                    # oxirgi bo'g'in aytilib bo'lguncha yana biroz vaqt o'tadi
        x[1] = min(x[1] + 0.3, stop, out[k + 1][0] if k + 1 < len(out) else stop)
    return [(round(a, 2), round(max(a, b), 2), w) for a, b, w in out]


def weight(word, pause):
    """Shu so'zdan keyin bo'lish qanchalik o'rinli."""
    return (4 if re.search(r"[.?!…][\"»”’)]*$", word) else 2 if re.search(r"[,;:–—-][\"»”’)]*$", word) else 0) + min(3, pause * 3)


def compose(words):
    """So'zlardan o'qishga qulay yozuvlar: [[boshi, oxiri, matn], ...]. Gap oxirida, pauzada yoki sig'may qolganda bo'linadi."""
    groups, now = [], []
    size = lambda g: sum(len(x[2]) + 1 for x in g) - 1
    for w in words:
        if now:
            pause, full = w[0] - now[-1][1], re.search(r"[.?!…][\"»”’)]*$", now[-1][2])
            if pause > 1.2 or full and (pause > 0.25 or size(now) > 24 or now[-1][1] - now[0][0] > 2):
                groups.append(now)
                now = []
        now.append(w)
        while len(now) > 1 and (size(now) > WIDE * 2 or now[-1][1] - now[0][0] > LAST or not fold(" ".join(x[2] for x in now))):
            best = max(range(1, len(now)), key=lambda k: weight(now[k - 1][2], now[k][0] - now[k - 1][1]) + 3 * min(size(now[:k]), size(now[k:])) / (WIDE * 2))
            groups.append(now[:best])
            now = now[best:]
    if now:
        groups.append(now)
    out = []
    for k, g in enumerate(groups):
        a, text = g[0][0], " ".join(x[2] for x in g)
        after = groups[k + 1][0][0] - 0.05 if k + 1 < len(groups) else 1e9
        b = min(max(g[-1][1] + 0.2, a + SHORT, a + min(LAST, len(text) / READ)), max(after, a + 0.2))
        out.append([round(a, 2), round(b, 2), fold(text) or text])
    return out


def fold(text):
    """Bir yoki ikki qator; ikki qatorga sig'masa, None."""
    if len(text) <= WIDE:
        return text
    words, best = text.split(" "), None
    for k in range(1, len(words)):
        a, b = " ".join(words[:k]), " ".join(words[k:])
        if max(len(a), len(b)) <= WIDE:
            cost = abs(len(a) - len(b)) - (12 if re.search(r"[,;:.?!…–—]$", a) else 0)
            if best is None or cost < best[0]:
                best = cost, a + "\n" + b
    return best and best[1]


def check(cues, duration=None):
    """Paneldan kelgan matn -> tozalangan ro'yxat. Xato bo'lsa, qaysi qatorda ekani bilan ValueError: qator jim tashlab ketilmaydi."""
    if not isinstance(cues, list):
        raise ValueError("The list of subtitles is wrong. Refresh the page.")
    if len(cues) > subs.CUES:
        raise ValueError("There are too many lines: up to %d are allowed." % subs.CUES)
    out = []
    for n, x in enumerate(cues, 1):
        try:
            a, b, text = float(x[0]), float(x[1]), str(x[2])
        except (TypeError, ValueError, IndexError, KeyError):
            raise ValueError("Line %d: the time is written incorrectly." % n)
        text = "\n".join(t for t in (" ".join(t.split()) for t in text.replace("\r", "\n").split("\n")) if t)
        if not (0 <= a < 360000 and 0 <= b < 360000):                # nan ham o'tmaydi
            raise ValueError("Line %d: the time is written incorrectly." % n)
        if b - a < 0.05:
            raise ValueError("Line %d: the end must be after the start." % n)
        if duration and a >= duration + 1:
            raise ValueError("Line %d starts after the end of the video." % n)
        if not text:
            raise ValueError("Line %d is empty. Write the text or delete the line." % n)
        if len(text) > 500:
            raise ValueError("Line %d is too long: up to 500 characters are allowed." % n)
        out.append([round(a, 3), round(b, 3), text])
    out.sort(key=lambda x: (x[0], x[1]))
    return out


def language(cues, label):
    """Matnning tili: alifbosi va so'zlaridan bilinsa o'sha, bo'lmasa ovoz yo'lagining belgisi."""
    found = subs.guess("", [(a, b, t, False) for a, b, t in cues])
    same = {"ru": "ru be uk kk ky tg tt ba", "uz": "uz", "en": "en", "tr": "tr az tk"}.get(found, found)      # bir-biriga yaqin yozuvlarda yorliq ishonchliroq
    return label if label and (not found or label in same.split()) else found


# ---- bola jarayon: ovozni tinglash ---------------------------------------------------

def engine(box):
    """O'rnatilgan dastur va modeldan: (sherpa_onnx, taniydigan obyekt)."""
    sys.path.insert(0, os.path.join(BOX, box["engine"]))
    import sherpa_onnx
    f = lambda name: os.path.join(BOX, box["model"], name)
    rec = sherpa_onnx.OfflineRecognizer.from_transducer(encoder=f("encoder.onnx"), decoder=f("decoder.onnx"), joiner=f("joiner.onnx"), tokens=f("tokens.txt"),
                                                         num_threads=threads(), feature_dim=box.get("dim", 64), model_type="nemo_transducer")
    return sherpa_onnx, rec


def threads():
    """Ikki yadroli serverda bitta oqim: panel, efir va video uzatishga joy qoladi."""
    n = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1
    return max(1, min(4, n // 2))


class Ears:
    """Ovoz oqimidan gapirilgan joylarni ajratadi: take(pcm) -> [(boshi, oxiri, namunalar)]. Yaqin gaplar bitta bo'lakka qo'shiladi."""

    def __init__(self, sherpa, vad, start=0.0):
        conf = sherpa.VadModelConfig()
        conf.silero_vad.model, conf.sample_rate = vad, RATE
        conf.silero_vad.threshold, conf.silero_vad.min_silence_duration = EAR, 0.3
        conf.silero_vad.min_speech_duration, conf.silero_vad.max_speech_duration = 0.2, LONG - 4
        self.step, self.vad = conf.silero_vad.window_size, sherpa.VoiceActivityDetector(conf, buffer_size_in_seconds=60)
        self.start, self.kept, self.base, self.fed, self.group, self.floor = start, array.array("h"), 0, 0, None, 0

    def now(self):
        """Qayergacha tinglab bo'lingan: shu joydan davom ettirsa, hech narsa yo'qolmaydi."""
        at = self.group[0] if self.group else self.vad.current_segment.start if self.vad.is_speech_detected() else self.fed
        return self.start + max(0, at - PAD * RATE) / RATE

    def take(self, pcm):
        self.kept.extend(pcm)
        out = []
        while self.base + len(self.kept) - self.fed >= self.step:
            at = self.fed - self.base
            self.vad.accept_waveform([x / 32768 for x in self.kept[at:at + self.step]])
            self.fed += self.step
            out += self.found()
            if self.group and self.fed - self.group[1] > (GAP + 0.3) * RATE and not self.vad.is_speech_detected():
                out.append(self.cut())
        quiet = self.group[0] if self.group else self.fed - 40 * RATE
        if quiet - RATE - self.base > 10 * RATE:                       # kerak bo'lmaydigan ovoz xotirada turmaydi
            drop = quiet - RATE - self.base
            self.kept, self.base = self.kept[drop:], self.base + drop
        return out

    def found(self):
        out = []
        while not self.vad.empty():
            a, n = self.vad.front.start, len(self.vad.front.samples)
            self.vad.pop()
            if self.group and (a - self.group[1] > GAP * RATE or a + n - self.group[0] > LONG * RATE):
                out.append(self.cut())
            self.group = [self.group[0] if self.group else a, a + n]
        return out

    def cut(self):
        pad = int(PAD * RATE)
        a, b = max(self.group[0] - pad, self.floor, self.base), min(self.group[1] + pad, self.base + len(self.kept))
        self.floor, self.group = self.group[1], None
        return self.start + a / RATE, self.start + b / RATE, [x / 32768 for x in self.kept[a - self.base:b - self.base]]

    def end(self):
        self.vad.flush()
        out = self.found()
        return out + ([self.cut()] if self.group else [])


def hear(task):
    """Bola jarayon. Topilgani faylga, borishi chiqishga yoziladi: har qatorda {"at": soniya}."""
    box = installed()
    sherpa, rec = engine(box)
    ears = Ears(sherpa, os.path.join(BOX, box["model"], "vad.onnx"), task["at"])
    remote = ["-reconnect", "1", "-reconnect_on_network_error", "1", "-rw_timeout", "20000000"] if task["src"].startswith("http") else []
    # 5.1 ovozda gap asosan o'rta kanalda: musiqa va effektlar kamroq xalaqit beradi
    mix = ["-af", ",".join(x for x in ("pan=mono|c0=0.7*FC+0.3*FL+0.3*FR" if task["ch"] == 6 else "aresample=%d,aformat=channel_layouts=mono" % RATE, LEVEL) if x)]
    # davom etganda -ss manbadan keyin turadi: HLS'da oldin qo'yilsa, bo'lak boshiga sakrab, vaqtlar bir necha soniyaga surilib ketadi
    p = subprocess.Popen(["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", *remote, "-i", task["src"], *(["-ss", "%.3f" % task["at"]] if task["at"] else []),
                          "-map", "0:a:0", "-vn", *mix, "-ac", "1", "-ar", str(RATE), "-f", "s16le", "pipe:1"], stdout=subprocess.PIPE)
    told, kept, got = task["at"], task["at"], 0
    with open(task["out"], "a", encoding="utf-8") as out:
        def note(to, words=()):
            nonlocal kept
            kept = to
            out.write(json.dumps({"to": round(to, 2), "words": words}, ensure_ascii=False) + "\n")
            out.flush()

        def write(parts):
            for a, b, sound in parts:
                s = rec.create_stream()
                s.accept_waveform(RATE, sound)
                rec.decode_stream(s)
                words = spread(s.result.tokens, s.result.timestamps, a, b)
                if words:
                    note(b, words)
        while True:
            data = p.stdout.read(RATE * 2)                          # bir soniyalik ovoz
            pcm = array.array("h")
            pcm.frombytes(data[:len(data) // 2 * 2])
            got += len(pcm)
            write(ears.take(pcm))
            if ears.now() - told >= 2 or not data:
                told = ears.now()
                if told - kept >= 20:                               # gapirilmagan joy ham belgilanadi: davom etganda qayta tinglanmaydi
                    note(told)
                print(json.dumps({"at": round(told, 2)}), flush=True)
            if len(data) < RATE * 2:
                break
        write(ears.end())
    print(json.dumps({"at": round(task["at"] + got / RATE, 2), "end": p.wait() == 0}), flush=True)


# ---- xizmat -------------------------------------------------------------------------

def free_memory():
    """Bo'sh xotira, MB; bilib bo'lmasa, None."""
    try:
        with open("/proc/meminfo") as f:
            return next(int(x.split()[1]) for x in f if x.startswith("MemAvailable:")) // 1024
    except (OSError, StopIteration, ValueError):
        return None


def source(con, job, v):
    """(ovoz manzili, tasvirga nisbatan siljishi); hozir ololmasa, None. Panelda bo'laklar bo'lmasa, nusxasi bor node'dan olinadi."""
    name = lambda base, n: base + "/%s/index.m3u8" % n
    sound, top = "a%d" % job["audio"], "v%d" % json.loads(v["levels"])[0]["q"]
    base = os.path.join(c.HLS, v["id"])
    if not os.path.exists(name(base, sound)):
        nodes = [n for n in cluster.holders(con, v["id"], v["version"]) if cluster.online(n, time.time())]
        if not nodes:
            return None
        base = nodes[0]["url"] + c.hls_base(v["id"], v["version"], 12, "0", nodes[0]["link_secret"])
    a, b = starts(name(base, sound)), starts(name(base, top))
    return name(base, sound), (a - b if a is not None and b is not None and abs(a - b) < 30 else 0)


def starts(path):
    """Yo'lakning birinchi vaqti: player nolni tasvirning boshidan hisoblaydi, ovoz esa undan keyinroq boshlanishi mumkin."""
    try:
        p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=start_time", "-of", "csv=p=0", path], capture_output=True, text=True, timeout=60)
        return float(p.stdout.strip().split("\n")[0])
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def hindrance(con, box):
    """Ish hozir nega boshlanmasligi kerak (bo'lmasa, bo'sh matn). Video tayyorlash har doim oldinda."""
    if con.execute("SELECT 1 FROM videos WHERE status IN ('processing','queued') LIMIT 1").fetchone():
        return BUSY
    free = free_memory()
    if free is not None and free < box["ram"] + SPARE:
        return MEMORY
    return DISK if shutil.disk_usage(c.META).free < c.FREE_RESERVE else ""


def read_raw(job):
    """Shu paytgacha topilgan so'zlar va qayergacha yozilgani. Oxirgi qator yarim yozilgan bo'lsa (tok o'chgan), tashlanadi."""
    words, to, good = [], 0.0, 0
    try:
        with open(raw_path(job), "rb") as f:
            for line in f:
                d = json.loads(line)
                if not line.endswith(b"\n"):
                    break
                words += d["words"]
                to, good = d["to"], good + len(line)
    except FileNotFoundError:
        return [], 0.0
    except (ValueError, KeyError, TypeError):
        pass
    if os.path.getsize(raw_path(job)) != good:
        with open(raw_path(job), "r+b") as f:
            f.truncate(good)
    return words, to


class Halt(Exception):
    """Ish chetga surildi: to'xtatilgan, o'chirilgan yoki joy bo'shatish kerak."""


def update(con, job, **kw):
    """Ish hali shu xizmatniki bo'lsa, yozadi. To'xtatilgan yoki o'chirilgan bo'lsa, Halt."""
    if not con.execute("UPDATE ai SET %s WHERE id=? AND state='running'" % ", ".join(k + "=?" for k in kw), [*kw.values(), job["id"]]).rowcount:
        raise Halt()


def work(con, job, box, stop=lambda: False):
    """Bitta ishni oxirigacha yoki to'xtatilguncha bajaradi. Ovozi hozir olinmasa, False."""
    v = con.execute("SELECT * FROM videos WHERE id=?", (job["video_id"],)).fetchone()
    where = v and v["version"] and source(con, job, v)
    if not where:
        con.execute("UPDATE ai SET why=? WHERE id=? AND state='queued'", (AWAY, job["id"]))
        return False
    if not con.execute("UPDATE ai SET state='running', why='', error=NULL, tries=tries+1 WHERE id=? AND state='queued'", (job["id"],)).rowcount:
        return True
    ch = next((a.get("ch", 2) for a in json.loads(v["audio"]) if a["n"] == job["audio"]), 2)
    os.makedirs(c.meta_path(v["id"]), exist_ok=True)
    length, src, shift, child = v["duration"] or 0, where[0], where[1], None
    try:
        at, began = read_raw(job)[1], time.time()                    # bazadagi vaqt faqat panel uchun: fayl yo'qolgan bo'lsa (zaxiradan tiklangan), boshidan tinglanadi
        print("AI subtitles", job["id"], v["id"], "from %d s" % at, flush=True)
        done, moved, last = at, False, 0
        child = subprocess.Popen([sys.executable, os.path.abspath(__file__), "hear", json.dumps({"src": src, "at": at, "ch": ch, "out": raw_path(job)})],
                                 stdout=subprocess.PIPE, text=True)
        whole = None
        while True:
            if select.select([child.stdout], [], [], 2)[0]:
                line = child.stdout.readline()
                if not line:
                    break
                d = json.loads(line)
                done, whole = max(done, d["at"]), d.get("end", whole)
                if not moved and done > at + 30:                     # oldinga siljidi: uzilishlar sanog'i boshidan
                    moved = True
                    update(con, job, tries=1)
            if stop():
                raise Halt()
            if time.time() - last >= 2:
                last = time.time()
                update(con, job, at=done, spent=job["spent"] + last - began)
                why = hindrance(con, dict(box, ram=-SPARE // 2))       # o'z xotirasi band: faqat butunlay tugab qolmasin
                if why:
                    update(con, job, state="queued", why=why, tries=0)
                    print("Put aside:", why, flush=True)
                    raise Halt()
        code = child.wait()
        if whole is None or not whole and done < length - max(5, length * 0.01) or whole and not at and done < 1:
            tries = con.execute("SELECT tries FROM ai WHERE id=?", (job["id"],)).fetchone()
            bad = tries and tries[0] >= TRIES
            print("AI subtitles stopped at %d s, code %s" % (done, code), flush=True)
            update(con, job, state="error" if bad else "queued", at=done, error=(NO_SOUND if whole is not None else LOST % TRIES) if bad else None)
            return True
        cues = finish(read_raw(job)[0], shift, length)
        c.write_text(text_path(job), json.dumps(cues, ensure_ascii=False))
        label = next((a["lang"] for a in json.loads(v["audio"]) if a["n"] == job["audio"]), "")
        update(con, job, state="ready", at=length, lines=len(cues), lang=language(cues, label), rev=1, finished=time.time(), spent=job["spent"] + time.time() - began)
        os.path.exists(raw_path(job)) and os.remove(raw_path(job))
        print("AI subtitles ready", job["id"], len(cues), "lines in %d s" % (time.time() - began), flush=True)
    except Halt:
        pass
    finally:
        if child and child.poll() is None:
            child.terminate()
            try:
                child.wait(10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        if child:
            child.stdout.close()
        con.execute("UPDATE ai SET state='queued' WHERE id=? AND state='running'", (job["id"],))
    return True


def finish(words, shift, length):
    """Tayyor yozuvlar playerning vaqtida: ovoz tasvirdan keyin boshlangan bo'lsa, shuncha suriladi."""
    out = []
    for a, b, text in compose([tuple(w) for w in words]):
        a, b = max(0, a + shift), min(b + shift, length or 1e9)
        if b - a >= 0.1:
            out.append([round(a, 2), round(b, 2), text])
    return out


def tidy(con):
    """Yozuvi yo'q ishlarning fayllari va videosi o'chgan ishlar."""
    known = {r["id"] for r in con.execute("SELECT id FROM ai")}
    for vid in os.listdir(c.META):
        folder = c.meta_path(vid)
        for name in os.listdir(folder) if os.path.isdir(folder) else []:
            m = re.fullmatch(r"ai([a-z0-9]{10})\.jsonl?(?:\.\d+\.new)?", name)
            if m and m.group(1) not in known:
                os.remove(os.path.join(folder, name))


def main():
    halt, born = [], os.stat(__file__)
    signal.signal(signal.SIGTERM, lambda *_: halt.append(1))
    c.init()
    con = c.db()
    con.execute("UPDATE ai SET state='error', error=? WHERE state='running' AND tries>=?", (LOST % TRIES, TRIES))
    con.execute("UPDATE ai SET state='queued', why='' WHERE state='running'")
    tidy(con)
    while not halt:
        now = os.stat(__file__) if os.path.exists(__file__) else None
        if not now or (now.st_ino, now.st_mtime_ns) != (born.st_ino, born.st_mtime_ns):
            return print("Switching to the new version", flush=True)
        box = installed()
        for job in con.execute("SELECT * FROM ai WHERE state='queued' ORDER BY created").fetchall() if box else []:
            why = hindrance(con, box)
            if why:
                con.execute("UPDATE ai SET why=? WHERE id=? AND state='queued' AND why<>?", (why, job["id"], why))
            elif not halt and work(con, job, box, lambda: bool(halt)):
                break                                          # navbat boshidan ko'riladi. Ovozi hozir olinmaydigani keyingilarini to'sib qo'ymaydi
        for _ in range(4):
            if not halt:
                time.sleep(0.5)


def trial():
    """O'rnatilgandan keyingi sinov: dastur shu protsessorda ishlaydimi va model ochiladimi. {"ok", "ram"} chiqaradi."""
    import resource
    sherpa, rec = engine(json.loads(sys.argv[2]))
    s = rec.create_stream()
    s.accept_waveform(RATE, [((k * 7919) % 200 - 100) / 20000 for k in range(RATE * 2)])
    rec.decode_stream(s)
    print(json.dumps({"ok": True, "ram": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024}))


if __name__ == "__main__":
    {"hear": lambda: hear(json.loads(sys.argv[2])), "trial": trial}.get((sys.argv + [""])[1], main)()
