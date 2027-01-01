"""Dublyaj uchun o'lchov (vaqtinchalik): tarjima (MADLAD-400 3B) va o'zbekcha ovoz (Silero v5). dub.py tr|tts OQIM PAPKA"""
import os, re, sys, time, unicodedata, urllib.request, wave, array, glob
kind, threads, box = sys.argv[1], int(sys.argv[2]), sys.argv[3]
HF = "https://huggingface.co/datasets/google/fleurs/resolve/main/data/%s/test.tsv"


def peak():
    return int(re.search(r"VmHWM:\s+(\d+)", open("/proc/self/status").read())[1]) // 1024


def rows(code):
    out = {}
    for r in urllib.request.urlopen(HF % code).read().decode().split("\n"):
        x = r.split("\t")
        if len(x) > 4:
            out[int(x[0])] = x[2]
    return out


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


PAIRS = [("sh", "ш"), ("ch", "ч"), ("o'", "ў"), ("g'", "ғ"), ("yo", "ё"), ("yu", "ю"), ("ya", "я"), ("ts", "ц")]
ONE = dict(zip("abdefghijklmnopqrstuvxyz'", "абдефгҳижклмнопқрстувхйзъ"))


def cyr(s):
    s = re.sub("[‘’ʻʼ`´']", "'", s)
    out = ""
    i = 0
    while i < len(s):
        two = s[i:i + 2].lower()
        hit = dict(PAIRS).get(two)
        if hit:
            out += hit.upper() if s[i].isupper() else hit; i += 2; continue
        x = ONE.get(s[i].lower(), s[i])
        if s[i].lower() == "e" and (i == 0 or not s[i - 1].isalpha()):
            x = "э"
        out += x.upper() if s[i].isupper() else x; i += 1
    return out


BACK = dict([(b, a) for a, b in PAIRS] + [(b, a) for a, b in ONE.items()] + [("э", "e"), ("ы", "i"), ("ъ", "'"), ("щ", "sh")])


def lat(s):
    return "".join(BACK.get(c, c) for c in s.lower())


uz, ru, en = rows("uz_uz"), rows("ru_ru"), rows("en_us")
ids = sorted(set(uz) & set(ru) & set(en))[:40]
if kind == "tr":
    import ctranslate2, sacrebleu, sentencepiece
    sp = sentencepiece.SentencePieceProcessor(); sp.load(sorted(glob.glob(box + "/*.model"))[0])
    t = time.time(); tr = ctranslate2.Translator(box, device="cpu", compute_type="int8", inter_threads=1, intra_threads=threads); print("load %.1f s, %d MB" % (time.time() - t, peak()), flush=True)
    for name, src, to, ref in (("en-uz", en, "uz", uz), ("ru-uz", ru, "uz", uz), ("en-ru", en, "ru", ru), ("uz-ru", uz, "ru", ru)):
        t = time.time(); got = []; words = 0
        for i in ids:
            r = tr.translate_batch([sp.encode("<2%s> " % to + src[i], out_type=str) + ["</s>"]], beam_size=2, max_decoding_length=256, no_repeat_ngram_size=4)
            got.append(sp.decode(r[0].hypotheses[0])); words += len(src[i].split())
        took = time.time() - t
        fix = lambda s: re.sub("[‘’ʻʼ`´']", "'", s)
        h, f = [fix(x) for x in got], [[fix(ref[i]) for i in ids]]
        print("== %s: %d sentences, %d words, %.1f s = %.1f words/s; BLEU %.1f, chrF++ %.1f, peak %d MB" % (
            name, len(ids), words, took, words / took, sacrebleu.corpus_bleu(h, f).score, sacrebleu.corpus_chrf(h, f, word_order=2).score, peak()), flush=True)
        for k in range(0, 24, 3):
            print("  SRC", src[ids[k]]); print("  OUT", got[k]); print("  REF", ref[ids[k]])
    for line in ("Where have you been? I was worried sick!", "Put the gun down. Nobody has to get hurt.", "You're kidding me, right?", "Я же тебе говорил, не лезь не в своё дело.", "Ладно, поехали домой, мама ждёт.", "Ну ты даёшь! Сколько лет, сколько зим!"):
        r = tr.translate_batch([sp.encode("<2uz> " + line, out_type=str) + ["</s>"]], beam_size=2, max_decoding_length=100)
        print("  LINE", line, "=>", sp.decode(r[0].hypotheses[0]))
else:
    import torch
    import sherpa_onnx as so
    torch.set_num_threads(threads)
    f = lambda p: sorted(glob.glob(os.path.join(box, "**", p), recursive=True))[0]
    for speaker, script in (("v5_cis_base_nostress", "cyr"), ("v5_cis_base", "cyr"), ("v5_cis_base_nostress", "lat")):
        t = time.time()
        try:
            model, _ = torch.hub.load("snakers4/silero-models", "silero_tts", language="ru", speaker=speaker, trust_repo=True)
        except Exception as e:
            print(speaker, repr(e)[:300]); continue
        voices = [v for v in model.speakers if v.startswith("uz")]
        print("load %s %.1f s, %d MB, uzbek voices %s of %d" % (speaker, time.time() - t, peak(), voices, len(model.speakers)), flush=True)
        for v in voices[:3]:
            t = time.time(); made = []; fell = 0
            for i in ids:
                text = re.sub(r"\d+", "", uz[i])
                if speaker == "v5_cis_base":                            # urg'u odatda oxirgi bo'g'inda
                    text = re.sub(r"([^\W\d_'‘’ʻʼ]*)([aeiouоаиеу])([^\Waeiou\d_]*)\b", r"\1+\2\3", text)
                if script == "cyr":
                    text = cyr(text)
                try:
                    a = model.apply_tts(text=text[:900], speaker=v, sample_rate=48000)
                    made.append((i, a))
                except Exception as e:
                    fell += 1
                    if fell < 3:
                        print("  fell", repr(e)[:200], text[:80])
            took = time.time() - t; sec = sum(len(a) for _, a in made) / 48000
            print("== " + script + " %s %s: %d ok, %d fell, %.0f s of speech in %.1f s = %.1fx, peak %d MB" % (speaker, v, len(made), fell, sec, took, sec / max(took, .01), peak()), flush=True)
            rec = so.OfflineRecognizer.from_transducer(encoder=f("encoder*.onnx"), decoder=f("decoder*.onnx"), joiner=f("joiner*.onnx"), tokens=f("tokens.txt"), num_threads=threads, model_type="nemo_transducer", feature_dim=64)
            bad = words = 0
            for k, (i, a) in enumerate(made):
                s = rec.create_stream(); s.accept_waveform(48000, a.numpy()); rec.decode_stream(s)
                r, y = norm(lat(re.sub("[‘’ʻʼ`´']", "'", re.sub(r"\d+", "", uz[i])))), norm(lat(s.result.text)); bad += dist(r, y); words += len(r)
                if k < 4:
                    print("  REF", uz[i]); print("  HEARD", s.result.text)
                    w = wave.open("out-%s-%s-%d.wav" % (speaker, v, k), "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
                    w.writeframes((a * 32767).clamp(-32768, 32767).short().numpy().tobytes()); w.close()
            print("== the same recogniser hears %.1f%% of the words wrong (people reading: 6.9%%)" % (100 * bad / max(words, 1)), flush=True)
            del rec
