"""AI subtitles on a real server with the real program and model, through the panel in Chrome, the way a newcomer goes: find it, agree, wait, read, correct, show, remove.

python3 tests/aipanel.py http://SERVER PASSWORD       the server is the docker container "server"; LONG=1 listens to an hour-long film and measures time and memory
The speech is from FLEURS (Google, CC BY 4.0): real people read sentences whose text is known, so mistakes are counted.
"""
import array
import csv
import io
import json
import os
import re
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
import unicodedata
import urllib.request
import wave

from playwright.sync_api import sync_playwright

BASE, PASSWORD = sys.argv[1].rstrip("/"), sys.argv[2]
LONG = os.environ.get("LONG") == "1"
WORK = tempfile.mkdtemp()
RATE = 16000
FLEURS = "https://huggingface.co/datasets/google/fleurs/resolve/main/data/%s/"
passed, failed = [], []


def check(name, good, info=""):
    (passed if good else failed).append(name)
    print("%s %s %s" % ("✓" if good else "✗", name, info), flush=True)
    if not good and os.environ.get("GITHUB_ACTIONS"):
        print("::error title=AI subtitr::%s | %s" % (name, str(info).replace("\n", " ")[:600]), flush=True)


def wait(fn, secs=30, step=0.5):
    end = time.time() + secs
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(step)
    return fn()


def sh(cmd):
    return subprocess.run(["docker", "exec", "server", "bash", "-c", cmd], capture_output=True, text=True).stdout.strip()


def clips(code, count):
    """[(text, pcm)]"""
    for attempt in range(5):
        try:
            rows = {r[1]: r[2] for r in csv.reader(io.StringIO(urllib.request.urlopen(FLEURS % code + "test.tsv", timeout=60).read().decode()), delimiter="\t", quoting=csv.QUOTE_NONE) if len(r) > 4}
            out = []
            with tarfile.open(fileobj=urllib.request.urlopen(FLEURS % code + "audio/test.tar.gz", timeout=60), mode="r|gz") as t:
                for m in t:
                    name = os.path.basename(m.name)
                    if m.isfile() and name in rows:
                        pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "pipe:1"], input=t.extractfile(m).read(), capture_output=True).stdout
                        out.append((rows[name], even(pcm)))
                        if len(out) >= count:
                            return out
            return out
        except OSError as e:
            print("speech samples:", repr(e), flush=True)
            time.sleep(5 * attempt + 5)
    raise SystemExit("no speech samples")


def even(pcm):
    """Some of these recordings are almost silent, quieter than the music added below: they are brought to the loudness of speech in a film."""
    x = array.array("h", pcm)
    k = 0.08 * 32768 / max(1, (sum(v * v for v in x) / len(x)) ** 0.5)
    return array.array("h", [max(-32767, min(32767, int(v * k))) for v in x]).tobytes()


