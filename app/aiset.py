"""AI subtitr dasturini o'rnatadi va olib tashlaydi. Root ishga tushiradi ("tasma ai on"), faqat egasi panelda rozi bo'lgandan keyin.

Hamma narsa /opt/tasma-ai ichida: engine-... (dastur) va model-... (nutqni taniydigan model). ready.json oxirida yoziladi: u bor bo'lsa,
o'rnatilgani to'liq va sinab ko'rilgan. Har bir fayl aniq versiyada, hajmi va SHA-256 yig'indisi bilan olinadi: boshqasi kelsa, qo'yilmaydi.
Ishlash paytida hech narsa yuklab olinmaydi va hech qayerga yuborilmaydi.

    aiset.py on     o'rnatish yoki yangilash (uzilgan yuklab olish qolgan joyidan davom etadi)
    aiset.py off    dastur va modelni o'chirish; yaratilgan subtitrlar qoladi
"""
import hashlib
import http.client
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile

BOX = os.environ.get("TASMA_AI", "/opt/tasma-ai")
READY = os.path.join(BOX, "ready.json")
RESERVE = 1 << 30                                                  # o'rnatilgandan keyin ham diskda 1 GB bo'sh qoladi
PYPI = "https://files.pythonhosted.org/packages/"
TAG, ARCH = "cp%d%d" % sys.version_info[:2], {"amd64": "x86_64", "arm64": "aarch64"}.get(platform.machine().lower(), platform.machine().lower())

# sherpa-onnx (Apache 2.0, ichida ONNX Runtime, MIT): (havola, hajmi, sha256). Python versiyasiga bog'liq qismi alohida
ENGINE = "2.0.4"
CORE = {
    "x86_64": ("eb/49/72fc824414b42d3f0729f9b6ed7f43c1c506b085b0f927f6217ebcbe6c02/sherpa_onnx_core-2.0.4-py3-none-manylinux2014_x86_64.whl",
               11797675, "085a997fd0d12f1b0dcc98c72dfeed8127be31d88399fb28122c524cb4585698"),
    "aarch64": ("5a/70/2f2e7e829a55e445dd63ab1833e4fdb7853f22eb35d165dff7175356ffec/sherpa_onnx_core-2.0.4-py3-none-manylinux2014_aarch64.whl",
                14456127, "a3660eb06de68740740877fc9362ef871f2ea37f9bc4b9daf1b6309f5ede54a0"),
}
WHEELS = {
    ("cp310", "x86_64"): ("5a/8a/8fc9903935f7f81c0a70e5b44a360337089e52dc29d056f4f7875584aa91/sherpa_onnx-2.0.4-cp310-cp310-manylinux2014_x86_64.manylinux_2_17_x86_64.whl",
                          5154475, "d0616a24687c14d0e0edeb8345f16744065b6f5aa5cd5ddbb6c09ccf19e51177"),
    ("cp310", "aarch64"): ("f4/c6/318f433462ab3a8a52e8ce057dfb253c1b96cf98a338fae39b9095f7e719/sherpa_onnx-2.0.4-cp310-cp310-manylinux2014_aarch64.manylinux_2_17_aarch64.whl",
                           4904123, "632fd9867cc35c6fe2541574659b0377313769f0db1804286491b4501c55a36e"),
    ("cp312", "x86_64"): ("43/73/eb35466015d61ef29a1e6f5c10fdc7ebf151108101e58e9082a5243d8f2c/sherpa_onnx-2.0.4-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl",
                          5154874, "7b36dccf08068325026bd5424213c531620a2439b0e3486d8846e21a024d7210"),
    ("cp312", "aarch64"): ("82/a6/d17b2b4eb2ba6dfdd9c085147488366b7f32f746bbec06136d5d4dc84c6d/sherpa_onnx-2.0.4-cp312-cp312-manylinux2014_aarch64.manylinux_2_17_aarch64.whl",
                           4901162, "8ec2a24f41c9a7d2f0d46ceb063d2d79e001bd395b1268f748b47f3bafa1589a"),
    ("cp313", "x86_64"): ("6a/ca/f4ddeaa7ac802ff2097fa5535149ece68765334f6dc707d8e6373fe7a36e/sherpa_onnx-2.0.4-cp313-cp313-manylinux2014_x86_64.manylinux_2_17_x86_64.whl",
                          5155286, "95bdde099e4dceb73d8579ee4a3840d0493522434345b80408f12cd1e2137079"),
    ("cp313", "aarch64"): ("1d/98/85fec18177d519e7a78f5dfea45455334785c65a99017c4231559c0aaac4/sherpa_onnx-2.0.4-cp313-cp313-manylinux2014_aarch64.manylinux_2_17_aarch64.whl",
                           4901122, "e6d37cbc0c68f944e22dd920b26dcabf7a83c395ed05d99165c06ab8c1fc83e8"),
    ("cp314", "x86_64"): ("d1/44/58b27ae47779c51bc4a4b530f8cfa4971dced655ebd5457fb15d9ec00df7/sherpa_onnx-2.0.4-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.whl",
                          5160487, "2995513aec4686ff2f47b50550a08455120543bf7093abdf69c0dc2aa13da901"),
    ("cp314", "aarch64"): ("3b/17/1c59e757a2362b853b1fd1e320b46d164e0ba636feb59476b08c561d7993/sherpa_onnx-2.0.4-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.whl",
                           4904983, "4b624339ed3d98a72b76625d4dfde0743b191812e581227bbafb3301e6afad2a"),
}

