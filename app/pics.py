"""Rasmli subtitrlar: Blu-ray (PGS) va DVD (VobSub). Matnga aylantirilmaydi, har bir yozuv kichkina PNG rasm bo'lib saqlanadi.

Bitta subtitr ikki fayl bo'ladi: ro'yxat (N.json: qachon, qayerda, faylning qaysi joyida) va hamma rasmlar ketma-ket (N.bin).
Player ro'yxatni oladi, rasmlarni esa bir necha daqiqalik bo'laklab so'raydi.
"""
import json
import re
import struct
import zlib

LONGEST = 12                                       # tugashi yozilmagan rasm shundan uzoq turmaydi, soniya


def png(w, h, dots, colors):
    """dots: har nuqtaga bitta bayt (rang raqami), colors: [(r, g, b, a), ...]"""
    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    n = max(dots) + 1 if dots else 1
    colors = (list(colors) + [(0, 0, 0, 0)] * n)[:n]
    rows = b"".join(b"\0" + dots[y * w:y * w + w] for y in range(h))
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 3, 0, 0, 0)) + part(b"PLTE", b"".join(bytes(x[:3]) for x in colors))
            + part(b"tRNS", bytes(x[3] for x in colors)) + part(b"IDAT", zlib.compress(rows, 9)) + part(b"IEND", b""))


def trim(w, h, dots, colors):
    """Shaffof chetlar kesiladi: (x, y, eni, bo'yi, nuqtalar). Butunlay shaffof bo'lsa None."""
    clear = bytes(i for i in range(256) if i >= len(colors) or not colors[i][3])
    rows = [y for y in range(h) if dots[y * w:y * w + w].strip(clear)]
    if not rows:
        return None
    top, low = rows[0], rows[-1] + 1
    left = min(w - len(dots[y * w:y * w + w].lstrip(clear)) for y in range(top, low) if dots[y * w:y * w + w].strip(clear))
    right = max(len(dots[y * w:y * w + w].rstrip(clear)) for y in range(top, low))
    return left, top, right - left, low - top, b"".join(dots[y * w + left:y * w + right] for y in range(top, low))


def write(items, size, path):
    """items: (boshi, oxiri, x, y, eni, bo'yi, nuqtalar, ranglar). Nechta rasm yozilganini qaytaradi."""
    out, at = [], 0
    with open(path + ".bin", "wb") as f:
        for a, b, x, y, w, h, dots, colors in items:
            cut = trim(w, h, dots, colors)
            if not cut or b <= a:
                continue
            data = png(cut[2], cut[3], cut[4], colors)
            f.write(data)
            out.append([round(a, 3), round(b, 3), x + cut[0], y + cut[1], cut[2], cut[3], at, len(data)])
            at += len(data)
    with open(path + ".json", "w", encoding="utf-8") as f:
        json.dump({"size": size, "list": out}, f, separators=(",", ":"))
    return len(out)


# ---- PGS -----------------------------------------------------------------------

def pgs_color(y, cr, cb, a, hd):
    y, cr, cb = 1.164 * (y - 16), cr - 128, cb - 128
    r, g, b = (y + 1.793 * cr, y - 0.213 * cb - 0.533 * cr, y + 2.112 * cb) if hd else (y + 1.596 * cr, y - 0.392 * cb - 0.813 * cr, y + 2.017 * cb)
    return tuple(max(0, min(255, int(round(v)))) for v in (r, g, b)) + (a,)


def pgs_dots(data, w, h):
    out, i, n, row = [], 0, len(data), []
    have = 0
    while i < n and len(out) < h:
        c = data[i]
        i += 1
        if c:
            row.append(bytes((c,)))
            have += 1
            continue
        if i >= n:
            break
        c = data[i]
        i += 1
        if not c:                                  # qator tugadi
            out.append((b"".join(row) + b"\0" * w)[:w])
            row, have = [], 0
            continue
        count = c & 63
        if c & 64:
            count = count << 8 | data[i]
            i += 1
        color = 0
        if c & 128:
            color = data[i]
            i += 1
        row.append(bytes((color,)) * count)
        have += count
    if row and len(out) < h:
        out.append((b"".join(row) + b"\0" * w)[:w])
    return b"".join(out + [b"\0" * w] * (h - len(out)))


