"""Faylning o'ziga yozib yuborilgan qora hoshiyalar (tepa-past yoki yonlar) qayerda tugashini aniqlaydi.

Filmning yigirma to'rt joyidan bittadan kadr olinadi. Hoshiya deb faqat hamma kadrda qora bo'lgan chetgina olinadi:
bitta kadrda ham u yerda tasvir, yozuv yoki logotip bo'lsa, o'sha joy kesilmaydi.
"""
import subprocess

W, H = 640, 360
DARK, LIT = 34, 70                                 # shundan qorasi hoshiya bo'lishi mumkin; kadrda shundan yorug'i bo'lmasa, u hisobga olinmaydi


def sides(pic):
    """Bitta kulrang kadrda qora chetlar: (tepa, past, chap, o'ng), 0..1. Qop-qora kadr uchun None."""
    if len(pic) != W * H or max(pic) < LIT:
        return None
    rows, cols = [max(pic[y * W:y * W + W]) > DARK for y in range(H)], [max(pic[x::W]) > DARK for x in range(W)]
    return rows.index(True) / H, rows[::-1].index(True) / H, cols.index(True) / W, cols[::-1].index(True) / W


def settle(found):
    """Kadrlardan umumiy xulosa: [x, y, eni, bo'yi] ulushlarda yoki None."""
    found = [f for f in found if f]
    if len(found) < 6:
        return None
    t, b, l, r = (min(f[k] for f in found) for k in range(4))
    y, x = min(t, b), min(l, r)                    # hoshiya ikki tomonda teng bo'ladi; bir tomonlama qoralik tasvirning o'zi
    y, x = (y if y >= 0.02 else 0), (x if x >= 0.02 else 0)
    if not x and not y or x > 0.3 or y > 0.3:
        return None
    # Chegaradagi yarim qorong'i qator ham ko'rinmasin
    x, y = x + (1 / W if x else 0), y + (1 / H if y else 0)
    return [round(x, 4), round(y, 4), round(1 - 2 * x, 4), round(1 - 2 * y, 4)]


def find(pieces):
    """pieces: video bo'laklari (fayl yoki manzil), har biri kalit kadrdan boshlanadi."""
    pieces = pieces[len(pieces) // 20:] if len(pieces) > 30 else pieces
    step, found = max(1, len(pieces) / 24), []
    for k in range(min(24, len(pieces))):
        p = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", pieces[int(k * step)], "-frames:v", "1", "-vf", "scale=%d:%d:flags=area,format=gray" % (W, H),
                            "-f", "rawvideo", "pipe:1"], capture_output=True, timeout=120)
        found.append(sides(p.stdout))
        if len([f for f in found if f]) >= 6 and not settle(found):
            return None                            # hoshiya yo'qligi aniq, qolganiga vaqt ketmaydi
    return settle(found)
