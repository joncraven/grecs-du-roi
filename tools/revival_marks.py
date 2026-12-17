#!/usr/bin/env python3
"""P4: add the 8 inventoried mark glyphs + GPOS anchors to the frozen masters.

- Draws simple period-styled mark glyphs (oxia, varia, perispomeni, psili,
  dasia, iota.sub, dialytika, macron.overline). NO PUA: they map via the
  inventory unicodes (combining marks), which is all P4 acceptance requires.
- Adds anchors top/bottom/iota_sub to every base glyph WITHOUT touching any
  outline or width (asserted with qa_masters_frozen).

Usage: python3 tools/revival_marks.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo_paths import ROOT  # noqa: E402
import ufoLib2  # noqa: E402
from ufoLib2.objects import Anchor, Glyph  # noqa: E402

UFO = ROOT / "revival/ufo/GrecsDuRoi.ufo"
INV = ROOT / "revival/inventory/john1.json"

UPM = 1000
XHEIGHT = 286  # from fontinfo

# the 8 inventoried mark slots, in inventory order
MARK_GNAMES = [
    "oxia", "varia", "perispomeni", "psili", "dasia",
    "iota.sub", "dialytika", "macron.overline",
]

# mark contour y-extents (x_min, x_max, y_min, y_max) filled at draw time
MARK_EXTENT = {}


def draw_marks(font: ufoLib2.Font) -> None:
    """(Re)draw the mark glyphs with simple calligraphic period-style shapes."""

    def pen(g):
        return g.getPen()

    def acute(g):
        p = pen(g)
        p.moveTo((30, 388)); p.lineTo((108, 520)); p.lineTo((128, 512))
        p.lineTo((52, 380)); p.closePath()

    def grave(g):
        p = pen(g)
        p.moveTo((48, 512)); p.lineTo((68, 520)); p.lineTo((146, 388))
        p.lineTo((122, 380)); p.closePath()

    def circumflex(g):
        p = pen(g)
        p.moveTo((10, 402)); p.lineTo((68, 478)); p.lineTo((76, 478))
        p.lineTo((150, 402)); p.lineTo((140, 390)); p.lineTo((74, 452))
        p.lineTo((20, 392)); p.closePath()

    def rough(g):
        p = pen(g)
        p.moveTo((28, 400)); p.lineTo((48, 392))
        p.curveTo((66, 428), (88, 448), (112, 452))
        p.lineTo((112, 470))
        p.curveTo((80, 468), (50, 448), (28, 418))
        p.closePath()

    def smooth(g):
        p = pen(g)
        p.moveTo((112, 400)); p.lineTo((92, 392))
        p.curveTo((74, 428), (52, 448), (28, 452))
        p.lineTo((28, 470))
        p.curveTo((60, 468), (90, 448), (112, 418))
        p.closePath()

    def diaeresis(g):
        p = pen(g)
        for cx in (40, 120):
            p.moveTo((cx - 16, 430))
            p.curveTo((cx - 16, 404), (cx + 16, 404), (cx + 16, 430))
            p.curveTo((cx + 16, 456), (cx - 16, 456), (cx - 16, 430))
            p.closePath()

    def macron(g):
        p = pen(g)
        p.moveTo((10, 448)); p.lineTo((150, 448)); p.lineTo((150, 470))
        p.lineTo((10, 470)); p.closePath()

    def iota_sub(g):
        p = pen(g)
        p.moveTo((52, -172)); p.lineTo((72, -172)); p.lineTo((72, -70))
        p.lineTo((52, -70)); p.closePath()

    drawings = {
        "oxia": acute,
        "varia": grave,
        "perispomeni": circumflex,
        "psili": smooth,
        "dasia": rough,
        "dialytika": diaeresis,
        "macron.overline": macron,
        "iota.sub": iota_sub,
    }
    import json

    inv = json.loads(INV.read_text(encoding="utf-8"))
    uni = {
        s["gname"]: s["unicode"]
        for s in inv["slots"]
        if s.get("role") == "mark"
    }
    for gname, draw in drawings.items():
        if gname in font:
            del font[gname]
        g = Glyph(gname)
        g.width = 0
        draw(g)
        cps = uni.get(gname, [])
        if cps:
            g.unicodes = [ord(c) for c in cps]
        if gname == "psili":
            # same punch serves as koronis U+1FBD (inventory note)
            if 0x1FBD not in g.unicodes:
                g.unicodes = list(g.unicodes) + [0x1FBD]
        for aname, (ax, ay) in MARK_ANCHORS[gname].items():
            g.appendAnchor(Anchor(name=aname, x=ax, y=ay))
        font.addGlyph(g)
        pts = [(p.x, p.y) for c in g for p in c.points]
        ys = [y for _, y in pts]
        xs = [x for x, _ in pts]
        MARK_EXTENT[gname] = (min(xs), max(xs), min(ys), max(ys))


# Anchors on the mark glyphs themselves.  `foot` is the alignment point used
# when the mark attaches to a base `top` anchor; `top2` is where a tone mark
# stacks on top of this mark (mark-to-mark).  Tuned for the drawn shapes:
# tone feet at y=380, breath tops ~470, macron bar 448-470, iota.sub -172..-70.
MARK_ANCHORS = {
    "oxia": {"foot": (80, 380)},
    "varia": {"foot": (98, 380)},
    "perispomeni": {"foot": (80, 390)},
    "psili": {"foot": (70, 392), "top2": (110, 480)},
    "dasia": {"foot": (70, 392), "top2": (90, 480)},
    "dialytika": {"foot": (80, 404), "top2": (100, 464)},
    "macron.overline": {"foot": (80, 448)},
    "iota.sub": {"foot": (62, -70)},
}


def anchor_xy(g, kind: str) -> tuple[float, float] | None:
    w = g.width
    xs = [p.x for c in g for p in c.points]
    ys = [p.y for c in g for p in c.points]
    if not xs:
        return None
    x_min, x_max, y_max = min(xs), max(xs), max(ys)
    if kind == "top":
        if y_max <= XHEIGHT + 30:
            x = (x_min + x_max) / 2
            y = XHEIGHT + 18
        elif y_max <= 360:
            x = (x_min + x_max) / 2
            y = y_max + 18
        else:
            x = x_max - (x_max - x_min) * 0.28
            y = min(y_max + 16, 620)
        return (round(x, 1), round(y, 1))
    if kind == "bottom":
        return (round((x_min + x_max) / 2, 1), -20)
    if kind == "iota_sub":
        return (round(x_min + (x_max - x_min) * 0.55, 1), -80)
    raise ValueError(kind)


def main() -> int:
    font = ufoLib2.Font.open(str(UFO))
    assert font.info.unitsPerEm == UPM
    draw_marks(font)

    bases = [g.name for g in font if g.name not in MARK_EXTENT and g.name != ".notdef"]
    n = 0
    for g in font:
        if g.name in MARK_EXTENT or g.name == ".notdef":
            continue
        marks = list(g.anchors or [])
        names = {a.name for a in marks}
        for kind in ("top", "bottom", "iota_sub"):
            if kind == "iota_sub" and g.name[:1].isupper():
                continue  # iota adscript space; subscript not attested on caps
            if kind in names:
                continue
            xy = anchor_xy(g, kind)
            if xy is None:
                continue
            marks.append(Anchor(name=kind, x=xy[0], y=xy[1]))
        g.anchors = marks
        n += 1
    font.save(str(UFO), overwrite=True)
    print(f"marks drawn: {len(MARK_EXTENT)}  bases anchored: {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
