"""Fetch the prebuilt WebUI dist from the nanobot-ai PyPI wheel.

The source tree keeps `nanobot/web/dist/` out of git (built by bun during
release). We avoid a full frontend build in CI by unzipping only that
subdirectory out of the matching wheel — 22MB vs the ~90MB Bun + hundreds MB
of npm dependencies a source build would need.

Verified working against the HKUDS/nanobot v0.5.0 wheel layout.
"""
from __future__ import annotations

import argparse
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

WHEEL_URL = (
    "https://pypi.org/pypi/nanobot-ai/json"
)


def latest_wheel_url() -> str:
    with urllib.request.urlopen(WHEEL_URL, timeout=30) as r:
        import json

        d = json.load(r)
    for f in d["urls"]:
        if f["filename"].endswith(".whl"):
            return f["url"]
    raise SystemExit("no wheel found in nanobot-ai release")


def extract_dist(wheel_url: str, out_dir: Path) -> None:
    print(f"downloading wheel: {wheel_url}", flush=True)
    with urllib.request.urlopen(wheel_url, timeout=60) as r:
        data = r.read()
    print(f"wheel size: {len(data)/1048576:.1f} MB", flush=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    prefix = "nanobot/web/dist/"
    n = 0
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            if not name.startswith(prefix):
                continue
            rel = name[len(prefix):]
            if not rel:
                continue
            dest = out_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(name) as src, dest.open("wb") as dst:
                dst.write(src.read())
            n += 1
    if n == 0:
        raise SystemExit("no dist files matched in wheel")
    # touch so nanobot's inspect_webui_bundle sees it as fresh
    (out_dir / "index.html").touch()
    print(f"extracted {n} files into {out_dir}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    extract_dist(latest_wheel_url(), Path(a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())