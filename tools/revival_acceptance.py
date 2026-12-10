#!/usr/bin/env python3
"""P3a acceptance gate (t_52781ca4). Verifies the card's claims against
artifacts on disk; exit 0 = every check green.

  1. revival/ufo/GrecsDuRoi.ufo parses with ufoLib2; family/upem frozen.
  2. A temp OTF built from the UFO lists `alpha` in its glyph order and
     cmap maps U+03B1 to it (fonttools ttx -l equivalent).
  3. METRICS.md + METRICS.json exist with the frozen mapping.
  4. tools/revival_specimen.py output exists for the drawn pilot glyph(s):
     specimen.png, overlay.png, iou.json (verdict PASS).
  5. Flagship src/estienne-john1.html blob is still 170db827 /
     sha256 f28fc2ad... / 15185 B (git hash-object + sha256).

Usage: python3 tools/revival_acceptance.py
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo_paths import ROOT, SRC  # noqa: E402

FLAGSHIP_BLOB = "170db827"
FLAGSHIP_SHA = "f28fc2ad5967c910"  # prefix per charter
FLAGSHIP_BYTES = 15185

fails = []


def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))
    if not ok:
        fails.append(name)


def main():
    import ufoLib2
    ufo = ROOT / "revival/ufo/GrecsDuRoi.ufo"
    font = ufoLib2.Font.open(str(ufo))
    check("ufo parses (ufoLib2)", True, str(ufo))
    drawn = [g.name for g in font if len(g.contours) > 0 and g.name != ".notdef"]
    check("family GrecsDuRoi / upem 1000",
          font.info.familyName == "GrecsDuRoi" and font.info.unitsPerEm == 1000,
          f"drawn: {drawn}")

    from ufo2ft import compileOTF
    otf = compileOTF(font, optimizeCFF=False, useProductionNames=False)
    with tempfile.NamedTemporaryFile(suffix=".otf", delete=False) as tf:
        otf.save(tf.name)
        from fontTools.ttLib import TTFont
        t = TTFont(tf.name)
        order = t.getGlyphOrder()
    check("built OTF glyph list contains alpha", "alpha" in order,
          f"{len(order)} glyphs")
    check("cmap U+03B1 -> alpha", t.getBestCmap().get(0x03B1) == "alpha")

    m = ROOT / "revival/ufo/METRICS.md"
    mj = ROOT / "revival/ufo/METRICS.json"
    check("METRICS.md present", m.exists() and "unitsPerEm" in m.read_text())
    check("METRICS.json frozen", mj.exists()
          and "frozen_upm_1000" in json.loads(mj.read_text()))

    for g in drawn:
        d = ROOT / "qa-evidence/revival" / g
        ok = all((d / f).exists() for f in ("specimen.png", "overlay.png",
                                            "iou.json"))
        verdict = None
        if (d / "iou.json").exists():
            verdict = json.loads((d / "iou.json").read_text()).get("verdict")
        check(f"evidence for {g}", ok and verdict == "PASS",
              f"verdict={verdict}")

    page = SRC / "estienne-john1.html"
    blob = subprocess.run(["git", "-C", str(ROOT), "hash-object", str(page)],
                          capture_output=True, text=True).stdout.strip()
    data = page.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    check("flagship blob 170db827", blob.startswith(FLAGSHIP_BLOB), blob[:10])
    check("flagship sha256 f28fc2ad…", sha.startswith(FLAGSHIP_SHA), sha[:16])
    check("flagship 15185 B", len(data) == FLAGSHIP_BYTES, str(len(data)))

    print("ALL GREEN" if not fails else f"FAILURES: {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
