"""Serial introsini va oxiridagi titrlarni topish: bir fasl qismlarining ovozi solishtiriladi, takrorlangan joy intro bo'ladi.

Ovozdan "iz" (chromaprint) olinadi: har 0,12 soniyaga bitta 32 bitli son. Ovoz balandligi yoki siqilishi boshqacha
bo'lsa ham, bir xil musiqaning izi deyarli bir xil chiqadi. Tasvirga va asl faylga ehtiyoj yo'q.
"""
import array
import re
import subprocess

STEP = 4096 / 3 / 11025                            # bitta son necha soniyaga to'g'ri keladi
WINDOW = 2.4                                       # bitta son qancha ovozni qamrab oladi
TAIL = 1.2                                         # shuning uchun oxiri oxirgi mos sondan biroz keyin; sinovda aniqlangan
WHERE = {"intro": 900, "outro": 480}               # qismning boshidan va oxiridan shuncha soniya tekshiriladi
SHORT, LONG = 14, 200                              # intro shu oraliqda bo'ladi, soniya
NEAR = 4                                           # har bir qism yonidagi shuncha qism bilan solishtiriladi

OPEN = re.compile(r"(?i)^\W*(?:op|opening|intro|intro start|opening credits|title sequence|main titles?|заставка|опенинг|вступление|kirish|intro\s*\d*)\W*$")
CLOSE = re.compile(r"(?i)^\W*(?:ed|ending|outro|credits|end credits|closing credits|credits start|титры|эндинг|финальные титры|titrlar)\W*$")


def reach(kind, duration):
    """Qismning qaysi bo'lagi tekshiriladi: (boshi, uzunligi)."""
    long = min(WHERE[kind], duration * (0.4 if kind == "intro" else 0.3))
    return (0, long) if kind == "intro" else (max(0, duration - long), long)


def listen(src, start, long):
    """Ovoz izi, array('I')."""
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", *(["-ss", "%.2f" % start] if start else []), "-t", "%.2f" % long, "-i", src,
                        "-map", "0:a:0", "-ac", "1", "-ar", "11025", "-f", "chromaprint", "-fp_format", "raw", "pipe:1"], capture_output=True, timeout=600)
    out = array.array("I")
    out.frombytes(p.stdout[:len(p.stdout) // 4 * 4])
    return out


def match(a, b):
    """Ikki qismda bir xil eshitiladigan eng uzun joy: ((boshi, oxiri), (boshi, oxiri)) soniyada, topilmasa None."""
    places, votes = {}, {}
    for i, x in enumerate(a):
        places.setdefault(x, []).append(i)
    for j, x in enumerate(b):
        spots = places.get(x, ())
        if len(spots) < 12:                        # jimlik va bir tekis shovqin hamma joyda bir xil son beradi
            for i in spots:
                votes[j - i] = votes.get(j - i, 0) + 1
    best = None
    for shift in sorted(votes, key=votes.get, reverse=True)[:12]:
        run = stretch(a, b, shift)
        if run and (not best or run[1] - run[0] > best[1] - best[0]):
            best = run + (shift,)
    if not best:
        return None
    i, k, shift = best
    return (i * STEP, k * STEP + TAIL), ((i + shift) * STEP, (k + shift) * STEP + TAIL)


def stretch(a, b, shift):
    """Shu siljishda eng uzun bir xil joy (a bo'yicha indekslar). Qisqa farqlar (gap, shovqin) uzib qo'ymaydi."""
    first, last, best, hits, gap = None, None, None, 0, int(2.5 / STEP)

    def close():
        nonlocal best
        if first is None:
            return
        n = last - first + 1
        if n * STEP < SHORT - WINDOW or hits < n * 0.6 or len(set(a[first:last + 1])) < n * 0.25:
            return                                 # kalta, siyrak yoki bir xil tovush (jimlik)
        if not best or n > best[1] - best[0] + 1:
            best = (first, last)
    for i in range(max(0, -shift), min(len(a), len(b) - shift)):
        if bin(a[i] ^ b[i + shift]).count("1") <= 7:
            if first is not None and i - last > gap:
                close()
                first = None
            if first is None:
                first, hits = i, 0
            last, hits = i, hits + 1
    close()
    return best


def agree(found):
    """Bir necha qo'shni bilan topilgan joylardan eng ko'pi tasdiqlagani."""
    found = [x for x in found if SHORT <= x[1] - x[0] <= LONG]
    if not found:
        return None

    def same(x, y):
        both = min(x[1], y[1]) - max(x[0], y[0])
        return both > 0.6 * max(x[1] - x[0], y[1] - y[0])
    groups = [[y for y in found if same(x, y)] for x in found]
    group = max(groups, key=lambda g: (len(g), g[0][1] - g[0][0]))
    mid = len(group) // 2
    return sorted(x[0] for x in group)[mid], sorted(x[1] for x in group)[mid]


def season(prints):
    """prints: qismlar izi tartib bilan (None – ovozi yo'q). Har bir qism uchun (boshi, oxiri) yoki None."""
    found = [[] for _ in prints]
    for i, a in enumerate(prints):
        for j in range(i + 1, min(len(prints), i + 1 + NEAR)):
            if a and prints[j]:
                hit = match(a, prints[j])
                if hit:
                    found[i].append(hit[0])
                    found[j].append(hit[1])
    return [agree(x) for x in found]


def from_chapters(chapters, duration):
    """Fayldagi bo'lim nomlaridan: {"intro": (a, b), "outro": (a, b)}."""
    out = {}
    for a, b, title in chapters:
        if OPEN.match(title) and 5 <= b - a <= LONG and a < duration / 2:
            out.setdefault("intro", (a, b))
        elif CLOSE.match(title) and a > duration / 2 and b - a >= 5:
            out.setdefault("outro", (a, b))
    return out
