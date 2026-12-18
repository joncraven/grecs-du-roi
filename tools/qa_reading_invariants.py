#!/usr/bin/env python3
"""Assert the Rebuild Charter flagship invariants on the *on-disk* reading page.

Headless, no Playwright, no live deploy. This is the gate that can run after
every single-feature commit on a feature branch.

v1-published references (audit t_817526ff / rollback t_70dcd27f):
  HTML  cfe2d4a / blob 170db827 / 15185 B / sha256 f28fc2ad5967…
  woff2 7a6c431 / blob c448c26f / 38172 B / sha256 4369ee291de9…

This script does not require the HTML sha256 to stay at v1 (the rebuild is
allowed to restore L5 text-integrity fixes). It *does* require the cursive
woff2 to remain the v1-published face, and the HTML to stay a folio: no lab
chrome, under the flagship byte budget, polytonic copy without PUA.
"""
from __future__ import annotations

import hashlib
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo_paths import PAGE, CURSIVE_WOFF2, ROOT  # noqa: E402

FLAGSHIP_MAX_BYTES = 24_000
LAB_TOKENS = ("data-wkey", "scan-pane", "review-marks", "estienne-compare")
V1_CURSIVE_SHA256_16 = "4369ee291de96580"
V1_CURSIVE_SIZE = 38172
V1_HTML_SIZE = 15185
# P6b (t_a0cc572f) flagship swap: the reading face is the GrecsDuRoi revival.
REVIVAL_WOFF2 = ROOT / "src" / "fonts" / "grecs-du-roi.woff2"


def fail(msg: str, fails: list[str]) -> None:
    fails.append(msg)


def main() -> int:
    fails: list[str] = []
    if not PAGE.is_file():
        print(f"FAIL page missing: {PAGE}", file=sys.stderr)
        return 1
    html = PAGE.read_bytes()
    text = html.decode("utf-8")
    print(f"page: {PAGE}")
    print(f"html bytes: {len(html)} (v1-published {V1_HTML_SIZE})")
    print(f"html sha256: {hashlib.sha256(html).hexdigest()}")

    if len(html) > FLAGSHIP_MAX_BYTES:
        fail(f"HTML {len(html)} B exceeds flagship budget {FLAGSHIP_MAX_BYTES}", fails)
    if len(html) < 10_000:
        fail(f"HTML {len(html)} B is too small to be the folio", fails)
    for tok in LAB_TOKENS:
        n = text.count(tok)
        if n:
            fail(f"lab token {tok!r} appears {n} time(s)", fails)
        else:
            print(f"ok no {tok}")

    if "font-weight: 700" in text and ".title" in text:
        # title must not fake-bold; drop-cap 700 is still present in v1 CSS
        title_chunk = text.split(".title {", 1)[-1].split("}", 1)[0]
        if "font-weight: 700" in title_chunk or "font-weight:700" in title_chunk:
            fail("title still declares font-weight 700 (fake-bold trap a76c94c)", fails)
        else:
            print("ok title is not font-weight 700")
    if "ΕΥ ΑΓΓΕΛΙΟΝ" in text:
        fail("title still splits ΕΥ ΑΓΓΕΛΙΟΝ (a76c94c contiguous form required)", fails)
    else:
        print("ok title contiguous ΕΥΑΓΓΕΛΙΟΝ")

    pua = [c for c in text if 0xE000 <= ord(c) <= 0xF8FF or 0xF0000 <= ord(c)]
    if pua:
        fail(f"{len(pua)} PUA codepoints in HTML", fails)
    else:
        print("ok 0 PUA")
    # NFD-aware: the page ships decomposed text (P6b) — compare normalized.
    if unicodedata.normalize("NFC", unicodedata.normalize("NFD", text)).find("ἦν ὁ λόγος") < 0 \
       and "ἦν ὁ λόγος" not in text:
        fail("John 1:1 core phrase missing", fails)
    else:
        print("ok John 1:1 present")

    if "Reading page" not in text:
        fail("honest 'Reading page' label missing", fails)
    else:
        print("ok Reading page label")
    if ">grecs du roi<" in text.lower():
        fail("radio still claims 'grecs du roi' (charter P7 honesty)", fails)
    else:
        print("ok typeface not claimed as grecs du roi facsimile")

    nfd = unicodedata.normalize("NFD", text)
    if "\u03a5\u0304" not in nfd:
        fail("decomposed nomina Υ+U+0304 missing (fb0a4e4)", fails)
    else:
        print("ok decomposed nomina Υ+U+0304")
    if "\u1fe9" in text:
        fail("precomposed U+1FE9 (Ῡ) present — NFC collapse trap", fails)
    else:
        print("ok no U+1FE9 NFC collapse")

    if not CURSIVE_WOFF2.is_file():
        fail(f"cursive woff2 missing: {CURSIVE_WOFF2}", fails)
    else:
        blob = CURSIVE_WOFF2.read_bytes()
        digest = hashlib.sha256(blob).hexdigest()
        print(f"cursive woff2 bytes: {len(blob)} sha256 {digest}")
        if len(blob) != V1_CURSIVE_SIZE:
            fail(f"cursive woff2 size {len(blob)} != v1-published {V1_CURSIVE_SIZE}", fails)
        if not digest.startswith(V1_CURSIVE_SHA256_16):
            fail(
                f"cursive woff2 sha256 {digest[:16]} != v1-published {V1_CURSIVE_SHA256_16}",
                fails,
            )
        else:
            print("ok cursive woff2 is v1-published face (specimen page)")

    # P6b flagship swap: the @font-face must point at the revival woff2 and
    # its ?v= cache-bust token must PAIR to that file's content sha256
    # (rebuild lesson P5.8: stable URL + changed bytes = stale cache).
    if not REVIVAL_WOFF2.is_file():
        fail(f"revival woff2 missing: {REVIVAL_WOFF2}", fails)
    else:
        rv_bytes = REVIVAL_WOFF2.read_bytes()
        rv_sha = hashlib.sha256(rv_bytes).hexdigest()
        print(f"revival woff2 bytes: {len(rv_bytes)} sha256 {rv_sha}")
        url = f'fonts/grecs-du-roi.woff2?v={rv_sha[:12]}'
        if url not in text:
            fail(f"@font-face src not paired to revival sha — expected {url!r} "
                 "(run tools/build_estienne_page.py after any font rebuild)", fails)
        else:
            print("ok flagship @font-face = grecs-du-roi.woff2, cache-bust paired")
        if '"GrecsDuRoi", "Cardo Polytonic"' not in text:
            fail("body font stack does not lead with the GrecsDuRoi revival", fails)
        else:
            print("ok body stack leads with GrecsDuRoi")

    print(f"repo root: {ROOT}")
    if fails:
        print("FAIL")
        for f in fails:
            print(" -", f)
        return 1
    print("PASS reading-page invariants")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