def track(name, parts):
    """Sentences one after another with a pause: the file and when each one starts."""
    path, at, pcm = os.path.join(WORK, name), [], b""
    pause = b"\0\0" * int(1.5 * RATE)
    for _, x in parts:
        at.append(len(pcm) / 2 / RATE)
        pcm += x + pause
    with wave.open(path, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(RATE), w.writeframes(pcm)
    return path, at, len(pcm) / 2 / RATE


def words(text):
    text = re.sub("[‘’ʻʼ`´']", "'", unicodedata.normalize("NFC", text).lower().replace("ё", "е"))
    return re.sub(r"[^\w' ]", " ", text).split()


def mistakes(want, got):
    row = list(range(len(got) + 1))
    for i, x in enumerate(want, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(got, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return 100 * row[-1] / len(want)


def upload(page, path):
    with page.expect_file_chooser() as chosen:
        page.click("main button:has-text('Upload video')")
    chosen.value.set_files(path)


def main():
    uz, ru = clips("uz_uz", 40), clips("ru_ru", 40 if not LONG else 10)
    a, at, secs = track("uz.wav", uz * (8 if LONG else 1))
    b, _, other = track("ru.wav", ru)
    film, length = os.path.join(WORK, "Film.mkv"), max(secs, other) + 4
    # loud music and noise under the speech; the audio starts two seconds after the picture, as it does in many films
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=24:d=%d" % length, "-itsoffset", "2", "-i", a, "-itsoffset", "2", "-i", b,
                    "-f", "lavfi", "-i", "anoisesrc=c=pink:a=0.05:r=48000", "-f", "lavfi", "-i", "aevalsrc='0.04*sin(2*PI*220*t)+0.04*sin(2*PI*277*t)+0.04*sin(2*PI*330*t)':s=48000", "-filter_complex",
                    "[3][4]amix=2:normalize=0,asplit[m][n];[1][m]amix=2:normalize=0:duration=first[x];[2][n]amix=2:normalize=0:duration=first[y]", "-map", "0:v", "-map", "[x]", "-map", "[y]",
                    "-t", str(length), "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-ac", "2", "-metadata:s:a:0", "language=uzb", "-metadata:s:a:1", "language=rus", film], check=True)
    small = os.path.join(WORK, "Kichik.avi")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=24:d=40", "-c:v", "mpeg4", "-q:v", "3", small], check=True)
    print("film: %d s, %d MB" % (length, os.path.getsize(film) >> 20), flush=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROME", "/usr/bin/google-chrome"), args=["--autoplay-policy=no-user-gesture-required", "--no-proxy-server"])
        ctx = browser.new_context(viewport={"width": 1200, "height": 850}, locale="en-US")
        page, errors, asked = ctx.new_page(), [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: (asked.append(d.message), d.accept()))
        get = lambda url: page.evaluate("u => fetch(u, {headers: {'X-Panel': '1'}}).then(r => r.json())", url)
        video = lambda: next((v for v in get("/api/state")["videos"] if v["title"] == "Film"), None)
        job = lambda: get("/api/videos/%s/ai" % vid)["jobs"][0]
        box = lambda: page.inner_text("#aibox")
        card = lambda: page.inner_text("main button.item:has-text('Film')")
        setup = "#aibox button:has-text('Turn on AI subtitles'), #aibox button:has-text('Details')"      # the second one while it is being installed

        page.goto(BASE)
        page.fill("input[type=password]", PASSWORD)
        page.click("button")
        page.wait_for_selector("#nav")
        page.click("#nav >> text=Videos")
        upload(page, film)
        check("the film is being uploaded", wait(video, 60), page.inner_text("body")[:500])
        check("the film is ready", wait(lambda: video()["status"] == "ready", 600, 2), video())
        vid = video()["id"]

        # ---- find it and agree
        page.click("main button.item:has-text('Film')")
        page.click(setup)
        text = wait(lambda: "Install" in page.inner_text("#aisetup") and page.inner_text("#aisetup"))
        check("what will be installed is said before anything happens", "MB in total" in text and "not sent anywhere" in text and "Uz" not in asked, text[:900])
        check("nothing is there before the consent", sh("ls /opt/tasma-ai 2>/dev/null; systemctl is-active tasma-ai; systemctl is-enabled tasma-ai").split() in (["inactive", "disabled"], ["failed", "disabled"]), sh("ls /opt/tasma-ai 2>&1; systemctl is-active tasma-ai; systemctl is-enabled tasma-ai"))
        began = time.time()
        page.click("#aisetup button:has-text('Install')")
        seen = []

        def progress():
            if page.locator("#aibar b").count():
                n = int(page.inner_text("#aibar b").rstrip("%"))
                if not seen or seen[-1] != n:
                    seen.append(n)
            return page.locator("#ainew").count() or page.locator("#aisetup [role=alert]").count()
        wait(progress, 60, 0.3)
        if not page.locator("#ainew").count():                       # close the window in the middle: it goes on by itself
            page.keyboard.press("Escape")
            page.click("#nav >> text=Settings")
            page.wait_for_selector("#aiset #aibar, #aiset >> text=Installed")
            check("the progress is in Settings too", True, page.inner_text("#aiset")[:120])
            page.click("#nav >> text=Videos")
            page.click("main button.item:has-text('Film')")
            page.wait_for_selector("#aibar, #ainew")
            check("and in the window of the video", True, box()[:120])
            if not page.locator("#ainew").count():
                page.click(setup)
        ok = wait(progress, 900, 0.3) and page.locator("#ainew").count()
        check("installed in %d s, the percent only grew" % (time.time() - began), ok and seen == sorted(seen) and len(seen) > 3, (seen, page.inner_text("#sheetbody")[:300]))
        if not ok:
            print(sh("journalctl -u tasma-ai-setup --no-pager | tail -40"))
            raise SystemExit(1)
        print(sh("du -sh /opt/tasma-ai; cat /opt/tasma-ai/ready.json; systemctl is-active tasma-ai"), flush=True)

        # ---- the text
        page.click("#ainew button")
        check("the work is seen at once", wait(lambda: re.search("In the queue|Listening|Waiting", box()), 10), box()[:200])
        page.keyboard.press("Escape")
        check("in the list of videos too, without opening anything", wait(lambda: re.search(r"AI subtitles (are being made: \d+%|are in the queue|are ready)", card()), 15), card())
        page.click("main button.item:has-text('Film')")
        page.wait_for_selector("#aibox .aijob")
        began, peak, lag, last = time.time(), 0, [], 0
        while time.time() - began < (3000 if LONG else 900) and job()["state"] in ("queued", "running"):
            peak = max(peak, int(sh("grep -h VmHWM /proc/$(pgrep -f '[a]i.py hear' | head -1)/status 2>/dev/null | tr -dc 0-9") or 0))
            t = time.time()
            page.evaluate("u => fetch(u).then(r => r.text())", "/v/" + vid)
            lag.append(time.time() - t)
            if time.time() - last > 60:
                last = time.time()
                print("  %4d s: %s, %d MB, %s" % (time.time() - began, box().split("\n")[1:2], peak >> 10, sh("cut -d' ' -f1 /proc/loadavg")), flush=True)
            time.sleep(2)
        took, j = time.time() - began, job()
        check("the text is ready", j["state"] == "ready" and j["lines"] > 20, j)
        check("the top of the window says so", wait(lambda: "AI subtitles are ready" in page.inner_text("#vstate"), 15), page.inner_text("#vstate"))
        print("== MEASURED: %d s of audio in %d s (%.1f times faster), memory %d MB, page answer %.0f ms usually, %.0f ms at worst" % (
            secs, took, secs / took, peak >> 10, 1000 * statistics.median(lag), 1000 * max(lag)), flush=True)
        check("memory as promised", 0 < peak >> 10 <= get("/api/ai")["offer"]["ram"], peak >> 10)
        check("the site answers while it listens", statistics.median(lag) < 0.5, max(lag))
        cues = get("/api/ai/" + j["id"])["cues"]
        rate = mistakes(words(" ".join(x for x, _ in uz)), words(" ".join(c[2] for c in cues if not LONG or c[0] < at[len(uz)] + 1)))
        check("Uzbek words: %.1f%% mistakes" % rate, rate < 15)
        check("the language is recognised", j["lang"] == "uz", j["lang"])
        late = [min((c[0] - 2 - t for c in cues if c[0] - 2 - t > -0.6), default=99) for t in at]
        good = sum(1 for x in late if -0.35 <= x <= 1.6) / len(late)
        check("the lines start when the sentence starts", good > 0.9, "%.0f%%, usually %.2f s" % (100 * good, statistics.median(late)))
        for c in cues[:6]:
            print("   %7.2f %7.2f %s" % (c[0], c[1], c[2].replace("\n", " / ")))

        # ---- read, correct, show
        if not LONG:
            page.click("#vstate >> text=Check the text")
            page.wait_for_selector(".cue textarea")
            page.click(".cue >> nth=3 >> button >> nth=0")
            frame = lambda: next(f for f in page.frames if "/v/" + vid in f.url)
            now = wait(lambda: (lambda t: t > cues[3][0] - 1 and t)(frame().evaluate("() => document.querySelector('video').currentTime")), 20)
            check("▶ plays the line", now and now < cues[3][1] + 5 and wait(lambda: page.locator(".cue.now").count(), 10), (now, cues[3]))
            page.fill(".cue >> nth=0 >> textarea", "Mening tuzatgan qatorim")
            check("saved by itself", wait(lambda: page.inner_text("#ainote") == "All changes are saved" and get("/api/ai/" + j["id"])["cues"][0][2] == "Mening tuzatgan qatorim", 15), page.inner_text("#ainote"))
            check("viewers do not see it yet", not [s for s in video()["subs"] if s.get("ai")], video()["subs"])
            page.click("#aitext >> text=Show in the player >> nth=0")
            check("shown", wait(lambda: [s for s in video()["subs"] if s.get("ai")], 15), page.inner_text("#ainote"))
            check("the language is plain words", "O‘zbekcha" in page.inner_text("#aitongue") and not page.locator("#f-ailang").is_visible(), page.inner_text("#aitongue"))
            page.click("#aitongue summary")
            page.select_option("#f-ailang", "ru")
            check("a wrong language is noticed", wait(lambda: "The text looks like O‘zbekcha" in page.inner_text("#aitongue"), 5), page.inner_text("#aitongue"))
            page.click("#aitongue button:has-text('Set to')")
            check("and corrected with one button", wait(lambda: "looks like" not in page.inner_text("#aitongue"), 5), page.inner_text("#aitongue"))
            guest = ctx.new_page()                                    # the player outside the panel
            guest.goto(BASE + "/v/" + vid)
            guest.click("#big")
            wait(lambda: guest.evaluate("() => document.querySelector('video').currentTime") > 0.5, 30)
            guest.click("#cc")
            guest.click("#menu >> text=(AI)")
            guest.evaluate("t => { document.querySelector('video').currentTime = t }", cues[0][0] + 0.1)
            check("a viewer sees the corrected line", wait(lambda: "Mening tuzatgan qatorim" in guest.inner_text("#subs"), 20, 0.1), guest.inner_text("#subs"))
            guest.close()
            page.click("dialog >> text=Back")
            check("the state is said", wait(lambda: "Shown in the player" in box(), 10), box()[:200])

            # ---- everything that can interrupt it, one after another
            page.click("#aibox summary")
            page.select_option("#f-aiaudio", "1")
            page.click("#ainew button")
            heard = lambda: get("/api/videos/%s/ai" % vid)["jobs"][0]
            check("the second audio track is being listened to", wait(lambda: heard()["audio"] == 1 and heard()["at"] > 25, 120), heard())
            sh("pkill -9 -f '[a]i.py hear'")
            was = heard()["at"]
            check("killed: goes on", wait(lambda: heard()["state"] == "running" and heard()["at"] > was + 10, 60), (was, heard()))
            other_tab = ctx.new_page()
            other_tab.goto(BASE)
            other_tab.click("#nav >> text=Videos")
            upload(other_tab, small)
            check("a video came in: it steps aside and says so", wait(lambda: heard()["why"] == "video" and "a video is being processed" in box(), 60, 0.2), (heard(), box()[:300]))
            check("and its memory is free", not sh("pgrep -f '[a]i.py hear'"))
            check("the video is done: goes on", wait(lambda: heard()["state"] == "running", 400, 1), heard())
            other_tab.close()
            was = heard()["at"]
            sh("systemctl restart tasma-ai")
            check("the service restarted: goes on", wait(lambda: heard()["state"] == "running" and heard()["at"] > was, 60), (was, heard()))
            page.click("#aibox .aijob button:has-text('Stop')")
            check("stopped by hand", wait(lambda: "Stopped at" in box() and heard()["state"] == "stopped", 15), box()[:200])
            page.click("#aibox .aijob button:has-text('Continue')")
            check("finished", wait(lambda: heard()["state"] == "ready", 400, 1), heard())
            got = get("/api/ai/" + heard()["id"])["cues"]
            rate = mistakes(words(" ".join(x for x, _ in ru)), words(" ".join(c[2] for c in got)))
            check("Russian after all the interruptions: %.1f%% mistakes" % rate, rate < 12 and heard()["lang"] == "ru" and got == sorted(got), heard())
            page.screenshot(path=os.path.join(os.environ.get("SHOTS", WORK), "ai.png"))

            # ---- remove it
            page.keyboard.press("Escape")
            page.click("#nav >> text=Settings")
            page.click("#aiset button:has-text('Remove')")
            check("removed after a question", wait(lambda: "not installed" in page.inner_text("#aiset"), 60), (asked[-1:], page.inner_text("#aiset")[:200]))
            check("the server is clean", wait(lambda: not sh("ls -A /opt/tasma-ai 2>/dev/null; pgrep -f '[a]i.py'") and sh("systemctl is-enabled tasma-ai") == "disabled", 20), sh("ls -la /opt/tasma-ai 2>&1; pgrep -af ai.py; systemctl is-enabled tasma-ai"))
            check("the subtitles stay", [s["name"] for s in video()["subs"] if s.get("ai")] == ["O‘zbekcha (AI)"], video()["subs"])
        check("no errors on the page", not errors, errors)
        browser.close()
    print(json.dumps({"failed": failed}, ensure_ascii=False))
    print("\n%d ta o‘tdi, %d ta xato" % (len(passed), len(failed)))
    sys.exit(1 if failed or not passed else 0)


if __name__ == "__main__":
    main()
