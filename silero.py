"""O'zbekcha ovoz namunasi (vaqtinchalik): Silero. Hamma namuna chiqmasa, xato bilan tugaydi."""
import os, re, subprocess, sys, time
import torch
torch.set_num_threads(2)
LINES = open("gaplar.txt", encoding="utf-8").read().strip().split("\n")
PAIRS = {"sh": "ш", "ch": "ч", "o'": "ў", "g'": "ғ", "yo": "ё", "yu": "ю", "ya": "я", "ts": "ц"}
ONE = dict(zip("abdefghijklmnopqrstuvxyz'", "абдефгҳижклмнопқрстувхйзъ"))


def cyr(s):
    s, out, i = re.sub("[‘’ʻʼ`´']", "'", s), "", 0
    while i < len(s):
        two = s[i:i + 2].lower()
        if two in PAIRS and not (two == "yo" and s[i + 2:i + 3] == "'"):
            out += PAIRS[two].upper() if s[i].isupper() else PAIRS[two]; i += 2; continue
        x = ONE.get(s[i].lower(), s[i])
        if s[i].lower() == "e" and (i == 0 or not s[i - 1].isalpha()):
            x = "э"
        out += x.upper() if s[i].isupper() else x; i += 1
    return out


made = 0
for name in ("v5_cis_base_nostress", "v5_cis_base"):
    for turn in range(4):
        try:
            model, _ = torch.hub.load("snakers4/silero-models", "silero_tts", language="ru", speaker=name, trust_repo=True)
            break
        except Exception as e:
            print(name, repr(e)[:200]); time.sleep(20)
    else:
        sys.exit("model ochilmadi: " + name)
    voices = [v for v in model.speakers if v.startswith("uz")]
    print(name, voices, flush=True)
    for v in voices:
        t, parts = time.time(), []
        for line in LINES:
            text = cyr(line)
            if name == "v5_cis_base":                            # urg'u odatda oxirgi bo'g'inda
                text = re.sub(r"(\w*)([оаиеуўэёюя])([^\Wоаиеуўэёюя]*)\b", r"\1+\2\3", text, flags=re.I)
            parts += [model.apply_tts(text=text, speaker=v, sample_rate=48000), torch.zeros(24000)]
        a = torch.cat(parts); took = time.time() - t
        out = "silero-%s-%s" % (name, v)
        open(out + ".raw", "wb").write((a * 32767).clamp(-32768, 32767).short().numpy().tobytes())
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", "48000", "-ac", "1", "-i", out + ".raw", "-b:a", "96k", out + ".mp3"], check=True)
        print("== %s: %.1f s ovoz, %.1f soniyada (2 yadro)" % (out, len(a) / 48000, took), flush=True); made += 1
if made < 2:
    sys.exit("namuna yetmaydi: %d" % made)
