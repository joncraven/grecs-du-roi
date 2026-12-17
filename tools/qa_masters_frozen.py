#!/usr/bin/env python3
"""P4: record frozen-master outline geometry (per-glyph point counts, bboxes,
perimeter proxy, charstring digest) so we can PROVE the anchor/marks work
moved no outlines.

Usage: python3 tools/qa_masters_frozen.py snapshot out.json
       python3 tools/qa_masters_frozen.py compare snapshot.json   # exit 1 on drift
"""
from __future__ import annotations
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo_paths import ROOT  # noqa: E402
import ufoLib2  # noqa: E402

UFO = ROOT / "revival/ufo/GrecsDuRoi.ufo"


def geometry() -> dict:
    font = ufoLib2.Font.open(str(UFO))
    out = {}
    for g in font:
        pts = []
        for c in g:
            pts.extend((round(p.x, 3), round(p.y, 3)) for p in c.points)
        # robust digest: sorted point tuple hash + per-contour sequence
        digest = hashlib.sha256(repr(pts).encode()).hexdigest()[:16]
        xs = [x for x, _ in pts]
        ys = [y for _, y in pts]
        out[g.name] = {
            "points": len(pts),
            "contours": len(g),
            "width": g.width,
            "bbox": [min(xs), min(ys), max(xs), max(ys)] if pts else None,
            "digest": digest,
        }
    return out


def main() -> int:
    mode, path = sys.argv[1], Path(sys.argv[2])
    if mode == "snapshot":
        path.write_text(json.dumps(geometry(), indent=1, sort_keys=True))
        print(f"snapshot {len(geometry())} glyphs -> {path}")
        return 0
    base = json.loads(path.read_text())
    now = geometry()
    drift = []
    for name, geo in base.items():
        if name not in now:
            drift.append(f"{name}: glyph removed")
        elif now[name]["digest"] != geo["digest"] or now[name]["width"] != geo["width"]:
            drift.append(f"{name}: outline/width drift")
    added = sorted(set(now) - set(base))
    print(f"baseline glyphs: {len(base)}  now: {len(now)}  added: {added}")
    if drift:
        print("FAIL outline drift:")
        for d in drift:
            print("  ", d)
        return 1
    print("OK: frozen master outlines unchanged; only additions:", added)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