def pgs(path):
    """.sup fayl: ((eni, bo'yi), rasmlar oqimi). Rasm keyingi holat kelguncha turadi."""
    size = [1920, 1080]

    def run():
        with open(path, "rb") as f:
            data = f.read()
        i, n, palettes, objects, now, state, open_ = 0, len(data), {}, {}, None, None, []
        while i + 13 <= n and data[i:i + 2] == b"PG":
            pts, _, kind, long = struct.unpack(">IIBH", data[i + 2:i + 13])
            body = data[i + 13:i + 13 + long]
            i += 13 + long
            if kind == 0x16 and len(body) >= 11:
                size[0], size[1] = struct.unpack(">HH", body[:4])
                state = {"at": pts / 90000.0, "epoch": body[7], "fade": body[8] & 128, "pal": body[9], "put": []}
                if body[7]:
                    palettes, objects = ({}, {}) if body[7] & 128 else (palettes, objects)
                k = 11
                for _ in range(body[10]):
                    if k + 8 > len(body):
                        break
                    oid, _, crop, x, y = struct.unpack(">HBBHH", body[k:k + 8])
                    k += 8 + (8 if crop & 128 else 0)
                    state["put"].append((oid, x, y))
            elif kind == 0x14 and body:
                pal = palettes.setdefault(body[0], {})
                for k in range(2, len(body) - 4, 5):
                    pal[body[k]] = pgs_color(body[k + 1], body[k + 2], body[k + 3], body[k + 4], size[1] >= 600)
            elif kind == 0x15 and len(body) >= 4:
                oid, flags = struct.unpack(">H", body[:2])[0], body[3]
                if flags & 128 and len(body) >= 11:
                    objects[oid] = [struct.unpack(">HH", body[7:11]), [body[11:]]]
                elif oid in objects:
                    objects[oid][1].append(body[4:])
            elif kind == 0x80 and state:
                pal = palettes.get(state["pal"], {})
                colors = [pal.get(c, (0, 0, 0, 0)) for c in range(256)]
                if state["fade"] and open_ and [x[0] for x in open_] == state["put"]:
                    # Asta yo'qolish: har bir bosqich alohida rasm qilinmaydi, eng yorqin holati turadi
                    if sum(c[3] for c in colors) > sum(c[3] for c in open_[0][2]):
                        open_ = [(p, a, colors, o) for p, a, _, o in open_]
                    state = None
                    continue
                for put, a, was, o in open_:
                    yield (a, min(state["at"], a + 60), put[1], put[2], *o[0], pgs_dots(b"".join(o[1]), *o[0]), was)
                open_ = [(p, state["at"], colors, [objects[p[0]][0], list(objects[p[0]][1])]) for p in state["put"] if p[0] in objects]
                state = None
        for put, a, was, o in open_:
            yield (a, a + LONGEST, put[1], put[2], *o[0], pgs_dots(b"".join(o[1]), *o[0]), was)
    return size, run()


# ---- VobSub ----------------------------------------------------------------------

def vob_setup(text):
    """.idx sarlavhasidan kadr o'lchami va 16 rang."""
    m = re.search(r"size:\s*(\d+)\s*x\s*(\d+)", text)
    size = [int(m.group(1)), int(m.group(2))] if m else [720, 576]
    m = re.search(r"palette:\s*([0-9a-fA-F, ]+)", text)
    colors = [int(x, 16) for x in m.group(1).replace(" ", "").split(",") if x][:16] if m else []
    colors += [0x101010 * i for i in range(len(colors), 16)]
    return size, [(x >> 16 & 255, x >> 8 & 255, x & 255) for x in colors]


