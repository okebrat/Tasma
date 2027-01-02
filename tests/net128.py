"""Local RTMP destinations. A repeated local FLV replaces the internal MediaMTX hop."""
import contextlib
import io
import json
from pathlib import Path
import secrets
import socket
import subprocess
import time
import unittest
from unittest.mock import patch

from efir import BOX, live, push


class Networks(unittest.TestCase):
    def fixture(self, codec):
        path = Path(BOX) / (codec+".m3u8")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180:d=12:r=25",
                        "-f", "lavfi", "-i", "sine=d=12", "-c:v", codec, "-threads", "2",
                        "-preset", "ultrafast", "-g", "50", "-c:a", "aac", "-hls_time", "2",
                        "-hls_list_size", "0", str(path)], stderr=subprocess.DEVNULL, check=True)
        return str(path)

    def test_backup_and_fanout(self):
        clips = [self.fixture(codec) for codec in ("libx264", "libx265")]
        vid = "channel001"
        feed = Path(BOX) / "internal.flv"
        for i, source in enumerate(clips):
            cmd = push.feed(source, vid, i == 0, (320, 180, 400))
            proc = subprocess.run(cmd[:-1]+["-t", "3", str(feed)], capture_output=True, timeout=30)
            self.assertEqual(proc.returncode, 0, proc.stderr[-200:])
            codecs = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                                              "stream=codec_name", "-of", "csv=p=0", str(feed)])
            self.assertEqual(set(codecs.split()), {b"h264", b"aac"})
        def port():
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                return s.getsockname()[1]
        xs = push.clean([dict(kind="other", url=f"rtmp://127.0.0.1:{port()}/live",
                              key=secrets.token_hex(12), on=True) for _ in range(2)], [])
        got = Path(BOX) / "received.ts"
        rx = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-listen", "1", "-i",
                               push.target(xs[0]), "-c", "copy", "-f", "mpegts", str(got)],
                              stderr=subprocess.DEVNULL)
        self.addCleanup(rx.wait)
        self.addCleanup(rx.kill)
        original = push.send
        def send(channel, x):
            cmd = original(channel, x)
            i = cmd.index("-i")
            return cmd[:i] + ["-re", "-stream_loop", "-1", "-i", str(feed)] + cmd[i+2:]
        p = push.Pusher(vid)
        self.addCleanup(p.stop)
        size = lambda: got.stat().st_size if got.exists() else 0
        with patch.object(push, "send", send), patch.object(p.feed, "running", return_value=True), \
             contextlib.redirect_stdout(io.StringIO()) as log:
            p.feed.p = object()
            try:
                for _ in range(35):
                    p.tick(xs, True, clips[1], None, (320, 180, 400), None)
                    if [p.told()[x["id"]]["state"] for x in xs] == ["on", "bad"] and size():
                        break
                    time.sleep(1)
                else:
                    self.fail("expected one active and one disconnected receiver")
                a = size()
                for _ in range(10):
                    time.sleep(1)
                    p.tick(xs, True, clips[1], None, (320, 180, 400), None)
                self.assertGreater(size(), a + 50000)
                self.assertEqual(p.told()[xs[0]["id"]]["state"], "on")
                for x in xs:
                    self.assertFalse(x["key"] in log.getvalue()+json.dumps(p.told()))
            finally:
                p.feed.p = None


if __name__ == "__main__":
    unittest.main(verbosity=2)
