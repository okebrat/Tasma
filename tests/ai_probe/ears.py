"""Vaqtinchalik: nutqni sezish sozlamalarini solishtirish. ears.py TIL"""
import sys, os, json, array, random, time, wave, subprocess
sys.path[:0] = ["app", "tests"]
lang = sys.argv[1]; sys.argv = ["x", "http://x", "x"]
import ai, aipanel as t
random.seed(1)
code = {"uz": "uz_uz", "ru": "ru_ru"}[lang]
parts = t.clips(code, 24)
def level(p, want):
    a = array.array("h"); a.frombytes(p); rms = (sum(x * x for x in a) / len(a)) ** .5 / 32768
    k = want / rms if want else 1
    return array.array("h", [max(-32767, min(32767, int(x * k))) for x in a]).tobytes(), rms
print("clip loudness:", sorted(round(level(p, 0)[1], 3) for _, p in parts))
want = t.words(" ".join(x for x, _ in parts))
NOISE = "anoisesrc=c=pink:a=%s:r=48000"
MUSIC = "aevalsrc='%s*(sin(2*PI*220*t)+sin(2*PI*277*t)+sin(2*PI*330*t)*(0.5+0.5*sin(2*PI*2*t)))':s=48000"
for name, rms, noise, music in (("as is, clean", 0, 0, 0), ("as is, first test", 0, .02, .012), ("even 0.08, clean", .08, 0, 0), ("even 0.08, quiet music", .08, .02, .012), ("quiet speech 0.01, clean", .01, 0, 0), ("even 0.08, loud music", .08, .05, .04)):
    wavs = [(x, level(p, rms)[0]) for x, p in parts]
    path, at, secs = t.track("a.wav", wavs); src = path
    if noise:
        src = path + ".m.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-f", "lavfi", "-i", NOISE % noise, "-f", "lavfi", "-i", MUSIC % music, "-filter_complex", "[0][1][2]amix=3:normalize=0:duration=first", "-ar", "48000", src], check=True)
    for ear, lev in ((.4, ""), (.25, ""), (.4, "dynaudnorm=f=300:g=15:p=0.7:m=15"), (.25, "dynaudnorm=f=300:g=15:p=0.7:m=15")):
        ai.EAR, ai.LEVEL = ear, lev
        out = "/tmp/o.jsonl"; os.path.exists(out) and os.remove(out); b = time.time()
        keep = sys.stdout; sys.stdout = open(os.devnull, "w")
        try: ai.hear({"src": src, "at": 0, "ch": 2, "out": out})
        finally: sys.stdout = keep
        rows = [json.loads(x) for x in open(out)]
        got = [w for x in rows for w in x["words"]]
        lost = [k for k, a in enumerate(at) if sum(1 for w in got if a - .5 <= w[0] < a + len(wavs[k][1]) / 32000 + .5) < .5 * len(t.words(wavs[k][0]))]
        first = [min((w[0] - a for w in got if w[0] > a - .6), default=99) for a in at]
        print("%s | %-26s | ear %.2f %-5s | mistakes %5.1f%% | words %d of %d | clips lost %s | start %.2f..%.2f | %.0fx, %d pieces" % (lang, name, ear, "level" if lev else "", t.mistakes(want, t.words(" ".join(w[2] for w in got))), len(got), len(want), lost, min(first), sorted(first)[-3], secs / (time.time() - b), len(rows)), flush=True)