def vob_field(data, at, w, rows):
    """Bitta maydon (juft yoki toq qatorlar): 2 bitli ranglar, 4 bitlik bo'laklab siqilgan."""
    out, pos, end = [], at * 2, len(data) * 2

    def nib():
        nonlocal pos
        v = (data[pos >> 1] >> (0 if pos & 1 else 4)) & 15 if pos < end else 0
        pos += 1
        return v
    for _ in range(rows):
        row, have = [], 0
        while have < w and pos < end:
            v = nib()
            if v < 4:
                v = v << 4 | nib()
                if v < 16:
                    v = v << 4 | nib()
                    if v < 64:
                        v = v << 4 | nib()
            count = v >> 2
            if not count or count > w - have:
                count = w - have
            row.append(bytes((v & 3,)) * count)
            have += count
        pos += pos & 1
        out.append((b"".join(row) + b"\0" * w)[:w])
    return out


def vob(packets, setup):
    """packets: [(vaqti, davomi yoki 0, baytlar)]"""
    size, base = vob_setup(setup)

    def run():
        ready = []
        for at, long, data in packets:
            if len(data) < 8:
                continue
            i, start, stop, pick, clear, box, rows = struct.unpack(">H", data[2:4])[0], 0, None, (3, 2, 1, 0), (15, 15, 15, 0), None, None
            seen = set()
            while i + 4 <= len(data) and i not in seen:
                seen.add(i)
                wait, after = struct.unpack(">HH", data[i:i + 4])
                k = i + 4
                while k < len(data) and data[k] != 255:
                    c, k = data[k], k + 1
                    if c in (0, 1):
                        start = wait * 1024 / 90000.0
                    elif c == 2:
                        stop = wait * 1024 / 90000.0
                    elif c == 3:
                        pick, k = (data[k] >> 4, data[k] & 15, data[k + 1] >> 4, data[k + 1] & 15), k + 2
                    elif c == 4:
                        clear, k = (data[k] >> 4, data[k] & 15, data[k + 1] >> 4, data[k + 1] & 15), k + 2
                    elif c == 5:
                        b = data[k:k + 6]
                        box, k = (b[0] << 4 | b[1] >> 4, (b[1] & 15) << 8 | b[2], b[3] << 4 | b[4] >> 4, (b[4] & 15) << 8 | b[5]), k + 6
                    elif c == 6:
                        rows, k = struct.unpack(">HH", data[k:k + 4]), k + 4
                    else:
                        break
                if after == i:
                    break
                i = after
            if not box or not rows or box[1] < box[0] or box[3] < box[2]:
                continue
            w, h = box[1] - box[0] + 1, box[3] - box[2] + 1
            even, odd = vob_field(data, rows[0], w, (h + 1) // 2), vob_field(data, rows[1], w, h // 2)
            dots = b"".join(even[y // 2] if y % 2 == 0 else odd[y // 2] for y in range(h))
            colors = [base[pick[3 - n]] + (clear[3 - n] * 17,) for n in range(4)]
            ready.append([at + start, at + stop if stop else at + long if long else 0, box[0], box[2], w, h, dots, colors])
        for k, x in enumerate(ready):              # tugashi yo'q bo'lsa, keyingisigacha
            following = ready[k + 1][0] if k + 1 < len(ready) else x[0] + LONGEST
            x[1] = min(x[1], following) if x[1] > x[0] else min(x[0] + LONGEST, following)
            yield tuple(x)
    return size, run()


def dump(text):
    """ffprobe -show_data chiqargan o'n oltilik ko'rinishdan baytlar."""
    return bytes.fromhex("".join(line.split(": ", 1)[1].split("  ")[0].replace(" ", "") for line in text.split("\n") if ": " in line))
