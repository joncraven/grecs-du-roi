#!/usr/bin/env python3
"""P3a (t_52781ca4): draw the pilot master `alpha` from the 8 approved
exemplars into revival/ufo/GrecsDuRoi.ufo — the canonical cubic outline of
the punch (plan §4), not one paper stain.

Method (exemplar-averaged "digital punch"):
  1. Per exemplar: the letter body = largest connected component of the crop
     (vision-QC'd isolated punch), plus tail fragments: any ink component
     that starts at/below the estimated baseline and overlaps the body's x
     band (the alpha's descending tail can break off at binarization). Marks
     (above x-height) and the following hyphen (right of body) are excluded.
  2. Canonical frame: scale every body so body-top..baseline == frozen
     xHeight; align baselines to one row, body-left edges to their median.
  3. Ink vote = mean of the aligned binary bodies; ink where vote >= 0.5.
     Impression noise (ink spread, wear, broken strokes present in < half
     the impressions) is averaged out; the surviving shape is the punch.
     The vote raster is archived as evidence.
  4. potrace the consensus at 8x (alphamax default, turdsize scaled), convert
     to upm y-up, normalize winding (outer CCW / holes CW), rebuild as cubic
     contours. Advance = ink width + 2 x sidebearingMedian (METRICS).
  5. Write glyph `alpha` (unicode U+03B1) into the UFO.

Review loop (objective): run tools/revival_specimen.py alpha afterwards and
inspect overlay.png / specimen.png against the exemplars.

Idempotent: reruns replace the alpha glyph deterministically.
Usage: python3 tools/revival_trace_alpha.py [--dry]
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
import potrace
import ufoLib2

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo_paths import EVIDENCE, ROOT  # noqa: E402
import revival_specimen as rs  # noqa: E402

UFO_PATH = ROOT / "revival/ufo/GrecsDuRoi.ufo"
GNAME = "alpha"
UNICODE = 0x03B1
VOTE_BODY_H = 640          # canonical body height in raster px
MAJORITY = 0.5
TRACE_UP = 8               # potrace supersampling
TURD_PX = 3                # island filter at VOTE_BODY_H scale


def traceable_body(png_path):
    """Body mask (largest CC) extended with below-baseline tail fragments."""
    im = cv2.imread(str(png_path), cv2.IMREAD_GRAYSCALE)
    ink = (im < 128).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink, 8)
    if n < 2:
        raise SystemExit(f"no ink in {png_path}")
    order = sorted(range(1, n), key=lambda i: -st[i, 4])
    bi = order[0]
    x, y, w, h = st[bi, 0], st[bi, 1], st[bi, 2], st[bi, 3]
    body = (lab == bi)
    base = rs.body_baseline(body[0:h + 8 if h + 8 < lab.shape[0] else h, :][
        0:0] if False else body)
    # baseline on full-crop body mask
    base = rs.body_baseline(body)
    keep = body.copy()
    for i in order[1:]:
        cx0, cy0, cw, ch, area = st[i]
        if area < 6:
            continue
        # tail fragment: starts no higher than baseline-2, sinks below base+2,
        # x-range overlaps body band
        if cy0 >= base - 2 and cy0 + ch > base + 2 \
                and cx0 < x + w + 2 and cx0 + cw > x - 2:
            keep |= (lab == i)
    return keep


def canonical_vote(gname=GNAME):
    bodies = []
    meta = []
    for p in sorted((ROOT / "revival/exemplars" / gname).glob("*.png")):
        keep = traceable_body(p)
        base = rs.body_baseline(keep)
        top = rs.body_top(keep)
        body_h = max(1, base - top)
        s = VOTE_BODY_H / body_h
        big = cv2.resize((keep * 255).astype(np.uint8),
                         (max(1, round(keep.shape[1] * s)),
                          max(1, round(keep.shape[0] * s))),
                         interpolation=cv2.INTER_AREA) > 127
        bodies.append((big, base * s, top * s))
        meta.append(p.name)
    lefts = sorted(int(np.where(b.any(axis=0))[0][0]) for b, _, _ in
                   [(b, 0, 0) for b, _, _ in bodies])
    left_med = np.median([int(np.where(b.any(axis=0))[0][0]) for b, _, _ in bodies])
    base_med = np.median([bb for _, bb, _ in bodies])
    w = int(max(b.shape[1] for b, _, _ in bodies) + 160)
    h = 2 * VOTE_BODY_H + 400
    base_row = 200 + VOTE_BODY_H
    acc = np.zeros((h, w), np.float32)
    for big, bb, tb in bodies:
        dx = int(round(left_med - int(np.where(big.any(axis=0))[0][0])))
        dy = int(round(base_row - bb))
        # explicit overlap-rect paste (no slice edge cases)
        xs0, ys0 = max(0, dx), max(0, dy)
        xs1, ys1 = min(w, dx + big.shape[1]), min(h, dy + big.shape[0])
        if xs1 > xs0 and ys1 > ys0:
            src = big[ys0 - dy:ys1 - dy, xs0 - dx:xs1 - dx]
            acc[ys0:ys1, xs0:xs1] += src
    vote = acc / len(bodies)
    return vote, base_row


def potrace_vote(vote, base_row):
    # potrace foreground is BLACK; the vote image must be ink=black
    binimg = ((vote < MAJORITY) * 255).astype(np.uint8)
    big = cv2.resize(binimg, (binimg.shape[1] * TRACE_UP,
                              binimg.shape[0] * TRACE_UP),
                     interpolation=cv2.INTER_NEAREST)
    bpm = potrace.Bitmap(big)
    path = bpm.trace(turdsize=TURD_PX * TRACE_UP,
                     turnpolicy=potrace.POTRACE_TURNPOLICY_BLACK,
                     alphamax=1.0, opticurve=1, opttolerance=0.2)
    contours = []
    for curve in path:
        # start point = end of last segment; coords are in TRACE_UP space
        start = curve[-1].end_point
        pts = [(start.x / TRACE_UP, start.y / TRACE_UP)]
        for seg in curve:
            e = (seg.end_point.x / TRACE_UP, seg.end_point.y / TRACE_UP)
            if hasattr(seg, "c1"):  # BezierSegment
                pts.append(("C", (seg.c1.x / TRACE_UP, seg.c1.y / TRACE_UP),
                            (seg.c2.x / TRACE_UP, seg.c2.y / TRACE_UP), e))
            else:                    # CornerSegment = straight
                pts.append(("L", e))
        contours.append(pts)
    return contours


def signed_area(pts):
    a = 0.0
    prev = pts[0][0] if not isinstance(pts[0][0], tuple) else None
    # raster coords via flattened polygon
    return None


def poly_of(pts, scale=1.0):
    """Raster pts -> polygon sample list (cubics flattened for area test)."""
    out = []
    cur = pts[0]
    out.append(cur)
    for seg in pts[1:]:
        if seg[0] == "L":
            out.append(seg[1])
        else:
            _, c1, c2, e = seg
            p0 = out[-1]
            for i in range(1, 13):
                t = i / 12
                mt = 1 - t
                out.append((mt**3*p0[0] + 3*mt*mt*t*c1[0] + 3*mt*t*t*c2[0] + t**3*e[0],
                            mt**3*p0[1] + 3*mt*mt*t*c1[1] + 3*mt*t*t*c2[1] + t**3*e[1]))
    return np.array(out)


def area(pts):
    p = poly_of(pts)
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def upm_contours(contours_raster, scale, base_row):
    """Raster contours (y-down, left=0) -> y-up upm tuples
    (start_pt, [segs]) with TrueType winding: outer CCW, hole CW."""
    minx = min(p[0] for pts in contours_raster for p in
               ([pts[0]] + [s[-1] if s[0] == "L" else s[-1] for s in pts[1:]]))

    def conv_pt(p):
        return ((p[0] - minx) * scale, (base_row - p[1]) * scale)

    def convert(c):
        start = conv_pt(c[0])
        segs = []
        for s in c[1:]:
            if s[0] == "L":
                segs.append(("L", conv_pt(s[1])))
            else:
                _, c1, c2, e = s
                segs.append(("C", conv_pt(c1), conv_pt(c2), conv_pt(e)))
        return start, segs

    def poly_up(c):
        st, segs = convert(c)
        pts = [st]
        for s in segs:
            if s[0] == "L":
                pts.append(s[1])
            else:
                _, c1, c2, e = s
                p0 = pts[-1]
                for i in range(1, 13):
                    t = i / 12
                    mt = 1 - t
                    pts.append((mt**3*p0[0] + 3*mt*mt*t*c1[0] + 3*mt*t*t*c2[0] + t**3*e[0],
                                mt**3*p0[1] + 3*mt*mt*t*c1[1] + 3*mt*t*t*c2[1] + t**3*e[1]))
        return np.array(pts)

    def area_up(c):
        p = poly_up(c)
        return 0.5 * float(np.sum(p[:, 0] * np.roll(p[:, 1], -1)
                                  - np.roll(p[:, 0], -1) * p[:, 1]))

    reps = [poly_up(c)[len(poly_up(c)) // 3] for c in contours_raster]

    def is_hole(idx):
        r = reps[idx]
        for j, c in enumerate(contours_raster):
            if j == idx:
                continue
            p = poly_up(c).astype(np.float32).reshape(-1, 1, 2)
            if cv2.pointPolygonTest(p, (float(r[0]), float(r[1])), False) > 0:
                return True
        return False

    out = []
    for i, c in enumerate(contours_raster):
        a = area_up(c)
        if abs(a) < 100:
            continue
        want = 1 if not is_hole(i) else -1   # outer CCW(+), hole CW(-)
        if (a > 0) != (want > 0):
            c = reverse_raster(c)
        out.append(convert(c))
    return out


def reverse_raster(c):
    """Reverse contour direction preserving cubic segments."""
    segs = c[1:]
    new_start = segs[-1][-1]  # end point of last segment
    out = [tuple(new_start)]
    # walk segments backwards: for seg (kind, c1, c2, end) traversed
    # prev->end, reversed traversal goes end->prev with controls swapped.
    ends = [c[0]] + [s[-1] for s in segs]
    for i in range(len(segs) - 1, -1, -1):
        s = segs[i]
        start = ends[i]
        if s[0] == "L":
            out.append(("L", tuple(start)))
        else:
            _, c1, c2, _e = s
            out.append(("C", tuple(c2), tuple(c1), tuple(start)))
    return out


def main():
    dry = "--dry" in sys.argv
    upm = rs.load_metrics()
    vote, base_row = canonical_vote()
    scale = upm["xHeight"] / VOTE_BODY_H   # vote px -> upm
    ev = EVIDENCE / "revival" / GNAME
    ev.mkdir(parents=True, exist_ok=True)
    crop = slice(base_row - 30, base_row + int(VOTE_BODY_H * 1.6))
    cv2.imwrite(str(ev / "consensus_vote.png"),
                (255 - 255 * np.clip(vote[crop], 0, 1)).astype(np.uint8))
    contours_r = potrace_vote(vote, base_row)
    big_enough = [c for c in contours_r if abs(area(c)) >= (TURD_PX * 2) ** 2]
    upm_c = upm_contours(big_enough, scale, base_row)
    xs = [p[0] for c in upm_c for p in ([c[0]] + [s[-1] for s in c[1]])]
    ink_w = max(xs) - min(xs)
    sb = upm["sidebearingMedian"]
    advance = round(ink_w + 2 * sb)
    print(f"{GNAME}: contours {len(upm_c)}, ink width {ink_w:.0f}, "
          f"advance {advance}, sidebearings {sb}")
    if dry:
        return
    font = ufoLib2.Font.open(str(UFO_PATH))
    g = font.newGlyph(GNAME) if GNAME not in font else font[GNAME]
    g.clear()
    g.unicode = UNICODE
    g.width = advance
    pen = g.getPen()
    ox = sb - min(xs)  # left sidebearing = sb exactly
    for start, segs in upm_c:
        pen.moveTo((start[0] + ox, start[1]))
        for s in segs:
            if s[0] == "L":
                pen.lineTo((s[1][0] + ox, s[1][1]))
            else:
                _, c1, c2, e = s
                pen.curveTo((c1[0] + ox, c1[1]), (c2[0] + ox, c2[1]),
                            (e[0] + ox, e[1]))
        pen.closePath()
    font.save(str(UFO_PATH), overwrite=True)
    print("saved", UFO_PATH)


if __name__ == "__main__":
    main()