# Nutqni taniydigan model: GigaAM Multilingual v2 (MIT), ONNX'ga o'girilib, 4 bitga siqilgani: aniqligi 8 bitlisi bilan bir xil, hajmi va xotirasi kamroq.
# files: nomi va qayerdan olinishi (havola, hajmi, sha256). Birinchi manba yo'qolib qolsa, keyingisidan olinadi: u ham shu modelning o'zi
HF = "https://huggingface.co/iamrlufe/GigaAM-Multilingual-v2-sherpa-onnx/resolve/ac6589b4e4a3b03043c3a224d84296f0b9967dc9/"
HF2 = "https://huggingface.co/mercxry/sherpa-onnx-gigaam-multilingual-v2-e2e-int8/resolve/9a5fe011966fc4a9292e800bd00522a9ebb75de0/"
VAD = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"
MODEL = {
    "id": "gigaam-multilingual-v2", "rev": 1, "name": "GigaAM Multilingual v2", "ram": 1200, "dim": 64,
    "langs": ["uz", "ru", "en", "kk", "ky", "tg", "tk", "az", "be", "tt", "ba", "hy", "ka", "de", "fr", "es", "it", "pt", "nl", "pl", "ro"],
    "files": [
        ("encoder.onnx", [(HF + "4bit/encoder.int8.onnx", 447808990, "5a8b89cf463ebafe9738ae9dbc238f80418ee36b9e47264e67ba8fb0ce634732"),
                          (HF2 + "encoder.int8.onnx", 777709751, "bc67832ad5d1a8ede9950e91227c6545bdea9d9f8fb3b1590280e8a674fdd912")]),
        ("decoder.onnx", [(HF + "4bit/decoder.onnx", 8442691, "b8485b15e2fa8b77b7d025549ca2a800bc7feacf4fb6dcc364ada2aa34e95a83"),
                          (HF2 + "decoder.onnx", 8442683, "0aa0e1987a497ba6c4350728128045bf1938470a61b182531bd6292b528226a7")]),
        ("joiner.onnx", [(HF + "4bit/joiner.onnx", 6895177, "1f395c76684655825f62a5f0e08d1edb1c6066333b0f64b730958f3b682506fc"),
                         (HF2 + "joiner.onnx", 6895150, "e752fc91d782eccec993ce1e9fc8b3edc100cc3c0e0a1e796189ac6122fc4234")]),
        ("tokens.txt", [(u, 40401, "0d6873073f5ba056dcd2ecd57654f27ff84c2474c7b399b6d39a9dfecdf533f1") for u in (HF + "4bit/tokens.txt", HF2 + "tokens.txt")]),
        ("vad.onnx", [(VAD, 643854, "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6")]),     # Silero VAD (MIT): qayerda gapirilayotganini topadi
    ],
}
NEED = 3500                                                        # serverda jami shuncha MB xotira bo'lishi kerak ("4 GB" deb sotiladiganlarida 3,7-3,9 bo'ladi)
SMALL = "This server has too little memory for AI subtitles: at least 4 GB is needed."
NO_ROOM = "Not enough disk space: %.1f GB is needed, %.1f GB is free."
OLD_CPU = "The program does not work on the processor of this server."
NO_NET = "The download did not finish. Press “Try again”: it continues from where it stopped."
WRONG = "The downloaded file is not the expected one, so it was not installed. Try again later."


class Refused(Exception):
    """Panelda chiqadigan sabab."""


