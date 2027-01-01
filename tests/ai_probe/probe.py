"""Model o'lchovi (vaqtinchalik): FLEURS bo'yicha so'z xatosi, tezlik va xotira. python3 probe.py giga|ctc|whisper PAPKA SONI TILLAR..."""
import csv, glob, io, os, re, resource, subprocess, sys, tarfile, time, unicodedata, urllib.request, wave, array
import sherpa_onnx as so
kind, box, count, langs = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4:]
CODES = {"uz": "uz_uz", "ru": "ru_ru", "en": "en_us", "kk": "kk_kz", "uk": "uk_ua", "tr": "tr_tr", "ko": "ko_kr", "be": "be_by", "tg": "tg_tj", "ky": "ky_kg", "hi": "hi_in"}
HF = "https://huggingface.co/datasets/google/fleurs/resolve/main/data/%s/"


def make(threads, lang=""):
    f = lambda p: sorted(glob.glob(os.path.join(box, "**", p), recursive=True))[0]
    if kind == "giga":
        return so.OfflineRecognizer.from_transducer(encoder=f("encoder*.onnx"), decoder=f("decoder*.onnx"), joiner=f("joiner*.onnx"), tokens=f("tokens.txt"), num_threads=threads, model_type="nemo_transducer", feature_dim=64)
    if kind == "ctc":
        return so.OfflineRecognizer.from_nemo_ctc(model=f("model*.onnx"), tokens=f("*tokens.txt"), num_threads=threads, feature_dim=64)
    return so.OfflineRecognizer.from_whisper(encoder=f("*encoder.int8.onnx"), decoder=f("*decoder.int8.onnx"), tokens=f("*tokens.txt"), language=lang, task="transcribe", num_threads=threads)


def norm(s):
    s = unicodedata.normalize("NFC", s).lower().replace("ё", "е")
    s = re.sub("[‘’ʻʼ`´']", "'", s)
    return re.sub(r"[^\w' ]", " ", s).split()


def dist(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def clips(lang):
    base = HF % CODES[lang]
    rows = {}
    for r in urllib.request.urlopen(base + "test.tsv").read().decode().split("\n"):
        x = r.split("\t")
        if len(x) > 4:
            rows[x[1]] = x[2]
    out = []
    with tarfile.open(fileobj=urllib.request.urlopen(base + "audio/test.tar.gz"), mode="r|gz") as t:
        for m in t:
            n = os.path.basename(m.name)
            if m.isfile() and n in rows:
                pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-ac", "1", "-ar", "16000", "-f", "f32le", "pipe:1"], input=t.extractfile(m).read(), capture_output=True).stdout
                a = array.array("f"); a.frombytes(pcm)
                out.append((rows[n], a))
                if len(out) >= count:
                    break
    return out


rss = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
for lang in langs:
    data = clips(lang)
    total = sum(len(a) for _, a in data) / 16000
    r0 = rss(); t = time.time(); rec = make(1, lang); load = time.time() - t
    bad = words = 0; t = time.time()
    for k, (ref, a) in enumerate(data):
        s = rec.create_stream(); s.accept_waveform(16000, a); rec.decode_stream(s)
        h = s.result.text; r, y = norm(ref), norm(h)
        bad += dist(r, y); words += len(r)
        if k < 3:
            print("  REF", ref); print("  HYP", h)
        if k == 0:
            print("  TOK", list(zip(s.result.tokens, [round(x, 2) for x in s.result.timestamps]))[:24])
    took = time.time() - t
    print("== %s %s %s: WER %.1f%% (%d words), audio %.0f s, 1 thread %.1f s = %.2fx, load %.1f s, peak %d MB (before %d)" % (kind, box, lang, 100 * bad / words, words, total, took, total / took, load, rss(), r0), flush=True)
    if lang == langs[0]:
        rec = None; rec = make(2, lang); t = time.time(); part = data[:15]
        for _, a in part:
            s = rec.create_stream(); s.accept_waveform(16000, a); rec.decode_stream(s)
        took = time.time() - t
        print("== 2 threads %.2fx" % (sum(len(a) for _, a in part) / 16000 / took), flush=True)
        for sec in (10, 20, 28):
            a = array.array("f"); 
            for _, x in data: a += x
            a = a[:sec * 16000]; t = time.time(); s = rec.create_stream(); s.accept_waveform(16000, a); rec.decode_stream(s)
            print("== %d s piece: %.1f s, peak %d MB" % (sec, time.time() - t, rss()), flush=True)
