"""Measure a local AI install with the first model host unavailable.

Opt in with --download. Only the public packages pinned by the supplied AI
checkout are downloaded. The normal installer verifies and opens the model.
The install lives in a fresh temporary directory, never the server's AI box.
"""

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from unittest.mock import patch


class Body:
    def __init__(self, response, totals):
        self.response = response
        self.status = response.status
        self.totals = totals

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.response.close()

    def read(self, n):
        chunk = self.response.read(n)
        self.totals["body_bytes"] += len(chunk)
        return chunk


def measure(aiset):
    offer = aiset.offer()
    totals = dict(usual=offer["usual"], maximum=offer["size"], body_bytes=0,
                  primary_unavailable=0, spare_responses=0, peak_observed=0)
    allowed = {url for url, _, _ in aiset.wheels()}
    allowed.update(url for _, places in aiset.MODEL["files"] for url, _, _ in places)
    opened = urllib.request.urlopen

    def download(req, **kw):
        url = req.full_url
        if url not in allowed:
            raise AssertionError("Unexpected download")
        if url.startswith(aiset.HF):
            totals["primary_unavailable"] += 1
            raise urllib.error.HTTPError(url, 404, "offline fixture", {}, None)
        response = opened(req, **kw)
        totals["spare_responses"] += int(url.startswith(aiset.HF2))
        return Body(response, totals)

    stop = threading.Event()

    def sample():
        while not stop.wait(0.05):
            totals["peak_observed"] = max(totals["peak_observed"], aiset.taken())

    start = time.monotonic()
    watcher = threading.Thread(target=sample, daemon=True)
    watcher.start()
    try:
        with patch.object(urllib.request, "urlopen", download):
            aiset.install()
        if not aiset.ready() or not totals["spare_responses"] or not totals["primary_unavailable"]:
            raise AssertionError("A working installation from the spare source is required")
        files = sum(f.stat().st_size for f in Path(aiset.BOX).rglob("*") if f.is_file())
        if files != aiset.offer()["taken"]:
            raise AssertionError("The panel's removal estimate differs from installed file sizes")
        totals["installed"] = files
        totals["allocated"] = sum(f.stat().st_blocks * 512 for f in Path(aiset.BOX).rglob("*") if f.is_file())
    finally:
        stop.set()
        watcher.join()
        totals["elapsed_s"] = round(time.monotonic() - start, 2)
        print(json.dumps(totals, sort_keys=True), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("--download", action="store_true", help="Download the public installation files")
    args = parser.parse_args()
    if not args.download or not (args.app / "aiset.py").is_file():
        parser.error("Pass --download and the path to the AI checkout's app directory")
    sys.path.insert(0, str(args.app.resolve()))
    with tempfile.TemporaryDirectory(prefix="tasma-spare-") as folder:
        os.environ["TASMA_AI"] = str(Path(folder) / "box")
        os.environ["TASMA_RUN"] = str(Path(folder) / "run")
        os.environ["TASMA_DATA"] = str(Path(folder) / "data")
        import aiset

        measure(aiset)


if __name__ == "__main__":
    main()
