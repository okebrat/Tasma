"""AI subtitr dasturini o'rnatadi va olib tashlaydi. Root ishga tushiradi ("tasma ai on"), faqat egasi panelda rozi bo'lgandan keyin.

Hamma narsa /opt/tasma-ai ichida: engine-... (dastur) va model-... (nutqni taniydigan model). ready.json oxirida yoziladi: u bor bo'lsa,
o'rnatilgani to'liq va sinab ko'rilgan. Har bir fayl aniq versiyada, hajmi va SHA-256 yig'indisi bilan olinadi: boshqasi kelsa, qo'yilmaydi.
Ishlash paytida hech narsa yuklab olinmaydi va hech qayerga yuborilmaydi.

    aiset.py on     o'rnatish yoki yangilash (uzilgan yuklab olish qolgan joyidan davom etadi)
    aiset.py off    dastur va modelni o'chirish; yaratilgan subtitrlar qoladi
"""
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.error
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

# Nutqni taniydigan model: GigaAM Multilingual v2 (MIT), ONNX'ga o'girilgani. files: nomi, hajmi, sha256, havolalar (birinchisi ishlamasa, keyingisi)
MODEL = {
    "id": "gigaam-multilingual-v2", "rev": 1, "name": "GigaAM Multilingual v2", "ram": 1900, "dim": 64,
    "langs": ["uz", "ru", "en", "kk", "ky", "tg", "tk", "az", "be", "tt", "ba", "hy", "ka", "de", "fr", "es", "it", "pt", "nl", "pl", "ro"],
    "files": [],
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
    get = sum(f[1] for f in MODEL["files"]) + sum(x[1] for x in (CORE.get(ARCH, CORE["x86_64"]), WHEELS.get((TAG, ARCH), WHEELS["cp312", "x86_64"])))
    return {"size": get + (35 << 20), "ram": MODEL["ram"], "memory": memory(), "fits": fits(), "model": MODEL["name"]}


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


def fetch(urls, size, sha, to, moved=lambda n: None):
    """Faylni oladi: uzilgan joyidan davom etadi, hajmi yoki yig'indisi boshqacha bo'lsa, qo'yilmaydi."""
    part, wrong = to + ".part", False
    for attempt in range(6):
        have = os.path.getsize(part) if os.path.exists(part) else 0
        if have > size:
            os.remove(part)
            have = 0
        if have < size:
            try:
                req = urllib.request.Request(urls[attempt % len(urls)], headers={"User-Agent": "Tasma", **({"Range": "bytes=%d-" % have} if have else {})})
                with urllib.request.urlopen(req, timeout=40) as r, open(part, "ab" if have and r.status == 206 else "wb") as f:
                    have = f.tell()
                    while have < size:
                        data = r.read(min(1 << 18, size - have))
                        if not data:
                            break
                        f.write(data)
                        have += len(data)
                        moved(have)
            except (OSError, urllib.error.URLError, ValueError) as e:
                print("Download interrupted:", repr(e), flush=True)
        if os.path.exists(part) and os.path.getsize(part) == size:
            if digest(part) == sha:
                os.replace(part, to)
                return
            wrong = True
            os.remove(part)
        time.sleep(min(20, 2 ** attempt))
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
    for name in os.listdir(tmp):                                     # faqat shu versiyaning yarim yuklangan fayllari qoladi
        if name not in {h + ".part" for h in [p[2] for p in parts] + [f[2] for f in MODEL["files"]]}:
            path = os.path.join(tmp, name)
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    need_engine, need_model = not os.path.isdir(os.path.join(BOX, engine)), not os.path.isdir(os.path.join(BOX, model))
    jobs = ([(None, [u], n, h) for u, n, h in parts] if need_engine else []) + ([(f[0], f[3], f[1], f[2]) for f in MODEL["files"]] if need_model else [])
    total, done = sum(j[2] for j in jobs) or 1, 0
    half = sum(os.path.getsize(os.path.join(tmp, x)) for x in os.listdir(tmp))
    need, free = total - half + (60 << 20) + RESERVE, shutil.disk_usage(BOX).free
    if jobs and need > free:
        raise Refused(NO_ROOM % (need / 1e9, free / 1e9))
    seen = [0]

    def moved(n):
        if time.time() - seen[0] >= 1:
            seen[0], p = time.time(), 2 + int(88 * (done + n) / total)
            told("running", "Downloading the speech model" if jobs[k][0] else "Downloading the speech program", p, min(90, p + 2))

    for k, (name, urls, size, sha) in enumerate(jobs):
        fetch(urls, size, sha, os.path.join(tmp, sha), moved)
        done += size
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
        for name, _, sha, _ in MODEL["files"]:
            os.replace(os.path.join(tmp, sha), os.path.join(new, name))
        os.rename(new, os.path.join(BOX, model))
    shutil.rmtree(tmp)
    subprocess.run(["chmod", "-R", "u=rwX,go=rX", BOX], check=True)
    box = {k: MODEL[k] for k in ("id", "rev", "name", "ram", "dim", "langs")}
    box.update(engine=engine, model=model, version=ENGINE, at=int(time.time()))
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
