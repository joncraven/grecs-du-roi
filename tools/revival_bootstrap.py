#!/usr/bin/env python3
"""P3a: create the empty revival/ufo/GrecsDuRoi.ufo skeleton.

New family per charter (not a Gazis fork): empty glyphs except .notdef;
vertical + horizontal metrics frozen from the exemplar corpus per
revival/ufo/METRICS.md (machine values in METRICS.json). Run once; rerunning
overwrites the skeleton (glyphs are added by per-letter cards afterwards).

Usage: python3 tools/revival_bootstrap.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import ufoLib2

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo_paths import ROOT  # noqa: E402

UFO_DIR = ROOT / "revival/ufo"
UFO_PATH = UFO_DIR / "GrecsDuRoi.ufo"
METRICS = json.loads((UFO_DIR / "METRICS.json").read_text())


def main():
    m = METRICS["frozen_upm_1000"]
    font = ufoLib2.Font()
    font.info.familyName = "GrecsDuRoi"
    font.info.styleName = "Regular"
    font.info.unitsPerEm = 1000
    font.info.ascender = m["winAscent"]
    font.info.descender = m["winDescent"]
    font.info.xHeight = m["xHeight"]
    font.info.openTypeHeadCreated = "2026/12/09 00:00:00"
    font.info.openTypeHheaAscender = m["hheaAscender"]
    font.info.openTypeHheaDescender = m["hheaDescender"]
    font.info.openTypeHheaLineGap = m["lineGap"]
    font.info.openTypeOS2TypoAscender = m["hheaAscender"]
    font.info.openTypeOS2TypoDescender = m["hheaDescender"]
    font.info.openTypeOS2TypoLineGap = m["lineGap"]
    font.info.openTypeOS2WinAscent = m["winAscent"]
    font.info.openTypeOS2WinDescent = -m["winDescent"]
    # font.lib carries the corpus metrics for later cards
    for k in ("ascenderMinuscule", "ascenderZoneP90", "descenderTypical",
              "descenderDeepP90", "markBottom", "markTopP90",
              "sidebearingMedian"):
        font.lib[f"com.grecsduroi.{k}"] = m[k]
    nd = font.newGlyph(".notdef")
    nd.width = 600
    pen = nd.getPen()
    pen.moveTo((80, 0))
    pen.lineTo((520, 0))
    pen.lineTo((520, m["xHeight"]))
    pen.lineTo((80, m["xHeight"]))
    pen.closePath()
    UFO_DIR.mkdir(parents=True, exist_ok=True)
    if UFO_PATH.exists():
        import shutil
        shutil.rmtree(UFO_PATH)
    font.save(str(UFO_PATH))
    print(f"wrote {UFO_PATH}")
    # verify round-trip
    f2 = ufoLib2.Font.open(str(UFO_PATH))
    assert f2.info.familyName == "GrecsDuRoi"
    assert f2.info.unitsPerEm == 1000
    print("round-trip ok:", f2.info.familyName, f2.info.unitsPerEm,
          "glyphs:", [g.name for g in f2])


if __name__ == "__main__":
    main()
