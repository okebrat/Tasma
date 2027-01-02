"""Offline replay of the 79938a9 Silero experiment with cached public inputs.

TASMA_SRC is the 1.36 checkout. TASMA_VOICE_FIXTURES contains Silero .pt
packages, inputs/{uz_uz,ru_ru,en_us}.tsv from FLEURS, and the GigaAM install
in asr/. No samples, sentences or server settings go into the repository.
"""

from contextlib import contextmanager, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.request
import wave

WEIGHTS = {
    "v5_cis_base": "ba41b18f6a707ad93605a162998865e7c087153d2e010a26dd02229dab0e672a",
    "v5_cis_base_nostress": "0405777e332906f0644e08a680f7cfdc2137ea864090079c1fdd30a43c1b8761",
}


@contextmanager
def working_directory(path):
    previous = Path.cwd()
    try:
        os.chdir(path)
        yield
    finally:
        os.chdir(previous)


class Summary:
    """Keep numerical output, suppress the printed benchmark sentences."""

    def __init__(self):
        self.results = []
        self.scores = []

    def write(self, text):
        if text.startswith(("== ", "load ", "v5_cis_")):
            print(text, file=sys.__stdout__, flush=True)
            if " s of speech in " in text:
                self.results.append(text)
            if "recogniser hears" in text:
                self.scores.append(text)
        return len(text)

    def flush(self):
        pass


class Voice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not all(os.getenv(k) for k in ("TASMA_SRC", "TASMA_VOICE_FIXTURES")):
            raise unittest.SkipTest("See tts136.py for the offline test inputs")
        cls.script = Path(os.environ["TASMA_SRC"]).resolve() / "tests/ai_probe/dub.py"
        cls.cache = Path(os.environ["TASMA_VOICE_FIXTURES"]).resolve()
        box = cls.cache / "asr"
        ready = json.loads((box / "ready.json").read_text())
        cls.asr = box / ready["model"]
        engine = str(box / ready["engine"])
        sys.path.insert(0, engine)
        cls.addClassCleanup(sys.path.remove, engine)
        import torch

        cls.torch = torch

    def data(self, url):
        paths = {f"https://huggingface.co/datasets/google/fleurs/resolve/main/data/{k}/test.tsv":
                 self.cache / "inputs" / f"{k}.tsv" for k in ("uz_uz", "ru_ru", "en_us")}
        if url not in paths:
            raise AssertionError("Unexpected network request")
        return io.BytesIO(paths[url].read_bytes())

    def weights(self, repo, name, *, speaker, **opts):
        self.assertEqual((repo, name), ("snakers4/silero-models", "silero_tts"))
        filename = self.cache / (speaker + ".pt")
        with filename.open("rb") as source:
            self.assertEqual(hashlib.file_digest(source, "sha256").hexdigest(), WEIGHTS[speaker])
        model = self.torch.package.PackageImporter(str(filename)).load_pickle("tts_models", "model")
        return model, None

    def run_probe(self, loader):
        capture, files = Summary(), []
        original = wave.open

        def collect(path, mode):
            if mode == "wb":
                if str(path) in files:
                    print(f"Reused WAV name {path}", file=sys.__stdout__, flush=True)
                files.append(str(path))
            return original(path, mode)

        with (
            tempfile.TemporaryDirectory() as folder,
            working_directory(folder),
            patch.object(sys, "argv", [str(self.script), "tts", "2", str(self.asr)]),
            patch.object(urllib.request, "urlopen", self.data),
            patch.object(self.torch.hub, "load", loader),
            patch.object(wave, "open", collect),
            redirect_stdout(capture),
        ):
            runpy.run_path(str(self.script), run_name="__main__")
            names = list(Path(folder).glob("out-*.wav"))
            print(f"WAV writes {len(files)}, distinct files {len(names)}", file=sys.__stdout__, flush=True)
            for name in names:
                with original(str(name), "rb") as f:
                    self.assertGreater(f.getnframes(), 0)
                    self.assertEqual(f.getframerate(), 48000)
            return capture, files, len(names)

    def test_missing_models_report_failure(self):
        attempts = []

        def unavailable(*args, **kwargs):
            attempts.append(kwargs["speaker"])
            raise TimeoutError("offline test")

        try:
            _, files, _ = self.run_probe(unavailable)
        except SystemExit as e:
            self.assertTrue(attempts)
            self.assertNotIn(e.code, (0, None))
        else:
            self.assertTrue(attempts)
            self.assertFalse(files)
            self.fail("The probe returned success without loading any voice model")

    def test_real_models_keep_each_sample(self):
        capture, files, count = self.run_probe(self.weights)
        with self.subTest(check="synthesis and recognition"):
            self.assertCountEqual(
                [line.split(":")[0] for line in capture.results],
                ["== cyr v5_cis_base_nostress uzb_saida", "== cyr v5_cis_base uzb_saida",
                 "== lat v5_cis_base_nostress uzb_saida"],
            )
            for line in capture.results:
                self.assertRegex(line, r"40 ok, 0 fell, [1-9]\d* s of speech")
            self.assertEqual(len(capture.scores), 3)
        with self.subTest(check="preserve four samples per comparison"):
            self.assertEqual(len(files), 12)
            self.assertEqual(count, len(files), "Different conditions wrote to the same WAV filename")


if __name__ == "__main__":
    unittest.main()
