"""Compare the AI download size shown in the panel with its local file list.

Run with python3 tests/ai_offer.py /path/to/the/AI/prototype/app.
No model installation, network requests, or file downloads are needed.
"""
import argparse
from pathlib import Path
import sys
from unittest.mock import patch


def check(aiset):
    """Model one successful copy per file, without retries or partial downloads."""
    groups = [locations for _, locations in aiset.MODEL["files"]]
    first = sum(locations[0][1] for locations in groups)
    last = sum(locations[-1][1] for locations in groups)
    failures = []
    print("python arch offer_bytes primary_bytes fallback_bytes")
    for tag, arch in sorted(aiset.WHEELS):
        with patch.object(aiset, "TAG", tag), patch.object(aiset, "ARCH", arch):
            packages = sum(size for _, size, _ in aiset.wheels())
            shown = aiset.offer()["size"]
        primary, fallback = packages + first, packages + last
        print(tag, arch, shown, primary, fallback)
        for name, size in (("primary", primary), ("fallback", fallback)):
            if size > shown:
                failures.append(f"{tag} {arch} {name}: {size - shown} bytes above the offer")
    if not groups or not aiset.WHEELS:
        raise RuntimeError("No supported model and runtime combination found")
    if failures:
        raise AssertionError("\n".join(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path, nargs="?", default=Path(__file__).resolve().parents[1] / "app")
    app = parser.parse_args().app.resolve()
    if not (app / "aiset.py").is_file():
        parser.error("Supply the app directory from the AI subtitle prototype with aiset.py")
    sys.path.insert(0, str(app))
    import aiset

    check(aiset)


if __name__ == "__main__":
    main()
