#!/usr/bin/env python3
"""P3a (t_52781ca4): per-letter specimen/QA harness for the GrecsDuRoi revival.

Given a glyph name, builds a temporary OTF from revival/ufo/GrecsDuRoi.ufo,
renders the glyph outline at the frozen em scale next to its >=5 approved
exemplar PNGs (revival/exemplars/<gname>/*.png) — all baseline- and
x-height-aligned — and archives the evidence as

    qa-evidence/revival/<gname>/specimen.png   (grayscale composite)
    qa-evidence/revival/<gname>/overlay.png    (master outline over the first
                                                exemplar, red contour)

Alignment rule: every tile is scaled so the LETTER BODY (largest connected
component of the crop = the vision-QC'd punch impression) measures exactly
METRICS.frozen_upm_1000.xHeight in px between its estimated baseline and the
top of the body, and the shared baseline sits on one horizontal rule. Drift
of any tile off the two rules is visible at a glance; the overlay tile is the
objective shape check (plan §4 step 3).

This is the standing evidence artifact for every letter card (P3b/P3c/P5):
run it after each letter commit.

Usage:
    python3 tools/revival_specimen.py alpha [more glyphs...]
    python3 tools/revival_specimen.py --all-drawn
Exit 0 and the specimen paths on success; non-zero with a message if the
glyph is missing, has no contours, or has < 5 exemplars.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo_paths import EVIDENCE, ROOT  # noqa: E402

UFO = ROOT / "revival/ufo/GrecsDuRoi.ufo"
EXEMPLARS = ROOT / "revival/exemplars"
METRICS_PATH = ROOT / "revival/ufo/METRICS.json"
PX_PER_UPM = 0.2           # display scale: 1000 upm = 200 px
BASE_RULE = 40             # grayscale level of the baseline rule
XH_RULE = 120              # grayscale level of the x-height rule
OVERLAY_COLOR = (0, 0, 200)  # BGR red for the master contour


def load_metrics():
    return json.loads(METRICS_PATH.read_text())["frozen_upm_1000"]


def build_tmp_font():
    import ufoLib2
    from ufo2ft import compileOTF
    font = ufoLib2.Font.open(str(UFO))
    return compileOTF(font, optimizeCFF=False, useProductionNames=False)


def glyph_polys(otf, gname):
    from fontTools.pens.recordingPen import RecordingPen
    gs = otf.getGlyphSet()
    if gname not in gs:
        raise SystemExit(f"glyph {gname!r} not in built font")
    pen = RecordingPen()
    gs[gname].draw(pen)
    ops = pen.value
    if not any(op in ("curveTo", "lineTo", "qCurveTo") for op, _ in ops):
        raise SystemExit(f"glyph {gname!r} has no contours (empty master)")
    return flatten(ops)


def flatten(ops, flat=24):
    """RecordingPen ops -> list of closed point polygons (cubics flattened)."""
    polys, cur, prev = [], [], None

    def cubic(p0, p1, p2, p3):
        out = []
        for i in range(1, flat + 1):
            t = i / flat
            mt = 1 - t
            out.append((mt**3*p0[0] + 3*mt*mt*t*p1[0] + 3*mt*t*t*p2[0] + t**3*p3[0],
                        mt**3*p0[1] + 3*mt*mt*t*p1[1] + 3*mt*t*t*p2[1] + t**3*p3[1]))
        return out

    for op, v in ops:
        if op == "moveTo":
            if len(cur) > 2:
                polys.append(cur)
            cur = [v[0]]
            prev = v[0]
        elif op == "lineTo":
            cur.append(v[0])
            prev = v[0]
        elif op == "curveTo":
            cps = [p for p in v if isinstance(p, tuple)]
            if len(cps) == 3:
                cur.extend(cubic(prev, cps[0], cps[1], cps[2]))
            else:
                p0, p2 = prev, cps[-1]
                c1 = (p0[0] + 2*(p2[0]-p0[0])/3, p0[1] + 2*(p2[1]-p0[1])/3)
                c2 = (p2[0] - (p2[0]-p0[0])/3, p2[1] - (p2[1]-p0[1])/3)
                cur.extend(cubic(p0, c1, c2, p2))
            prev = cur[-1]
        elif op in ("closePath", "endPath"):
            if len(cur) > 2:
                polys.append(cur)
            cur = []
    if len(cur) > 2:
        polys.append(cur)
    return polys


def render_master(polys, upm):
    """Fill the master outline (even-odd, holes stay white) on a grayscale
    canvas; return (canvas, baseline_y_px)."""
    asc, desc = upm["winAscent"], upm["winDescent"]  # desc negative
    h = int((asc - desc) * PX_PER_UPM) + 40
    w = int(1000 * PX_PER_UPM) + 120
    base_y = 20 + int(asc * PX_PER_UPM)
    acc = np.zeros((h, w), np.int32)
    for poly in polys:
        arr = np.array([(px * PX_PER_UPM + 60, base_y - py * PX_PER_UPM)
                        for px, py in poly], np.int32)
        one = np.zeros((h, w), np.uint8)
        cv2.fillPoly(one, [arr], 1)
        acc += one
    canvas = np.full((h, w), 255, np.uint8)
    canvas[acc % 2 == 1] = 0
    ink = canvas < 128
    if not ink.any():
        raise SystemExit("master raster empty")
    xs = np.where(ink.any(axis=0))[0]
    return canvas[:, xs[0]:xs[-1] + 1], base_y


def exemplar_body(png_path, bodyfn=None):
    """(crop, body-mask): crop trimmed to the largest connected component of
    the exemplar (the QC'd letter body), mask = that component. With
    bodyfn (P3b fuse-mode letters), the mask is bodyfn(png) and the crop is
    trimmed to that mask instead."""
    im = cv2.imread(str(png_path), cv2.IMREAD_GRAYSCALE)
    if im is None:
        raise SystemExit(f"unreadable exemplar {png_path}")
    if bodyfn is not None:
        m = bodyfn(png_path)
        m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE,
                             np.ones((3, 3), np.uint8)).astype(bool)
        ys, xs = np.where(m)
        x, y = int(xs.min()), int(ys.min())
        w = int(xs.max()) - x + 1
        h = int(ys.max()) - y + 1
        m4 = 4
        a, b = max(0, y-m4), min(im.shape[0], y+h+m4)
        c, d = max(0, x-m4), min(im.shape[1], x+w+m4)
        return im[a:b, c:d], m[a:b, c:d]
    n, lab, st, _ = cv2.connectedComponentsWithStats((im < 128).astype(np.uint8), 8)
    if n < 2:
        raise SystemExit(f"no ink in {png_path}")
    i = 1 + int(np.argmax([st[j, 4] for j in range(1, n)]))
    x, y, w, h = st[i, 0], st[i, 1], st[i, 2], st[i, 3]
    m = 4
    a, b = max(0, y-m), min(im.shape[0], y+h+m)
    c, d = max(0, x-m), min(im.shape[1], x+w+m)
    return im[a:b, c:d], (lab[a:b, c:d] == i)


def body_baseline(mask):
    """Baseline row of the body component: below a descender tail the wide
    ink mass ends at the heel; if no thin tail continues, use ink bottom."""
    rs = mask.sum(axis=1)
    peak = max(1, int(rs.max()))
    strong = np.where(rs >= 0.35 * peak)[0]
    if len(strong) == 0:
        return int(np.where(rs > 0)[0][-1])
    bottom = int(strong[-1])
    tail = rs[bottom + 1:]
    if len(tail) and (tail >= 0.08 * peak).any():
        return bottom + 1  # a tail continues below the heel
    return int(np.where(rs > 0)[0][-1])


def body_top(mask):
    rs = mask.sum(axis=1)
    peak = max(1, int(rs.max()))
    rows = np.where(rs >= 0.06 * peak)[0]
    return int(rows[0]) if len(rows) else 0


def body_left_edge(mask):
    rs_ = mask.sum(axis=0)
    peak = max(1, int(rs_.max()))
    cols = np.where(rs_ >= 0.12 * peak)[0]
    return int(cols[0]) if len(cols) else 0


def body_right_edge(mask):
    rs_ = mask.sum(axis=0)
    peak = max(1, int(rs_.max()))
    cols = np.where(rs_ >= 0.12 * peak)[0]
    return int(cols[-1]) if len(cols) else mask.shape[1] - 1


def anchor_edge(mask, align):
    return body_right_edge(mask) if align == "right" else body_left_edge(mask)


def fit_exemplar(crop, mask, target_xh_px, canvas_h, base_y, fixed_scale=None,
                 baseline=body_baseline, align="left"):
    """Scale the crop so body(top..baseline) == frozen x-height (class A,
    P3a pilot rule) or by a per-LETTER constant physical scale (class B
    tall letters, fixed_scale = target_xh/42 px per ICDAR px so the letter
    keeps its true height against the frozen rules). Returns (tile,
    align_col): align_col = the column in the tile of the body's anchor
    edge (left by default; right for letters with a stable right edge)."""
    base_r = baseline(mask)
    top_r = body_top(mask)
    body_h = max(1, base_r - top_r)
    s = fixed_scale or target_xh_px / body_h
    left = anchor_edge(mask, align)
    big = cv2.resize(crop, (max(1, round(crop.shape[1]*s)),
                            max(1, round(crop.shape[0]*s))),
                     interpolation=cv2.INTER_AREA)
    big = cv2.GaussianBlur(big, (0, 0), 0.8)
    margin = 12
    out = np.full((canvas_h, big.shape[1] + 2*margin), 255, np.uint8)
    y0 = base_y - int(round(base_r * s))
    b = big
    if y0 < 0:
        b = b[-y0:]
        y0 = 0
    if y0 + b.shape[0] > canvas_h:
        b = b[:canvas_h - y0]
    out[y0:y0+b.shape[0], margin:margin+b.shape[1]] = np.minimum(
        out[y0:y0+b.shape[0], margin:margin+b.shape[1]], b)
    return out, margin + int(round(left * s))


def draw_master_contour(img_bgr, polys, dx, dy, scale=None):
    s = (scale or PX_PER_UPM)
    for poly in polys:
        arr = np.array([(px * s + dx, dy - py * s) for px, py in poly], np.int32)
        cv2.polylines(img_bgr, [arr], True, OVERLAY_COLOR, 1)


def master_anchor_col(polys, upm, base_y, align="left"):
    """Column where the master's robust left (or right, align='right') edge
    lands when drawn at dx=0 (flattened polygon, first/last col with >=12 %
    of peak column count)."""
    pts = np.array([p for poly in polys for p in poly])
    lo, hi = pts[:, 0].min(), pts[:, 0].max()
    bins = np.arange(lo, hi + 1)
    cols = np.histogram(pts[:, 0], bins=bins)[0]
    peak = max(1, cols.max())
    hit = np.where(cols >= 0.12 * peak)[0]
    k = hit[-1] if align == "right" else hit[0]
    return float(lo + k) * PX_PER_UPM


def agreement_iou(gname, upm, norm_fn=None, master_scale=None, bodyfn=None,
                  align="left"):
    """Objective shape agreement: filled master vs each exemplar body, both
    in the canonical frame (baseline row + robust anchor edge + frozen
    xHeight scale), plus the exemplar-vs-exemplar ceiling for comparison.

    norm_fn(mask) -> (scaled_mask, base_row_v, anchor_col_v) lets callers use
    a letter-appropriate normalisation (P3b: class-B tall letters keep the
    physical scale instead of squashing to x-height), with master_scale =
    matching vote-px-per-upm. Defaults to the P3a behaviour: per-exemplar
    body normalised to the frozen x-height."""
    import itertools
    from fontTools.pens.recordingPen import RecordingPen
    otf = build_tmp_font()
    polys = glyph_polys(otf, gname)
    VOTE = 640
    s = master_scale or VOTE / upm["xHeight"]
    h = int(2.2 * VOTE)
    w = int(2 * 1000 * s)
    acc = np.zeros((h, w), np.int32)
    for poly in polys:
        arr = np.array([(px * s + 40, VOTE - py * s) for px, py in poly], np.int32)
        one = np.zeros((h, w), np.uint8)
        cv2.fillPoly(one, [arr], 1)
        acc += one
    master = (acc % 2 == 1)
    ms = anchor_edge(master, align)

    def place(mask, base_row, left_col):
        ys, xs = np.where(mask)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        c = mask[y0:y1, x0:x1]
        out = np.zeros((int(2.6 * VOTE), max(c.shape[1] + 40, w)), bool)
        r0 = VOTE - (base_row - y0)
        c0 = 20 - (left_col - x0)
        rs_ = c
        if r0 < 0:
            rs_ = rs_[-r0:]
            r0 = 0
        if c0 < 0:
            rs_ = rs_[:, -c0:]
            c0 = 0
        rs_ = rs_[:out.shape[0] - r0, :out.shape[1] - c0]
        out[r0:r0 + rs_.shape[0], c0:c0 + rs_.shape[1]] = rs_
        return out

    def body_scaled(p):
        keep = _traceable(p)
        if norm_fn is not None:
            return norm_fn(keep)
        base = body_baseline(keep)
        top = body_top(keep)
        sc = VOTE / max(1, base - top)
        big = cv2.resize((keep * 255).astype(np.uint8),
                         (max(1, round(keep.shape[1] * sc)),
                          max(1, round(keep.shape[0] * sc))),
                         interpolation=cv2.INTER_AREA) > 127
        return big, int(round(base * sc)), \
            int(round(anchor_edge(keep, align) * sc))

    def _traceable(p):
        if bodyfn is not None:      # P3b fuse-mode letters
            return bodyfn(p)
        try:  # prefer the tail-aware body extraction from the trace tool
            import revival_trace_alpha as ta
            return ta.traceable_body(p)
        except Exception:
            im = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
            ink = (im < 128).astype(np.uint8)
            n, lab, st, _ = cv2.connectedComponentsWithStats(ink, 8)
            return (lab == 1 + int(np.argmax([st[j, 4] for j in range(1, n)])))

    try:
        import revival_trace as rt
        ex = rt.exemplar_pngs(gname)
    except Exception:
        ex = sorted(EXEMPLARS.glob(f"{gname}/*.png"))
    tiles = [place(b, br, lc) for b, br, lc in map(body_scaled, ex)]
    WID = max(t.shape[1] for t in tiles)
    tiles = [np.hstack([t, np.zeros((t.shape[0], WID - t.shape[1]), bool)])
             for t in tiles]
    Mc = np.zeros(tiles[0].shape, bool)
    c0 = 20 - ms  # master robust left edge lands on col 20 like the tiles
    mr = min(master.shape[0], Mc.shape[0])
    m0, m1 = max(0, -c0), min(master.shape[1], Mc.shape[1] - c0)
    if m1 > m0:
        Mc[:mr, c0 + m0:c0 + m1] = master[:mr, m0:m1]
    def iou(A, B):
        hh = min(A.shape[0], B.shape[0]); ww = min(A.shape[1], B.shape[1])
        return float((A[:hh, :ww] & B[:hh, :ww]).sum()
                     / max(1, (A[:hh, :ww] | B[:hh, :ww]).sum()))
    m_ious = [round(iou(Mc, t), 3) for t in tiles]
    e_ious = [iou(a, b) for a, b in itertools.combinations(tiles, 2)]
    return m_ious, float(np.median(e_ious))


def specimen_for(gname: str) -> Path:
    upm = load_metrics()
    target_xh_px = upm["xHeight"] * PX_PER_UPM
    otf = build_tmp_font()
    try:
        import revival_trace as rt
        ex_paths = rt.exemplar_pngs(gname)
    except Exception:
        ex_paths = sorted(EXEMPLARS.glob(f"{gname}/*.png"))
    if len(ex_paths) < 5:
        raise SystemExit(f"{gname}: only {len(ex_paths)} exemplars (need >=5)")

    try:  # class-aware frame (P3b); fall back to P3a rules if unavailable
        import revival_trace as rt
        (klass, disp_scale, norm_fn, master_scale, align,
         bodyfn) = rt.iou_frame(gname)
    except SystemExit:
        raise
    except Exception:
        klass, disp_scale, norm_fn, master_scale = "A", None, None, None
        align, bodyfn = "left", None

    polys = glyph_polys(otf, gname)
    asc, desc = upm["winAscent"], upm["winDescent"]
    row_h = int((asc - desc) * PX_PER_UPM) + 40
    base_y = 20 + int(asc * PX_PER_UPM)
    xh_y = base_y - target_xh_px

    master, _ = render_master(polys, upm)
    try:
        import revival_trace as rt
        bfn = rt.baseline_fn(gname)[0]
    except Exception:
        bfn = body_baseline
    bodies = [exemplar_body(p, bodyfn=bodyfn) for p in ex_paths]
    fitted = [fit_exemplar(c, m, target_xh_px, row_h, base_y,
                           fixed_scale=disp_scale, baseline=bfn, align=align)
              for c, m in bodies]
    ex_tiles = [t for t, _ in fitted]
    # overlay tile: master contour on exemplar 001, anchored by robust
    # anchor edges (master drawn so ITS anchor edge = exemplar edge column)
    ov = cv2.cvtColor(ex_tiles[0], cv2.COLOR_GRAY2BGR)
    a_col = fitted[0][1]
    draw_master_contour(ov, polys,
                        dx=a_col - master_anchor_col(polys, upm, base_y, align),
                        dy=base_y)

    pad = 16
    m_bgr = cv2.cvtColor(master, cv2.COLOR_GRAY2BGR)
    row0_w = 2*pad + m_bgr.shape[1] + ov.shape[1]
    row1_w = sum(t.shape[1] for t in ex_tiles) + pad * (len(ex_tiles) + 1)
    W = max(row0_w, row1_w) + pad
    header = 30
    H = header + 2*row_h + 3*pad
    canvas = np.full((H, W, 3), 255, np.uint8)
    y0 = header + pad
    canvas[y0:y0+row_h, pad:pad+m_bgr.shape[1]] = m_bgr
    xoff = pad + m_bgr.shape[1] + pad
    canvas[y0:y0+row_h, xoff:xoff+ov.shape[1]] = ov
    y1 = y0 + row_h + pad
    xoff = pad
    for t in ex_tiles:
        canvas[y1:y1+t.shape[0], xoff:xoff+t.shape[1]] = cv2.cvtColor(t, cv2.COLOR_GRAY2BGR)
        xoff += t.shape[1] + pad
    import revival_trace as rt
    ekey = rt.evidence_key(gname)
    out_dir = EVIDENCE / "revival" / ekey
    out_dir.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_dir / "overlay.png"),
                _strip_with_rules(canvas.copy(), y0, y1, base_y, xh_y, color=True))

    gray = cv2.cvtColor(_strip_with_rules(canvas, y0, y1, base_y, xh_y, color=False),
                        cv2.COLOR_BGR2GRAY)
    out = out_dir / "specimen.png"
    cv2.imwrite(str(out), gray)
    try:
        m_ious, ceil = agreement_iou(gname, upm, norm_fn=norm_fn,
                                     master_scale=master_scale,
                                     bodyfn=bodyfn)
        (out_dir / "iou.json").write_text(json.dumps(
            {"glyph": gname, "frame_class": klass,
             "master_vs_exemplar_iou": m_ious,
             "exemplar_vs_exemplar_median": round(ceil, 3),
             "verdict": "PASS" if min(m_ious) >= 0.5 or sorted(m_ious)[-5] >= ceil * 0.9
             else "REVIEW"}, indent=2) + "\n")
        print(f"{gname} [{klass}]: master-vs-exemplar IoU {m_ious} "
              f"(exemplar-vs-exemplar median {ceil:.3f})")
    except SystemExit:
        raise
    except Exception as e:  # evidence must not block the raster
        print(f"{gname}: IoU check failed: {e}", file=sys.stderr)
    return out


def _strip_with_rules(canvas, y0, y1, base_y, xh_y, color):
    for yy in (y0 + base_y, y1 + base_y):
        canvas[int(yy):int(yy)+1, :, :] = (90, 160, 60) if color else BASE_RULE
    for yy in (y0 + xh_y, y1 + xh_y):
        canvas[int(yy):int(yy)+1, :, :] = (60, 60, 180) if color else XH_RULE
    cv2.putText(canvas, f"MASTER | OVERLAY(red outline)   baseline row {base_y} x-height row {xh_y}",
                (16, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (40, 40, 40), 1)
    return canvas


def drawn_glyphs():
    import ufoLib2
    font = ufoLib2.Font.open(str(UFO))
    return [g.name for g in font if len(g.contours) > 0 and g.name != ".notdef"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("glyphs", nargs="*")
    ap.add_argument("--all-drawn", action="store_true")
    a = ap.parse_args()
    names = drawn_glyphs() if a.all_drawn else a.glyphs
    if not names:
        raise SystemExit("no glyphs given (and none drawn in the UFO)")
    for g in names:
        print(specimen_for(g))


if __name__ == "__main__":
    main()
