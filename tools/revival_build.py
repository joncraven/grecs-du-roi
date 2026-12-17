#!/usr/bin/env python3
"""P3c: compile revival/ufo/GrecsDuRoi.ufo -> src/fonts/grecs-du-roi.otf.

Upright, single weight, no GSUB/GPOS (P4/P5 own features). Does not
touch the flagship HTML or the v1 Gazis cursive woff2.

Usage:
    python3 tools/revival_build.py
    python3 tools/revival_build.py --check   # require existing OTF + john1 letters
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import ufoLib2
from fontTools.ttLib import TTFont
from ufo2ft import compileOTF

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo_paths import ROOT  # noqa: E402

UFO = ROOT / "revival/ufo/GrecsDuRoi.ufo"
OTF = ROOT / "src/fonts/grecs-du-roi.otf"
INV = ROOT / "revival/inventory/john1.json"
COPYRIGHT = (
    "Copyright (c) 2026, Jonathan Craven (https://craven.fr), "
    "with Reserved Font Name GrecsDuRoi."
)


def letter_slots() -> list[str]:
    inv = json.loads(INV.read_text(encoding="utf-8"))
    return [s["gname"] for s in inv["slots"] if s["role"] == "letter"]


def stamp_names(font: ufoLib2.Font) -> None:
    font.info.familyName = "GrecsDuRoi"
    font.info.styleName = "Regular"
    font.info.copyright = COPYRIGHT
    font.info.trademark = "GrecsDuRoi is a Reserved Font Name."
    font.info.openTypeNameManufacturer = "Jonathan Craven"
    font.info.openTypeNameDesigner = "Jonathan Craven"
    font.info.openTypeNameLicenseURL = "https://scripts.sil.org/OFL"
    font.info.openTypeNameLicense = (
        "This Font Software is licensed under the SIL Open Font License, "
        "Version 1.1. This license is available with a FAQ at: "
        "https://scripts.sil.org/OFL"
    )
    font.info.openTypeNameDescription = (
        "Exemplar-averaged revival of Claude Garamond's Grecs du roi "
        "from Estienne 1550 metal impressions. Not a GFS Gazis derivative."
    )
    font.info.openTypeNameUniqueID = "Jonathan Craven:GrecsDuRoi Regular:0.001"
    font.info.openTypeNameVersion = "Version 0.001"
    font.info.versionMajor = 0
    font.info.versionMinor = 1
    # P3c: no features yet
    font.features.text = ""


def compile_otf() -> Path:
    font = ufoLib2.Font.open(str(UFO))
    stamp_names(font)
    otf = compileOTF(
        font,
        optimizeCFF=False,
        useProductionNames=False,
        featureWriters=[],
        inplace=False,
    )
    OTF.parent.mkdir(parents=True, exist_ok=True)
    otf.save(str(OTF))
    return OTF


def otf_glyph_names(path: Path) -> list[str]:
    tt = TTFont(str(path))
    names = list(tt.getGlyphOrder())
    tt.close()
    return names


def check(path: Path) -> int:
    if not path.is_file():
        print(f"FAIL: missing {path}", file=sys.stderr)
        return 1
    names = set(otf_glyph_names(path))
    letters = letter_slots()
    missing = [g for g in letters if g not in names]
    print(f"otf: {path} ({path.stat().st_size} bytes)")
    print(f"glyphs: {len(names)}  john1 letters: {len(letters)}")
    if missing:
        print("FAIL: john1 letters missing from OTF:", missing, file=sys.stderr)
        return 1
    print("OK: every john1 letter slot is in the OTF")
    for g in letters:
        print(f"  {g}")
    # tables (acceptance mentions ttx -l)
    tt = TTFont(str(path))
    print("tables:", " ".join(tt.keys()))
    if "GSUB" in tt or "GPOS" in tt:
        print("FAIL: P3c OTF must have no GSUB/GPOS yet", file=sys.stderr)
        return 1
    print("OK: no GSUB/GPOS")
    tt.close()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.check:
        return check(OTF)
    dest = compile_otf()
    print(f"wrote {dest} ({dest.stat().st_size} bytes)")
    return check(dest)


if __name__ == "__main__":
    raise SystemExit(main())
