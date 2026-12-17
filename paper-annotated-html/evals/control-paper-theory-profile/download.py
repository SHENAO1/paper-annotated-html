#!/usr/bin/env python3
"""Download and verify the CC BY 4.0 open-access PDF for control-paper-theory-profile.

Paper:   Smooth Zone Barrier Lyapunov Functions for Nonlinear Constrained Control Systems
Authors: Hamed Rahimi Nohooji, Holger Voos (2024)
Source:  https://arxiv.org/abs/2411.06288v1
PDF URL: https://arxiv.org/pdf/2411.06288v1.pdf
License: CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)
Pages:   6 (embedded text layer)
"""
from __future__ import annotations

import hashlib
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = "https://arxiv.org/pdf/2411.06288v1.pdf"
LICENSE = "CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)"
EXPECTED_SHA256 = "f4ab1c37bff7dc35e8e898dba4a9ba744714e1380c0e9d25002a43b080f9864c"
FILENAME = "barrier-lyapunov-control.pdf"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    here = Path(__file__).resolve().parent
    out = here / "files" / FILENAME
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.is_file():
        actual = sha256_bytes(out.read_bytes())
        if actual == EXPECTED_SHA256:
            print(f"OK (cached): {out}  sha256={actual}")
            return 0
        print(f"WARN cached file checksum mismatch ({actual}), re-downloading...", file=sys.stderr)

    print(f"Downloading {URL} ({LICENSE}) ...")
    req = urllib.request.Request(URL, headers={"User-Agent": "paper-annotated-html-eval/1.0"})
    data = None
    last_err: Exception | None = None
    for attempt in range(1, 4):
        try:
            data = urllib.request.urlopen(req, timeout=60).read()
            break
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last_err = e
            if attempt < 3:
                time.sleep(2)
    if data is None:
        print(f"ERROR download failed after 3 attempts: {last_err}", file=sys.stderr)
        return 1
    actual = sha256_bytes(data)
    if actual != EXPECTED_SHA256:
        print(f"ERROR checksum mismatch:\n  expected: {EXPECTED_SHA256}\n  actual:   {actual}", file=sys.stderr)
        return 1
    out.write_bytes(data)
    print(f"OK: wrote {out} ({len(data) // 1024} KB)  sha256={actual}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