def memory():
    """Serverdagi jami xotira, MB; bilib bo'lmasa, 0."""
    try:
        with open("/proc/meminfo") as f:
            return int(f.readline().split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        return 0


def fits():
    return not 0 < memory() < NEED


def wheels():
    """Shu server uchun dastur fayllari; bo'lmasa, Refused."""
    if ARCH not in CORE:
        raise Refused("This processor type is not supported by AI subtitles.")
    if (TAG, ARCH) not in WHEELS:
        raise Refused("AI subtitles need Ubuntu 22.04, 24.04 or 26.04.")
    return [(PYPI + u, n, h) for u, n, h in (CORE[ARCH], WHEELS[TAG, ARCH])]


def offer():
    """Panelda rozilik so'rashdan oldin ko'rsatiladigan ma'lumot."""
    base = sum(x[1] for x in (CORE.get(ARCH, CORE["x86_64"]), WHEELS.get((TAG, ARCH), WHEELS["cp312", "x86_64"])))
    # Odatda usual yuklanadi. Asosiy manba ochilmasa, zaxiradagi nusxa kattaroq: size – shunda ham oshmaydigan hajm
    return {"size": base + sum(max(x[1] for x in f[1]) for f in MODEL["files"]), "usual": base + sum(f[1][0][1] for f in MODEL["files"]),
            "taken": taken(), "ram": MODEL["ram"], "memory": memory(), "fits": fits(), "model": MODEL["name"]}


def taken():
    """O'rnatilgan dastur va model diskda egallagan joy."""
    n = 0
    for d, _, names in os.walk(BOX):
        for x in names:
            try:
                n += os.lstat(os.path.join(d, x)).st_size
            except OSError:
                pass
    return n


# ---- o'rnatish ------------------------------------------------------------------------

def told(state, message="", percent=0, until=0):
    """Paneldagi foizli chiziq uchun: deploy/tasma dagi job_status bilan bir xil yozuv."""
    print("%3d%% %s" % (percent, message or state), flush=True)
    run = os.environ.get("TASMA_RUN", "/run/tasma")
    os.makedirs(run, exist_ok=True)
    path = os.path.join(run, "ai.json")
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump({"state": state, "domain": "", "message": message, "at": int(time.time()), "percent": percent, "until": until, "back": False}, f)
    os.chmod(path + ".new", 0o644)
    os.replace(path + ".new", path)


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


def half(path):
    return os.path.getsize(path) if os.path.exists(path) else 0


def room(need, folder):
    """need bayt yuklab, ochib, keyin ham serverga zaxira qoladimi? Yetmasa, sababi aytiladi."""
    need, free = need + (60 << 20) + RESERVE, shutil.disk_usage(folder).free
    if need > free:
        raise Refused(NO_ROOM % (need / 1e9 + 0.05, max(0, free / 1e9 - 0.05)))                # yaxlitlanganda ikkalasi bir xil chiqmasin


def fetch(places, to, moved=lambda n: None, rest=0):
    """Faylni oladi: uzilgan joyidan davom etadi, hajmi yoki yig'indisi boshqacha bo'lsa, qo'yilmaydi.

    places: (havola, hajmi, sha256). rest: bundan keyin yana qancha yuklanadi (joy yetishini bilish uchun).
    """
    wrong, box = False, os.path.dirname(to)
    if os.path.exists(to):                                           # oldingi urinishda olingan
        if digest(to) in [x[2] for x in places]:
            return
        os.remove(to)
    for n, (url, size, sha) in enumerate(places):
        part = os.path.join(box, sha + ".part")
        if size > places[0][1]:                                      # zaxiradagi nusxa kattaroq: joy boshida asosiysi uchun tekshirilgan
            try:
                room(size - half(part) + rest, box)
            except Refused:
                for x in places[:n]:
                    if half(os.path.join(box, x[2] + ".part")):
                        os.remove(os.path.join(box, x[2] + ".part"))
                room(size - half(part) + rest, box)
        for attempt in range(5):
            have = half(part)
            gone = False
            if have < size:
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": "Tasma", **({"Range": "bytes=%d-" % have} if have else {})})
                    with urllib.request.urlopen(req, timeout=40) as r, open(part, "ab" if have and r.status == 206 else "wb") as f:
                        have = f.tell()
                        while have < size:
                            data = r.read(min(1 << 18, size - have))
                            if not data:
                                break
                            f.write(data)
                            have += len(data)
                            moved(have / size)
                except (OSError, http.client.HTTPException, ValueError) as e:
                    print("Download interrupted:", url, repr(e), flush=True)
                    gone = getattr(e, "code", 0) in (401, 403, 404, 410)
            if have == size:
                if digest(part) == sha:
                    os.replace(part, to)
                    return
                print("Wrong checksum:", url, flush=True)
                wrong = True
            if have >= size:
                os.remove(part)
            if gone:
                break                                                # fayl u yerdan olib tashlangan: qayta urinish befoyda
            time.sleep(min(15, 2 ** attempt))
    raise Refused(WRONG if wrong else NO_NET)


def ready():
    try:
        with open(READY, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def install():
    parts, engine, model = wheels(), "engine-%s-%s" % (ENGINE, TAG), "model-%s-%d" % (MODEL["id"], MODEL["rev"])
    if not fits():
        raise Refused(SMALL)
    os.makedirs(BOX, mode=0o755, exist_ok=True)
    tmp = os.path.join(BOX, "tmp")
    os.makedirs(tmp, mode=0o755, exist_ok=True)
    keep = {x[2] + ".part" for x in parts + [x for f in MODEL["files"] for x in f[1]]} | {p[2] for p in parts} | {f[0] for f in MODEL["files"]}
    for name in os.listdir(tmp):                                     # faqat shu versiyaning yuklangan (yarmi yuklangan ham) fayllari qoladi
        if name not in keep:
            path = os.path.join(tmp, name)
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    need_engine, need_model = not os.path.isdir(os.path.join(BOX, engine)), not os.path.isdir(os.path.join(BOX, model))
    jobs = ([("", [p]) for p in parts] if need_engine else []) + (MODEL["files"] if need_model else [])
    total, done = sum(places[0][1] for _, places in jobs) or 1, 0
    def left(name, places):
        return 0 if os.path.exists(os.path.join(tmp, name or places[0][2])) else max(0, places[0][1] - half(os.path.join(tmp, places[0][2] + ".part")))

    if jobs:
        room(sum(left(*j) for j in jobs), tmp)
    seen = [0]

    def moved(share):
        if time.time() - seen[0] >= 1:
            seen[0], p = time.time(), 2 + int(88 * (done + share * jobs[k][1][0][1]) / total)
            told("running", "Downloading the speech model" if jobs[k][0] else "Downloading the speech program", p, min(90, p + 2))

    for k, (name, places) in enumerate(jobs):
        fetch(places, os.path.join(tmp, name or places[0][2]), moved, sum(left(*j) for j in jobs[k + 1:]))
        done += places[0][1]
    told("running", "Checking that it works", 90, 98)
    if need_engine:
        new = os.path.join(tmp, "engine")
        for p in parts:
            with zipfile.ZipFile(os.path.join(tmp, p[2])) as z:
                z.extractall(new)
        os.rename(new, os.path.join(BOX, engine))
    if need_model:
        new = os.path.join(tmp, "model")
        os.makedirs(new)
        for name, _ in MODEL["files"]:
            os.replace(os.path.join(tmp, name), os.path.join(new, name))
        os.rename(new, os.path.join(BOX, model))
    shutil.rmtree(tmp)
    subprocess.run(["chmod", "-R", "u=rwX,go=rX", BOX], check=True)
    box = {k: MODEL[k] for k in ("id", "rev", "name", "ram", "dim", "langs")}
    box.update(engine=engine, model=model, version=ENGINE, py=TAG, at=int(time.time()))
    trial(box)
    with open(READY + ".new", "w", encoding="utf-8") as f:
        json.dump(box, f)
    os.chmod(READY + ".new", 0o644)
    os.replace(READY + ".new", READY)
    for name in os.listdir(BOX):                                     # oldingi versiyalar
        if name not in (engine, model, "ready.json"):
            shutil.rmtree(os.path.join(BOX, name), ignore_errors=True)


def trial(box):
    """Kichik sinov: dastur shu protsessorda ishga tushadimi, model ochiladimi. Root emas, tasma foydalanuvchisi nomidan."""
    me = ["runuser", "-u", "tasma", "--"] if os.geteuid() == 0 and shutil.which("runuser") and not os.environ.get("TASMA_AI") else []
    p = subprocess.run([*me, "env", "PYTHONDONTWRITEBYTECODE=1", sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai.py"), "trial", json.dumps(box)],
                       capture_output=True, text=True, timeout=600)
    print(p.stdout.strip()[-500:], p.stderr.strip()[-1500:], flush=True)
    if p.returncode or '"ok": true' not in p.stdout:
        raise Refused(SMALL if p.returncode in (-9, 137) else OLD_CPU)


def main(what):
    if what == "off":
        shutil.rmtree(BOX, ignore_errors=True)
        return told("none")
    try:
        told("running", "Installation started", 1, 2)
        install()
        told("ok", "", 100, 100)
    except Refused as e:
        told("error", str(e))
        sys.exit(1)
    except Exception as e:
        print(repr(e), flush=True)
        told("error", "AI subtitles were not installed. Details on the server: journalctl -u tasma-ai-setup")
        sys.exit(1)


if __name__ == "__main__":
    main((sys.argv + [""])[1])
