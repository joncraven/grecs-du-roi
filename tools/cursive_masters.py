#!/usr/bin/env python3
"""cursive_masters.py — Phase 2.1: slanted cursive masters + positional alternates.

Builds src/fonts/grecs-roi-greek-cursive.otf/.woff2 as a NEW face beside the
upright derivative (grecs-roi-greek.otf stays byte-identical, so the shipped
page and its copy invariant stay green while 2.2/2.4 land).

True masters, not a faux-italic shear — the shear is only the interpolation
starting point (decision D1=C, plan §Phase 2.1):

  1. body contours slant right (11 deg, baseline pivot);
  2. handwritten ductus on minuscules only (majuscules stay untouched):
     broad-nib stroke contrast (vertical-ish, like the Didone caps — not
     even marker-pen ink), organic cubics, softer joins, and ATTACHED
     entry/exit terminals (same contour, wide neck — not detached flick
     ribbons) so the body reads as written ink next to the upright caps;
  3. accent/breathing contours stay UPRIGHT (only nudged right to sit over the
     leaning body) — plan §7: polytonic stacks must not drift with the shear;
  4. hand-drawn cursive masters for the positional alternates: lunate sigma
     (U+03F2), drawn final + medial sigma, deep-tailed initial rho, cursive
     medial epsilon and theta, then the same ductus pass so they share ink.

Positional alternates are GSUB-registered the same way the derivative already
re-registers liga under DFLT/grek/latn:

  * cmap U+03F2 -> lunateSigma master
  * locl[grek]:  sigma -> lunateSigma   (Estienne composes with lunate σ;
    HarfBuzz fires locl[grek] whenever it shapes Greek)
  * calt (DFLT/grek/latn), longest context first:
      @L sigma' @L   -> sigma.medial
      @L sigma'      -> sigma.cursive     (word-final)
      @X rho'        -> rho.longtail      (word-initial)
      @L epsilon' @L -> epsilon.cursive
      @L theta'  @L  -> theta.cursive
    @L = every letter glyph the cmap covers (incl. precomposed accented
    Greek), @X = space/punctuation, so marks never break word positions.

GSUB is rebuilt through fontTools.feaLib, so lookup indices compile
consistently; the 43 upstream liga rules are regenerated verbatim from the
base table into the same feature file (feature order: locl, calt, liga —
HarfBuzz applies lookups in definition order, so locl feeds calt).

Run:  python3 tools/cursive_masters.py
      [--base src/fonts/grecs-roi-greek.otf]
      [--out  src/fonts/grecs-roi-greek-cursive.woff2]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import unicodedata
from pathlib import Path

from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.ttLib import TTFont
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString

ROOT = Path(__file__).resolve().parent.parent
import drawn_ligatures as dl  # noqa: E402  (t_8ad4e391 hand-drawn π / πρ / ην)

ANGLE = 11.0
SKEW = math.tan(math.radians(ANGLE))
MARK_DX_Y = 210.0        # marks nudge right as if slanted only to this height
MARK_Y_MIN = 460         # contour with min-y >= this = accent/breathing layer

# ---- handwritten minuscule ductus (t_cd94bc54 + t_00b749dd) ----------------
# UPM 1000, John 1 body 1.32rem ≈ 21px → 1px ≈ 48u.
# The ι one-sided cubic foot is the shape target: a short attached written
# exit with ink in the hook, not a collinear dart, stem paddle, or spur.
# Euclidean stem swell and large-radius tongue pads read as clubs/arrowheads.
# ε / ν: graft a filled ι-style hook on the outer lip of the round cap.
# tB stays on that lip (~0.48) so the round top is not cut to a barb.
# Hang down-right; a one-sided cubic on the thin tongue is a hairline;
# neighborhood translation of the cap (_hang_foot) clubs the bowl.
# σ.medial / θ keep a tip-only pad + cubic hook.
# t_00b749dd: even EMBOLDEN flattened bowls next to Didone caps (omicron
# v/h ≈ 0.92 vs Omicron ≈ 4.3). Broad-nib thicken restores vertical-ish
# stress; organic handles + softer joins add written irregularity.
# t_9968d544 REVERT of round-2 (2364e9d): NIB_CONTRAST=72 + squared align
# measured +20% line ink over round 1 (median 2x-rendered stroke 4px->6px,
# 1px hairline fraction doubled) and reads blotchy/blurry at 21px body —
# live 2026-11-13 15:55 report. Restore the round-1 (ac2041a) parameters.
EMBOLDEN = 3.0          # even floor so thins do not vanish
NIB_CONTRAST = 18.0     # extra when the outward normal aligns with thick dir
NIB_THICK_ANGLE = 12.0  # deg from +x: mostly vertical, slight handwritten oblique
ORGANIC = 12.0          # cubic-handle wobble; keep off the grafted feet
SOFT_BOW = 22.0         # leftover lineTo → cubic bow (was 14)
FOOT_LEN = 136.0        # ~2.9px hook at 21px (proven on ι)
HOOK_PERP = 32.0        # handle bow on the ι/π baseline foot
TIP_PAD = 50.0          # tip-only thicken on remaining mid joins (~1.0px/side)
TIP_RADIUS = 48.0       # tight on the tip so it does not become a triangle
# ε/ν grafted foot: filled blunt lobe on the cap (correct winding).
# ~2px hang at 21px; inner/outer corners both sit on the hanging end
# so the lobe has area (an inner corner on the cap collapses to a hair).
TIP_FOOT_LEN = 92.0
TIP_FOOT_DIR = (0.38, -0.93)
TIP_FOOT_END = 72.0
TIP_FOOT_TOE = 20.0
# (x-fraction unused at scribe time; y selects baseline vs mid/high zone).
EXIT_ANCHORS = {
    "alpha": (0.90, 40), "delta": (0.92, 70), "epsilon": (0.92, 340),
    "eta":   (0.92, 30), "iota":  (0.88, 50),  "kappa": (0.92, 60),
    "lambda": (0.92, 20), "nu":   (0.92, 50),  "omicron": (0.88, 90),
    "pi":    (0.92, 50), "tau":   (0.90, 60),  "upsilon": (0.92, 70),
    "omega": (0.93, 40), "chi":   (0.92, 80),  "theta": (0.90, 130),
    "phi":   (0.90, 110), "rho":  (0.88, 120), "mu":    (0.92, 50),
    "uni03BC": (0.92, 50),
    "sigma": (0.88, 90), "gamma": (0.90, 50), "xi": (0.90, 60),
    "zeta": (0.90, 40), "psi": (0.90, 70), "beta": (0.90, 50),
    "sigma.medial": (0.96, 380), "sigma.cursive": (0.92, 40),
    "epsilon.cursive": (0.94, 400), "lunateSigma": (0.92, 90),
    "theta.cursive": (0.92, 130),
}

ALT_RHO_SCALE = 1.55     # sub-baseline tail stretch for the longtail master


def _slant_pt(x: float, y: float):
    return (x + SKEW * y, y)


def _rec(glyphset, name):
    pen = DecomposingRecordingPen(glyphset)
    glyphset[name].draw(pen)
    return pen.value


def _as_pt(args):
    """RecordingPen wraps points as args[0]=(x,y); our builders store (x,y)."""
    if not args:
        return args
    a0 = args[0]
    if isinstance(a0, (int, float)):
        return args
    return a0


def _contours(cmds):
    """recording-pen cmds -> list of contours; each contour is an op list
    [('moveTo',(x,y)), ('curveTo',((x1,y1),(x2,y2),(x3,y3))) | ('lineTo',(x,y)) ...]
    """
    out, cur = [], []
    for op, args in cmds:
        if op == "closePath":
            if cur:
                out.append(cur)
            cur = []
        elif op == "moveTo":
            cur = [("moveTo", _as_pt(args))]
        elif op == "lineTo":
            cur.append(("lineTo", _as_pt(args)))
        elif op == "curveTo":
            pts = tuple(args) if (args and isinstance(args[0], tuple) and len(args[0]) == 2) else tuple(args)
            # RecordingPen: args = ((x1,y1),(x2,y2),(x3,y3))
            cur.append(("curveTo", pts))
        elif op == "qCurveTo":
            cur.append(("curveTo", tuple(_as_pt((a,)) if not isinstance(a, tuple) else a for a in args)))
    if cur:
        out.append(cur)
    return out


def _contour_pts(cont):
    for op, args in cont:
        if op in ("moveTo", "lineTo"):
            yield args
        elif op == "curveTo":
            yield from args


def _slant_ops(ops):
    out = []
    for op, args in ops:
        if op == "closePath":
            out.append((op, ()))
        elif op in ("moveTo", "lineTo"):
            out.append((op, _slant_pt(*args)))
        elif op == "curveTo":
            out.append((op, tuple(_slant_pt(*p) for p in args)))
    return out


def _nudge_ops(ops, dx, dy=0):
    out = []
    for op, args in ops:
        if op == "closePath":
            out.append((op, ()))
        elif op in ("moveTo", "lineTo"):
            out.append((op, (args[0] + dx, args[1] + dy)))
        elif op == "curveTo":
            out.append((op, tuple((x + dx, y + dy) for (x, y) in args)))
    return out


def _affine_ops(ops, sx, sy, dx=0.0, dy=0.0):
    out = []
    for op, args in ops:
        if op == "closePath":
            out.append((op, ()))
        elif op in ("moveTo", "lineTo"):
            x, y = args
            out.append((op, (x * sx + dx, y * sy + dy)))
        elif op == "curveTo":
            out.append((op, tuple((x * sx + dx, y * sy + dy) for (x, y) in args)))
    return out


def _vsub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _vadd(a, b):
    return (a[0] + b[0], a[1] + b[1])


def _vmul(a, s):
    return (a[0] * s, a[1] * s)


def _vnorm(a):
    l = math.hypot(a[0], a[1])
    if l < 1e-9:
        return (0.0, 0.0)
    return (a[0] / l, a[1] / l)


def _signed_area_pts(pts):
    a = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return a * 0.5


def _contour_bbox(cont):
    xs, ys = [], []
    for p in _contour_pts(cont):
        xs.append(p[0])
        ys.append(p[1])
    if not xs:
        return (0, 0, 0, 0)
    return (min(xs), min(ys), max(xs), max(ys))


def _offset_pts(pts, dist):
    """Polyline offset along averaged left normals, miter-capped."""
    n = len(pts)
    if n < 2:
        return list(pts)
    out = []
    for i in range(n):
        prev = pts[i - 1]
        cur = pts[i]
        nxt = pts[(i + 1) % n]
        t_in = _vnorm(_vsub(cur, prev))
        t_out = _vnorm(_vsub(nxt, cur))
        if t_in == (0.0, 0.0):
            t_in = t_out
        if t_out == (0.0, 0.0):
            t_out = t_in
        n_in = (-t_in[1], t_in[0])
        n_out = (-t_out[1], t_out[0])
        nx, ny = n_in[0] + n_out[0], n_in[1] + n_out[1]
        nl = math.hypot(nx, ny)
        if nl < 1e-6:
            nx, ny = n_out
            nl = math.hypot(nx, ny) or 1.0
        nx, ny = nx / nl, ny / nl
        # miter: 1 / cos(half) ~ 1 / dot(n_in, n_avg)
        d = n_in[0] * nx + n_in[1] * ny
        miter = 1.0 / d if abs(d) > 0.22 else (4.0 if d >= 0 else -4.0)
        miter = max(-3.5, min(3.5, miter))
        out.append((cur[0] + nx * dist * miter, cur[1] + ny * dist * miter))
    return out


def _point_in_contour(pt, cont):
    """Even-odd ray cast on the on-curve polygon (good enough for holes)."""
    pts = list(_contour_pts(cont))
    x, y = pt
    inside = False
    n = len(pts)
    j = n - 1
    for i in range(n):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y):
            den = (yj - yi) or 1e-12
            if x < (xj - xi) * (y - yi) / den + xi:
                inside = not inside
        j = i
    return inside


def _span(pts):
    return ((max(p[0] for p in pts) - min(p[0] for p in pts))
            + (max(p[1] for p in pts) - min(p[1] for p in pts)))


def _rebuild_contour(cont, off):
    rebuilt, i = [], 0
    for op, args in cont:
        if op in ("moveTo", "lineTo"):
            rebuilt.append((op, off[i]))
            i += 1
        elif op == "curveTo":
            rebuilt.append((op, (off[i], off[i + 1], off[i + 2])))
            i += 3
        else:
            rebuilt.append((op, args))
    return rebuilt


def _offset_pts_var(pts, dists):
    """Polyline offset with per-point distance (same normals as _offset_pts)."""
    n = len(pts)
    if n < 2:
        return list(pts)
    out = []
    for i in range(n):
        prev = pts[i - 1]
        cur = pts[i]
        nxt = pts[(i + 1) % n]
        t_in = _vnorm(_vsub(cur, prev))
        t_out = _vnorm(_vsub(nxt, cur))
        if t_in == (0.0, 0.0):
            t_in = t_out
        if t_out == (0.0, 0.0):
            t_out = t_in
        n_in = (-t_in[1], t_in[0])
        n_out = (-t_out[1], t_out[0])
        nx, ny = n_in[0] + n_out[0], n_in[1] + n_out[1]
        nl = math.hypot(nx, ny)
        if nl < 1e-6:
            nx, ny = n_out
            nl = math.hypot(nx, ny) or 1.0
        nx, ny = nx / nl, ny / nl
        ddot = n_in[0] * nx + n_in[1] * ny
        miter = 1.0 / ddot if abs(ddot) > 0.22 else (4.0 if ddot >= 0 else -4.0)
        miter = max(-3.5, min(3.5, miter))
        dist = dists[i]
        out.append((cur[0] + nx * dist * miter, cur[1] + ny * dist * miter))
    return out


def _local_thicken(cont, center, radius, dist):
    """Grow stroke width near `center` only — a blunt written tip, wide neck."""
    pts = list(_contour_pts(cont))
    if len(pts) < 3:
        return cont
    dists = []
    for p in pts:
        d = math.hypot(p[0] - center[0], p[1] - center[1])
        t = max(0.0, 1.0 - d / radius)
        dists.append(dist * t * t)
    if max(dists) < 1.0:
        return cont
    off_pos = _offset_pts_var(pts, dists)
    grew = _span(off_pos) >= _span(pts) - 0.5
    off = off_pos if grew else _offset_pts_var(pts, [-x for x in dists])
    return _rebuild_contour(cont, off)


def _thicken_contour(cont, dist, want_grow):
    """Offset so an outer grows and a hole shrinks. Tiny contours skipped."""
    pts = list(_contour_pts(cont))
    if len(pts) < 3:
        return list(cont)
    x0, y0, x1, y1 = _contour_bbox(cont)
    if (x1 - x0) < 28 and (y1 - y0) < 28:
        return list(cont)
    off_pos = _offset_pts(pts, dist)
    grew = _span(off_pos) >= _span(pts) - 0.5
    off = off_pos if (want_grow == grew) else _offset_pts(pts, -dist)
    return _rebuild_contour(cont, off)


def _point_normals(pts):
    """Averaged left normals, same construction as _offset_pts."""
    n = len(pts)
    out = []
    for i in range(n):
        prev = pts[i - 1]
        cur = pts[i]
        nxt = pts[(i + 1) % n]
        t_in = _vnorm(_vsub(cur, prev))
        t_out = _vnorm(_vsub(nxt, cur))
        if t_in == (0.0, 0.0):
            t_in = t_out
        if t_out == (0.0, 0.0):
            t_out = t_in
        n_in = (-t_in[1], t_in[0])
        n_out = (-t_out[1], t_out[0])
        nx, ny = n_in[0] + n_out[0], n_in[1] + n_out[1]
        nl = math.hypot(nx, ny)
        if nl < 1e-6:
            nx, ny = n_out
            nl = math.hypot(nx, ny) or 1.0
        out.append((nx / nl, ny / nl))
    return out


def _nib_thicken_contour(cont, base, contrast, want_grow):
    """Broad-nib offset: thick when the outward normal aligns with NIB_THICK_ANGLE.

    Even marker-pen ink (uniform EMBOLDEN) made minuscule bowls sit next to
    Didone caps as mechanically printed. This restores vertical-ish stress
    without recutting skeletons or touching majuscules.
    """
    pts = list(_contour_pts(cont))
    if len(pts) < 3:
        return list(cont)
    x0, y0, x1, y1 = _contour_bbox(cont)
    if (x1 - x0) < 28 and (y1 - y0) < 28:
        return list(cont)
    ang = math.radians(NIB_THICK_ANGLE)
    tx, ty = math.cos(ang), math.sin(ang)
    dists = []
    for nx, ny in _point_normals(pts):
        align = abs(nx * tx + ny * ty)
        dists.append(base + contrast * align)
    off_pos = _offset_pts_var(pts, dists)
    grew = _span(off_pos) >= _span(pts) - 0.5
    off = off_pos if (want_grow == grew) else _offset_pts_var(pts, [-d for d in dists])
    return _rebuild_contour(cont, off)


def _organic_contour(cont, rng):
    """Nudge cubic handles perpendicular to their chord — a written, not
    plotted, curve. On-curve points stay put so joins don't tear."""
    out = []
    for op, args in cont:
        if op != "curveTo":
            out.append((op, args))
            continue
        p1, p2, p3 = args
        # previous on-curve is whatever we last emitted
        prev = None
        for o2, a2 in reversed(out):
            if o2 in ("moveTo", "lineTo"):
                prev = a2
                break
            if o2 == "curveTo":
                prev = a2[-1]
                break
        if prev is None:
            out.append((op, args))
            continue
        chord = _vsub(p3, prev)
        nrm = _vnorm((-chord[1], chord[0]))
        k1 = rng() * ORGANIC
        k2 = rng() * ORGANIC
        np1 = _vadd(p1, _vmul(nrm, k1))
        np2 = _vadd(p2, _vmul(nrm, k2))
        out.append(("curveTo", (np1, np2, p3)))
    return out


def _rng(name):
    h = 2166136261
    for c in name:
        h ^= ord(c)
        h = (h * 16777619) & 0xFFFFFFFF

    def nxt():
        nonlocal h
        h = (h * 1664525 + 1013904223) & 0xFFFFFFFF
        return (h / 4294967295.0) * 2.0 - 1.0

    return nxt


def _anchor_for(name):
    """Exit (fx, y) for this glyph. Prefix match covers alphatonos etc."""
    if name in EXIT_ANCHORS:
        return EXIT_ANCHORS[name]
    # longest prefix so 'epsilon' wins over 'e' and 'sigma.medial' is exact
    best = None
    for k, v in EXIT_ANCHORS.items():
        if name.startswith(k) and (best is None or len(k) > len(best[0])):
            best = (k, v)
    if best:
        return best[1]
    return (0.90, 48)


def _lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _cubic_point(p0, p1, p2, p3, t):
    u = 1.0 - t
    return (
        u * u * u * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t * t * t * p3[0],
        u * u * u * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t * t * t * p3[1],
    )


def _split_cubic(p0, p1, p2, p3, t):
    """de Casteljau: two cubics meeting at t."""
    a = _lerp(p0, p1, t)
    b = _lerp(p1, p2, t)
    c = _lerp(p2, p3, t)
    d = _lerp(a, b, t)
    e = _lerp(b, c, t)
    m = _lerp(d, e, t)
    return (p0, a, d, m), (m, e, c, p3)


def _prev_oncurve(cont, i):
    for j in range(i - 1, -1, -1):
        op, args = cont[j]
        if op in ("moveTo", "lineTo"):
            return args
        if op == "curveTo":
            return args[-1]
    for j in range(len(cont) - 1, i, -1):
        op, args = cont[j]
        if op in ("moveTo", "lineTo"):
            return args
        if op == "curveTo":
            return args[-1]
    return (0.0, 0.0)


def _seg_cubic(cont, i):
    """Segment ending at cont[i] as a cubic (lineTo promoted)."""
    op, args = cont[i]
    p0 = _prev_oncurve(cont, i)
    if op == "lineTo":
        p3 = args
        return p0, _lerp(p0, p3, 1.0 / 3.0), _lerp(p0, p3, 2.0 / 3.0), p3
    if op == "curveTo":
        p1, p2, p3 = args
        return p0, p1, p2, p3
    return None


def _exit_kind(name, pts):
    """Where the pen leaves this minuscule.

    foot: baseline right (ι π α …)
    desc: descender tip (η ρ μ) — ι-style foot on the tail, not the stem
    mid:  tongue / join (ε θ σ.medial)
    top:  high right stem with no right baseline foot (ν υ)
    """
    _, ay = _anchor_for(name)
    ymin = min(p[1] for p in pts)
    stem = name.split(".")[0]
    # η: italic overhang swallows a mid-stem serif and a mid-tail hook.
    # The thick right stem's baseline corner can take the same foot as ι;
    # the hairline descender tip only grows a spike.
    if stem == "eta" or stem.startswith("eta"):
        return "foot"
    # ε / ν: score the round cap; the graft hangs off those two lips.
    if stem.startswith("epsilon") or stem == "nu":
        return "foot"
    if ay >= 110:
        return "mid"
    if ymin < -120:
        return "desc"
    x0 = min(p[0] for p in pts)
    x1 = max(p[0] for p in pts)
    # italic ι: rightmost ink is the stem top, so "no right foot" would
    # fire a top exit. Narrow single stems keep a baseline foot.
    if (x1 - x0) < 300.0:
        return "foot"
    foot_band = [p for p in pts if -50.0 <= p[1] <= 70.0]
    right = max(pts, key=lambda p: p[0])
    if foot_band and right[1] > 280.0:
        cut = x0 + 0.55 * (x1 - x0)
        if max(p[0] for p in foot_band) < cut:
            return "top"
    return "foot"


def _exit_delta(kind):
    """Hook direction. ι foot is down-right off a vertical stem.

    Thin tongues/arms that already run right become darts/spurs if we
    slide *along* the stroke; turn the pen the way ι does (down-right)
    so the extra ink is a short attached foot.
    """
    if kind == "mid":
        d, scale = (0.78, -0.63), FOOT_LEN  # ι-length diagonal foot off tongue
    elif kind == "desc":
        d, scale = (0.93, -0.37), FOOT_LEN  # same as ι
    elif kind == "top":
        d, scale = (0.72, -0.69), FOOT_LEN * 0.90  # hang a foot, not a spur
    else:
        d, scale = (0.93, -0.37), FOOT_LEN
    return _vmul(_vnorm(d), scale)


def _score_exit(pt, kind, ay, ymin, name=""):
    x, y = pt
    stem = name.split(".")[0]
    if stem == "eta" or stem.startswith("eta"):
        # Baseline-right corner of the thick right stem (like ι), not the
        # descender hair and not the n-bowl at y≈280 (paddle).
        if y < -20.0 or y > 52.0:
            return -1e9
        return x - 1.25 * y
    if stem.startswith("epsilon"):
        # Tongue tip (rightmost around y≈343), not the lower flank.
        if y < 318.0 or y > 368.0:
            return -1e9
        return x
    if stem == "nu":
        # Arm terminal (rightmost ~426,414), not the mid-arm flank.
        if y < 355.0 or y > 430.0:
            return -1e9
        return x + 0.2 * y
    if kind == "mid":
        if abs(y - ay) > 160.0:
            return -1e9
        return x - 0.08 * abs(y - ay)
    if kind == "desc":
        if y > ymin + 70.0:
            return -1e9
        return 0.82 * x - 0.35 * y  # right of the tail, not the lowest hair
    if kind == "top":
        if y < 270.0 or y > 390.0:
            return -1e9
        return x - 0.45 * abs(y - 330.0)  # thick arm, not the hair peak
    if y < -40.0 or y > 52.0:
        return -1e9
    # x - 1.25y: right-bottom corner, not the left nub and not the stem flank
    return x - 1.25 * y


def _best_exit_sample(cont, name):
    """(seg_index, t, point, kind) on the outer path — not an interior ay."""
    pts = list(_contour_pts(cont))
    if len(pts) < 8:
        return None
    kind = _exit_kind(name, pts)
    _, ay = _anchor_for(name)
    ymin = min(p[1] for p in pts)
    best = None
    best_s = -1e12
    for i, (op, args) in enumerate(cont):
        if op not in ("lineTo", "curveTo"):
            continue
        cub = _seg_cubic(cont, i)
        if cub is None:
            continue
        p0, p1, p2, p3 = cub
        seglen = math.hypot(p3[0] - p0[0], p3[1] - p0[1])
        if seglen < 8.0:
            continue
        for k in range(1, 10):
            t = k / 10.0
            pt = _cubic_point(p0, p1, p2, p3, t)
            s = _score_exit(pt, kind, ay, ymin, name)
            if s > best_s:
                best_s = s
                best = (i, t, pt, kind)
    if best is None or best_s < -1e8:
        return None
    return best


def _cubic_foot(cont, i, t, delta, bow, local_far=False):
    """One-sided cubic hook — the ι/η foot. Local split only.

    local_far: on long cubics, do not drag the far handle (hairline tick).
    Foot-kind (ι η π) keeps the original far-handle scale.
    """
    cub = _seg_cubic(cont, i)
    if cub is None:
        return cont
    p0, p1, p2, p3 = cub
    t = min(max(t, 0.18), 0.82)
    left, right = _split_cubic(p0, p1, p2, p3, t)
    seglen = math.hypot(p3[0] - p0[0], p3[1] - p0[1])
    side, m_k, h_k = 0.2, 0.90, 0.58
    h_k_e = 0.12 if (local_far and seglen > 110.0) else h_k
    perp = _vmul(_vnorm((-delta[1], delta[0])), bow)
    m = _vadd(left[3], _vmul(delta, m_k))
    d = _vadd(_vadd(left[2], _vmul(delta, h_k)), perp)
    e = _vadd(_vadd(right[1], _vmul(delta, h_k_e)), _vmul(perp, -side))
    new_seg = [
        ("curveTo", (left[1], d, m)),
        ("curveTo", (e, right[2], p3)),
    ]
    return list(cont[:i]) + new_seg + list(cont[i + 1:])


def _short_tip_foot(cont, name):
    """ε/ν: filled ι-style hook grafted on the round cap.

    Both corners of the blunt end sit out on the hanging lobe so it
    keeps ink area (an inner corner parked on the cap is a hairline).
    Walk lower-lip → lower-toe → upper-toe → upper-lip: same winding
    as the original cap, one moveTo. Bowl/arm points are not translated.
    """
    hit = _best_exit_sample(cont, name)
    if hit is None:
        return _soften_lines(cont)
    i, t, pt, kind = hit
    cub = _seg_cubic(cont, i)
    if cub is None:
        return _soften_lines(cont)
    p0, p1, p2, p3 = cub
    stem = name.split(".")[0]
    # Outer lip only (ε proven). tB=1 cut ν's round top to a pointed barb.
    tA, tB = (0.0, 0.48)
    A = _cubic_point(p0, p1, p2, p3, tA)
    B = _cubic_point(p0, p1, p2, p3, tB)
    afterB = _split_cubic(p0, p1, p2, p3, tB)[1]
    if stem == "nu":
        # Font-space copy of the ε hanging lobe. Local along/out on this
        # vertical cap pulled H2 into the stem and the silhouette stayed
        # an arm-barb. Drop down from A, fill to the right, return to B.
        hang = (TIP_FOOT_DIR[0] * TIP_FOOT_LEN, TIP_FOOT_DIR[1] * TIP_FOOT_LEN)
        out = (1.0, 0.0)
        H2 = (A[0] + 6.0, A[1] + hang[1])
        H1 = (A[0] + TIP_FOOT_END, A[1] + hang[1] * 0.58)
        if H2[1] > H1[1]:
            H1, H2 = H2, H1
        tip = (H1[0] + TIP_FOOT_TOE, (H1[1] + H2[1]) * 0.5)
    else:
        along = _vnorm(_vsub(B, A))
        if along == (0.0, 0.0):
            along = (0.0, 1.0)
        out = _vnorm((along[1], -along[0]))
        if out[0] < 0:
            out = _vmul(out, -1.0)
        down = _vmul(along, -1.0)
        ox, dn = (TIP_FOOT_DIR[0], -TIP_FOOT_DIR[1])
        hang = _vmul(_vnorm(_vadd(_vmul(out, ox), _vmul(down, dn))), TIP_FOOT_LEN)
        N = _lerp(A, B, 0.22)
        H_mid = _vadd(N, hang)
        end_h = _vmul(_vnorm((-hang[1], hang[0])), TIP_FOOT_END * 0.5)
        H1 = _vadd(H_mid, end_h)
        H2 = _vsub(H_mid, end_h)
        if H2[1] > H1[1]:
            H1, H2 = H2, H1
        tip = _vadd(H_mid, _vmul(_vnorm(hang), TIP_FOOT_TOE))
    c_out = (
        _vadd(A, _vadd(_vmul(hang, 0.30), _vmul(out, 6.0))),
        _vadd(H2, _vmul(out, 8.0)),
        H2,
    )
    c_toe = (
        _vadd(H2, _vmul(_vsub(tip, H2), 0.62)),
        _vadd(H1, _vmul(_vsub(tip, H1), 0.62)),
        H1,
    )
    c_in = (
        _vadd(H1, _vmul(hang, -0.10)),
        _vadd(B, _vmul(hang, 0.22)),
        B,
    )
    new_seg = [("curveTo", c_out), ("curveTo", c_toe), ("curveTo", c_in)]
    if tB < 0.95:
        new_seg.append(("curveTo", (afterB[1], afterB[2], afterB[3])))
    return _soften_lines(list(cont[:i]) + new_seg + list(cont[i + 1:]))


def _soften_lines(cont):
    """Turn leftover lineTo into a slight cubic (join-aware curvature)."""
    out, prev = [], None
    for op, args in cont:
        if op == "lineTo" and prev is not None:
            p = args
            chord = _vsub(p, prev)
            nrm = _vnorm((-chord[1], chord[0]))
            bow = SOFT_BOW
            p1 = _vadd(_vadd(prev, _vmul(chord, 0.33)), _vmul(nrm, bow))
            p2 = _vadd(_vadd(prev, _vmul(chord, 0.66)), _vmul(nrm, bow * 0.6))
            out.append(("curveTo", (p1, p2, p)))
            prev = p
            continue
        out.append((op, args))
        if op in ("moveTo", "lineTo"):
            prev = args
        elif op == "curveTo":
            prev = args[-1]
    return out


def _attached_terminals(cont, name):
    """Hook the exit cubic (same contour) — an ι-style written foot.

    Foot (ι π η): one-sided cubic slide of the true corner. ε/ν: filled
    hook grafted across the round cap (both lips, no bowl translate).
    Remaining thin mid-joins (θ, σ.medial): a tip-only pad then the cubic.
    """
    pts = list(_contour_pts(cont))
    if len(pts) < 8:
        return cont
    x0, y0, x1, y1 = _contour_bbox(cont)
    if (x1 - x0) < 40 or (y1 - y0) < 40:
        return cont
    stem = name.split(".")[0]
    if stem.startswith("epsilon") or stem == "nu":
        return _short_tip_foot(cont, name)
    if stem == "omicron" or name in ("lunateSigma", "sigma.cursive"):
        # Round bowls: a grafted foot reads as a Latin-C barb (scan σκοτίᾳ)
        # or a G-eye on ς. Contrast already gives the written stress.
        return _soften_lines(cont)
    hit = _best_exit_sample(cont, name)
    if hit is None:
        return _soften_lines(cont)
    i, t, pt, kind = hit
    if kind == "mid":
        cont = _local_thicken(cont, pt, TIP_RADIUS, TIP_PAD)
        hit = _best_exit_sample(cont, name)
        if hit is None:
            return _soften_lines(cont)
        i, t, pt, kind = hit
    delta = _exit_delta(kind)
    bow = HOOK_PERP if kind == "foot" else 40.0
    return _soften_lines(_cubic_foot(
        cont, i, t, delta, bow, local_far=(kind != "foot")))


def handwritten_body(ops, name):
    """Didone → written: nib contrast, organic cubics, attached terminals."""
    rng = _rng(name)
    contours = _contours(ops)
    holes = [False] * len(contours)
    cents, areas = [], []
    for c in contours:
        pts = list(_contour_pts(c))
        if pts:
            cents.append((sum(p[0] for p in pts) / len(pts),
                          sum(p[1] for p in pts) / len(pts)))
            areas.append(abs(_signed_area_pts(pts)))
        else:
            cents.append((0.0, 0.0))
            areas.append(0.0)
    for i in range(len(contours)):
        for j, other in enumerate(contours):
            if i == j or areas[j] <= areas[i]:
                continue
            if _point_in_contour(cents[i], other):
                holes[i] = True
                break
    out = []
    for i, cont in enumerate(contours):
        if holes[i]:
            thick = _nib_thicken_contour(
                cont, EMBOLDEN * 0.7, NIB_CONTRAST * 0.7, want_grow=False)
            thick = _organic_contour(thick, rng)
        else:
            thick = _nib_thicken_contour(
                cont, EMBOLDEN, NIB_CONTRAST, want_grow=True)
            thick = _organic_contour(thick, rng)
            thick = _attached_terminals(thick, name)
        out.extend(thick)
        out.append(("closePath", ()))
    return out


def build_master(cmds, width, name, upright=False):
    """Return (ops, new_width): slanted body + handwritten ductus + upright
    marks. Majuscules (`upright=True`) copy through."""
    if upright:
        ops = []
        for cont in _contours(cmds):
            ops.extend(cont)
            ops.append(("closePath", ()))
        return ops, width
    contours = _contours(cmds)
    body_ops, mark_ops = [], []
    body_right = 0.0
    has_body = False
    for cont in contours:
        ys = [p[1] for p in _contour_pts(cont)]
        if ys and min(ys) >= MARK_Y_MIN:
            mark_ops.append(cont)
        else:
            body_ops.append(cont)
            has_body = True
            xs = [p[0] for p in _contour_pts(cont)]
            body_right = max(body_right, max(xs) + SKEW * max(ys))

    ops = []
    for cont in body_ops:
        ops.extend(_slant_ops(cont))
        ops.append(("closePath", ()))
    if has_body:
        ops = handwritten_body(ops, name)
        # recompute right extent after thicken
        body_right = 0.0
        for cont in _contours(ops):
            for x, y in _contour_pts(cont):
                body_right = max(body_right, x)
    mark_dx = SKEW * MARK_DX_Y if has_body else 0.0
    for cont in mark_ops:
        ops.extend(_nudge_ops(cont, mark_dx))
        ops.append(("closePath", ()))

    w = width
    # advance follows the slanted+thickened extent, near-zero right side bearing
    # (cursive runs crowd together; Phase 2.2 ligatures carry the joins)
    w = max(w, int(math.ceil(body_right)) + 8)
    return ops, w


# ---- hand-drawn cursive alternate masters -----------------------------------
def alt_lunate_sigma():
    """Word-initial / lunate σ — compact Greek c, not a Latin C. See dl."""
    return dl.alt_lunate_sigma()


def alt_sigma_cursive():
    """Drawn final ς: high cursive entry, open lower-right tail hooking
    left below the baseline. Live John 1 ἐστὶν currently bakes this ς into
    a letter+ς ligature (wrong position); the bowl+tail proportions match
    the rest of the face, unlike the compact-c+comma redraw."""
    w = 415
    ops = [
        ("moveTo", (348, 450)),
        ("curveTo", ((312, 474), (258, 468), (218, 440))),
        ("curveTo", ((162, 406), (130, 340), (130, 262))),
        ("curveTo", ((130, 178), (168, 106), (236, 74))),
        ("curveTo", ((282, 52), (338, 44), (382, 58))),
        ("curveTo", ((372, 36), (344, 18), (310, 8))),
        ("curveTo", ((316, -28), (306, -70), (274, -104))),
        ("curveTo", ((258, -74), (258, -32), (268, 2))),
        ("curveTo", ((216, 18), (164, 52), (130, 102))),
        ("curveTo", ((88, 164), (76, 240), (94, 312))),
        ("curveTo", ((110, 376), (152, 434), (214, 466))),
        ("curveTo", ((256, 488), (318, 484), (352, 462))),
        ("curveTo", ((350, 458), (349, 454), (348, 450))),
        ("closePath", ()),
    ]
    return ops, w


def alt_sigma_medial():
    """σ.2 medial: lunate body with entry from the left and an exit flick to
    the right — connects both ways (join anchors for Phase 2.2)."""
    w = 440
    ops = [
        ("moveTo", (28, 138)),
        ("curveTo", ((52, 96), (96, 62), (150, 48))),
        ("curveTo", ((196, 38), (236, 40), (268, 54))),
        ("curveTo", ((250, 74), (238, 86), (232, 96))),
        ("curveTo", ((204, 80), (174, 76), (146, 84))),
        ("curveTo", ((100, 98), (68, 148), (66, 222))),
        ("curveTo", ((64, 300), (102, 366), (164, 392))),
        ("curveTo", ((220, 414), (282, 402), (318, 366))),
        ("curveTo", ((348, 382), (392, 412), (428, 444))),
        ("curveTo", ((396, 430), (358, 408), (328, 390))),
        ("curveTo", ((318, 380), (320, 392), (324, 402))),
        ("curveTo", ((288, 442), (206, 456), (146, 432))),
        ("curveTo", ((72, 402), (32, 322), (34, 238))),
        ("curveTo", ((34, 204), (30, 168), (28, 138))),
        ("closePath", ()),
    ]
    return ops, w


def alt_epsilon_cursive():
    """ε cursive medial variant: rounded loop with entry+exit strokes AND
    the epsilon middle arm (tongue) projecting right at the mid-band.
    (t_9968d544: the old master was a bare loop with no arm — at reading
    size the calt-swapped medial ε in Θεὸν read as a final sigma/c-shape;
    the arm keeps it unmistakably an epsilon like every other ε in the run.)"""
    w = 430
    ops = [
        ("moveTo", (26, 128)),
        ("curveTo", ((50, 84), (96, 50), (150, 38))),
        ("curveTo", ((216, 22), (282, 34), (322, 72))),
        ("curveTo", ((304, 92), (292, 104), (286, 114))),
        ("curveTo", ((252, 80), (210, 72), (168, 82))),
        # inner lower-left up to the arm's underside
        ("curveTo", ((112, 98), (74, 150), (72, 198))),
        # arm underside out to the tip
        ("curveTo", ((150, 204), (238, 212), (300, 228))),
        # rounded arm tip
        ("curveTo", ((316, 236), (316, 256), (300, 264))),
        # arm top back to the left spine
        ("curveTo", ((238, 278), (150, 286), (72, 292))),
        # inner upper-left
        ("curveTo", ((70, 306), (108, 368), (170, 392))),
        ("curveTo", ((226, 414), (288, 402), (324, 366))),
        ("curveTo", ((350, 390), (382, 414), (414, 436))),
        ("curveTo", ((386, 424), (354, 408), (326, 392))),
        ("curveTo", ((282, 432), (210, 444), (152, 422))),
        ("curveTo", ((78, 394), (38, 316), (40, 232))),
        ("curveTo", ((40, 200), (28, 158), (26, 128))),
        ("closePath", ()),
    ]
    return ops, w


def alt_theta_cursive():
    """θ medial variant: pointed oval + slanted bar (Estienne forms); the bar
    splits the counters into two inner contours."""
    w = 540
    ops = [
        ("moveTo", (282, 452)),
        ("curveTo", ((178, 442), (84, 352), (68, 238))),
        ("curveTo", ((54, 136), (128, 30), (240, 8))),
        ("curveTo", ((354, -14), (462, 60), (488, 172))),
        ("curveTo", ((508, 268), (458, 376), (362, 424))),
        ("curveTo", ((334, 436), (308, 446), (282, 452))),
        ("closePath", ()),
        ("moveTo", (272, 400)),
        ("curveTo", ((190, 388), (124, 320), (112, 244))),
        ("curveTo", ((110, 232), (110, 222), (112, 212))),
        ("curveTo", ((180, 236), (300, 262), (424, 266))),
        ("curveTo", ((408, 340), (348, 388), (272, 400))),
        ("closePath", ()),
        ("moveTo", (252, 62)),
        ("curveTo", ((180, 78), (128, 128), (116, 172))),
        ("curveTo", ((186, 190), (300, 208), (428, 212))),
        ("curveTo", ((412, 142), (344, 70), (252, 62))),
        ("closePath", ()),
    ]
    return ops, w


def alt_pi_rho():
    """πρ fused: Estienne varpi/æ (omega body + top flourish).  Varpi is
    ONLY this ligature — standalone π is the two-stem flat-crossbar.
    Outline lives in drawn_ligatures.py (slanted in main, no organic)."""
    return dl.alt_pi_rho()


def alt_eta_nu():
    """ην / ἦν: scan double-u (tall left stem + two u-bowls)."""
    return dl.alt_eta_nu()


ALTERNATES = {
    "lunateSigma": alt_lunate_sigma,
    "sigma.cursive": alt_sigma_cursive,
    "sigma.medial": alt_sigma_medial,
    "epsilon.cursive": alt_epsilon_cursive,
    "theta.cursive": alt_theta_cursive,
    "pi.rho": alt_pi_rho,
    "eta.nu": alt_eta_nu,
}

# Ligatures drawn as finished ink (smooth ribbons / even-odd bowls). The
# organic handwritten pass sawtooths dense offsets, so main() only slants.
SKIP_HANDWRITTEN = {"pi.rho", "eta.nu", "pi"}


# ---- hand-drawn base-master overrides (t_8ad4e391) --------------------------
def master_pi_var():
    """π = the var-pi of the Estienne scan and the KO of 2026-11-15: "an
    omega with a bar on top", NOT the flat Latin-style crossbar run 1970
    shipped (that made every π read wrong next to the scan's rounded ϖ).

    Body: the open-topped ω outline shifted onto pi's old stem positions —
    left lobe ends at the old left stem (x≈120), right lobe at the old right
    stem (x≈540), so the ligature engine recomposites every fused word from
    the corrected body.  Bar: flat crossbar with end overshoot at the old
    x-height (y 432–472).  Bridges tie each bar end down onto the lobe
    shoulders (and across the notch) so the handwritten even-ink pass fuses
    bar+body into one written piece instead of a floating lid.
    Upright ~40u strokes; build_override slants/emboldens/feets as usual."""
    w = 700
    dx = 21.0                       # 120 - omega_left(≈99); 540 - right(≈519)
    body = [
        (526, 210), ((529, 228), (531, 250), (531, 275)),
        ((531, 348), (520, 394), (497, 414)),
        ((484, 424), (468, 429), (451, 429)),
        ((424, 429), (408, 421), (403, 405)),
        ((401, 398), (407, 392), (421, 387)),
        ((442, 380), (458, 372), (468, 361)),
        ((490, 337), (501, 305), (501, 266)),
        ((501, 248), (499, 229), (494, 208)),
        ((473, 122), (432, 83), (369, 90)),
        ((335, 96), (311, 120), (296, 162)),
        ((291, 178), (291, 188), (297, 191)),
        ((324, 204), (337, 225), (337, 253)),
        ((337, 282), (316, 302), (295, 303)),
        ((257, 305), (238, 286), (238, 247)),
        ((239, 225), (244, 203), (253, 181)),
        ((236, 115), (199, 82), (143, 82)),
        ((132, 82), (123, 83), (114, 85)),
        ((75, 98), (56, 134), (59, 193)),
        ((62, 270), (93, 328), (150, 367)),
        ((158, 374), (174, 381), (197, 389)),
        ((211, 394), (218, 400), (217, 409)),
        ((216, 428), (207, 437), (189, 437)),
        ((180, 437), (170, 434), (159, 428)),
        ((87, 384), (41, 307), (22, 198)),
        ((18, 180), (16, 162), (16, 145)),
        ((16, 61), (52, -4), (111, -5)),
        ((174, 4), (228, 56), (272, 151)),
        ((277, 87), (293, 42), (319, 15)),
        ((330, 4), (343, -3), (357, -6)),
        ((395, -5), (432, 21), (467, 73)),
        ((496, 116), (516, 162), (526, 210)),
    ]
    ops = []
    first = True
    for item in body:
        if isinstance(item, tuple) and isinstance(item[0], tuple):
            pts = [(x + dx, y) for (x, y) in item]
            ops.append(("curveTo", tuple(pts)))
        else:
            x, y = item
            ops.append(("moveTo" if first else "lineTo", (x + dx, y)))
            first = False
    ops.append(("closePath", ()))
    # crossbar: flat, dead-straight, ends overshoot both lobes
    ops += [
        ("moveTo", (42, 432)),
        ("lineTo", (618, 432)),
        ("lineTo", (618, 472)),
        ("lineTo", (42, 472)),
        ("closePath", ()),
        # left bridge: bar underside down onto the left horn tip
        ("moveTo", (172, 446)),
        ("lineTo", (240, 446)),
        ("lineTo", (232, 402)),
        ("lineTo", (184, 402)),
        ("closePath", ()),
        # right bridge
        ("moveTo", (462, 446)),
        ("lineTo", (528, 446)),
        ("lineTo", (514, 400)),
        ("lineTo", (470, 404)),
        ("closePath", ()),
    ]
    return ops, w


# t_8ad4e391: 75397e9 made standalone pi systematic varpi — wrong.
# The scan shows varpi ONLY where pi is fused with rho (πρὸς etc.);
# standalone π is a two-stem flat-crossbar.  The fused piece is pi.rho.
BASE_OVERRIDES = {"pi": dl.master_pi_flat}


def build_override(drawer, name):
    """Same pipeline as build_master (slant → handwritten ductus → advance
    follows the slanted extent) for hand-drawn upright masters."""
    ops0, w = drawer()
    ops = []
    for cont in _contours(ops0):
        ops.extend(_slant_ops(cont))
        ops.append(("closePath", ()))
    if name not in SKIP_HANDWRITTEN:
        ops = handwritten_body(ops, name)
    right = 0.0
    for cont in _contours(ops):
        for x, _y in _contour_pts(cont):
            right = max(right, x)
    return ops, max(w, int(math.ceil(right)) + 8)


def compose_os_ligature(om_ops, om_w, sig_ops, scale=0.64, overlap=0.76):
    """Estienne -ος: compact lunate on the right of omicron, not o + full C.

    Scan λόγος is a compact unit (Wikipedia nested οϲ), not Gazis side-by-side
    x-height letters. `overlap` is the fraction of the *scaled* lunate that
    extends past omicron advance (stick-out). 0.58/0.40 buried the c in the
    bowl so hb-view of λόγος read as α; 0.64/0.76 keeps a distinct c opening
    at text (~48) and display (~220) while the c stays smaller than x-height.
    """
    xs = []
    for cont in _contours(sig_ops):
        for x, _y in _contour_pts(cont):
            xs.append(x)
    if not xs:
        return om_ops, om_w
    sig_left, sig_right = min(xs), max(xs)
    sig_w = max(1.0, sig_right - sig_left)
    dx = om_w - (sig_w * scale) * (1.0 - overlap) - sig_left * scale
    out = []
    for cont in _contours(om_ops):
        out.extend(cont)
        out.append(("closePath", ()))
    sig_flat = []
    for cont in _contours(sig_ops):
        sig_flat.extend(cont)
        sig_flat.append(("closePath", ()))
    shifted = _affine_ops(sig_flat, scale, scale, dx, 0.0)
    for cont in _contours(shifted):
        out.extend(cont)
        out.append(("closePath", ()))
    right = 0.0
    for cont in _contours(out):
        for x, _y in _contour_pts(cont):
            right = max(right, x)
    return out, max(om_w, int(math.ceil(right)) + 8)


def master_rho_longtail(cmds, width):
    """Deep-tailed initial rho.  Input is the ALREADY-slanted rho outline:
    stretch its sub-baseline half (affine on y<0 = longer sweep, unchanged
    stroke weight) and kick the deepest part left into a cursive foot."""
    ops = []
    for cont in _contours(cmds):
        out = []
        for op, args in cont:
            if op in ("moveTo", "lineTo"):
                x, y = args
                ny = y * ALT_RHO_SCALE if y < 0 else y
                kick = -SKEW * 70 * min(1.0, max(0.0, -ny / 320))
                out.append((op, (x + kick, ny)))
            else:
                pts = []
                for (x, y) in args:
                    ny = y * ALT_RHO_SCALE if y < 0 else y
                    kick = -SKEW * 70 * min(1.0, max(0.0, -ny / 320))
                    pts.append((x + kick, ny))
                out.append((op, tuple(pts)))
        out.append(("closePath", ()))
        ops.extend(out)
    return ops, width


# ---- GSUB -------------------------------------------------------------------
def is_letter_cp(cp):
    ch = chr(cp)
    if 0x370 <= cp <= 0x3FF or 0x1F00 <= cp <= 0x1FFF:
        return unicodedata.category(ch).startswith("L")
    return False


def is_punct_cp(cp):
    ch = chr(cp)
    return unicodedata.category(ch)[0] in ("P", "Z")


def dump_existing_liga(font):
    """Serialize the base GSUB liga lookup (43 rules) to fea lines, so the
    feaLib rebuild preserves it verbatim."""
    lines = []
    gsub = font["GSUB"].table
    for lu in gsub.LookupList.Lookup:
        for st in lu.SubTable:
            ligs = getattr(st, "ligatures", None)
            if not ligs:
                continue
            for first, lst in ligs.items():
                for lig in lst:
                    comp = " ".join([first] + list(lig.Component))
                    lines.append(f"sub {comp} by {lig.LigGlyph};")
    return lines


def make_fea(font):
    cmap = font.getBestCmap()
    letters, puncts = set(), set()
    for cp, gn in cmap.items():
        if is_letter_cp(cp):
            letters.add(gn)
        elif is_punct_cp(cp):
            puncts.add(gn)
    letters |= {"sigma.cursive", "sigma.medial", "rho.longtail",
                "epsilon.cursive", "theta.cursive", "pi.rho", "eta.nu"}
    letters = sorted(letters)
    lat = " ".join(letters)
    liga_rules = dump_existing_liga(font)
    liga_body = "\n    ".join(liga_rules)

    # Named lookups; registered explicitly under DFLT/grek/latn (feaLib binds
    # rules to the CURRENT script/language system only — a bare run of
    # `script` statements silently registers just the last one, which is the
    # bug that hid these features from Greek shaping the first time).
    # Feature/lookup DEFINITION order = LookupList order = HarfBuzz
    # application order: LIGA first (so ligatures consume their components
    # before any alternate eats them), then LOCL (lunate), then CALT.
    return f"""
@L = [{lat}];

lookup LIGA {{
    {liga_body}
}} LIGA;

# locl: Estienne composes Greek with the lunate sigma; modern ς input maps
# to the drawn cursive final. (locl fires for grek; Latin has no sigma.)
lookup LOCL_LUNATE {{
    sub sigma' by lunateSigma;
    sub uni03C2' by sigma.cursive;
}} LOCL_LUNATE;

lookup CALT_SIGMA {{
    # medial first (longest context), then word-final fallback
    sub @L lunateSigma' @L by sigma.medial;
    sub @L lunateSigma' by sigma.cursive;
    sub @L sigma' @L by sigma.medial;
    sub @L sigma' by sigma.cursive;
}} CALT_SIGMA;

lookup CALT_RHO_SWAP {{
    sub rho' by rho.longtail;
}} CALT_RHO_SWAP;

lookup CALT_RHO_UNDO {{
    # revert any rho preceded by a letter (no buffer-start anchor in fea,
    # so swap-then-undo expresses "word-initial only")
    sub @L rho.longtail' by rho;
}} CALT_RHO_UNDO;

lookup CALT_PI_RHO {{
    # pi+rho fused: dedicated pi.rho glyph (varpi body + cursive rho)
    sub pi rho by pi.rho;
}} CALT_PI_RHO;

lookup CALT_EPSILON_THETA {{
    sub @L epsilon' @L by epsilon.cursive;
    sub @L theta' @L by theta.cursive;
}} CALT_EPSILON_THETA;
""" + "\n".join(
        f"feature {tag} {{\n"
        + "\n".join(f"    script {s}; language dflt;\n"
                    "    lookup LIGA;" for s in ("DFLT", "grek", "latn"))
        + f"}} {tag};"
        for tag in ("liga", "clig", "rlig", "dlig", "hlig")
    ) + """

feature locl {
    script grek; language dflt;
    lookup LOCL_LUNATE;
} locl;

feature calt {
    script DFLT; language dflt;
    lookup CALT_SIGMA; lookup CALT_RHO_SWAP; lookup CALT_RHO_UNDO;
    lookup CALT_PI_RHO;
    lookup CALT_EPSILON_THETA;
    script grek; language dflt;
    lookup CALT_SIGMA; lookup CALT_RHO_SWAP; lookup CALT_RHO_UNDO;
    lookup CALT_PI_RHO;
    lookup CALT_EPSILON_THETA;
    script latn; language dflt;
    lookup CALT_SIGMA; lookup CALT_RHO_SWAP; lookup CALT_RHO_UNDO;
    lookup CALT_PI_RHO;
    lookup CALT_EPSILON_THETA;
} calt;
"""


def charstring_from_ops(top, cff, ops, width):
    pen = T2CharStringPen(width, None)
    for op, args in ops:
        if op == "closePath":
            pen.closePath()
        elif op == "moveTo":
            pen.moveTo(args)
        elif op == "lineTo":
            pen.lineTo(args)
        elif op == "curveTo":
            pen.curveTo(*args)
    return pen.getCharString(private=top.Private,
                             globalSubrs=cff.cff.GlobalSubrs)


def set_charstring(top, cff, name, cs):
    """Assign a charstring, appending for brand-new glyph names (the
    CharStrings index dict has no plain __setitem__ for new entries)."""
    cs_obj = top.CharStrings
    if getattr(cs_obj, "charStringsAreIndexed", False):
        if name in cs_obj.charStrings:
            cs_obj[name] = cs
        else:
            idx = len(cs_obj.charStringsIndex)
            cs_obj.charStrings[name] = idx
            cs_obj.charStringsIndex.append(cs)
    else:
        cs_obj.charStrings[name] = cs


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=str(ROOT / "src/fonts/grecs-roi-greek.otf"))
    ap.add_argument("--out", default=str(ROOT / "src/fonts/grecs-roi-greek-cursive.woff2"))
    args = ap.parse_args(argv)

    font = TTFont(args.base)
    cff = font["CFF "]
    top = cff.cff.topDictIndex[0]
    charstrings = top.CharStrings
    glyphset = font.getGlyphSet()
    hmtx = dict(font["hmtx"].metrics)
    order = list(font.getGlyphOrder())

    report = {"slanted": 0, "alternates": [],
              "cmap_added": {}, "cursive_masters": True,
              "handwritten_minuscules": True,
              "embolden": EMBOLDEN, "organic": ORGANIC,
              "nib_contrast": NIB_CONTRAST, "nib_thick_angle": NIB_THICK_ANGLE,
              "foot_len": FOOT_LEN,
              "attached_terminals": True, "exit_hook": True}

    # 1. every glyph becomes a slanted+corrected master (majuscules stay
    #    upright — Estienne's caps are the upright round, only the
    #    minuscule set is the cursive revival; see plan §Phase 2.1
    #    "Greek minuscule set")
    cmap0 = font.getBestCmap()
    glyph_cps: dict[str, list[int]] = {}
    for cp, gn in cmap0.items():
        glyph_cps.setdefault(gn, []).append(cp)

    def is_upper(gn):
        cps = glyph_cps.get(gn) or []
        return bool(cps) and all(
            unicodedata.category(chr(cp)) in ("Lu", "Lt") for cp in cps)

    # snapshot the ORIGINAL outlines before touching anything: composites
    # (liga_ger, omicronsigma, precomposed accents) decompose through the
    # glyphset, so capturing them first guarantees parts are captured upright
    original = {}
    for g in order:
        if g == ".notdef":
            continue
        try:
            original[g] = _rec(glyphset, g)
        except Exception as exc:
            print(f"  skip {g}: {exc}")

    for g, cmds in original.items():
        w = hmtx.get(g, (500, 0))[0]
        if g in BASE_OVERRIDES:
            # hand-drawn replacement (t_8ad4e391: π flat crossbar)
            ops, nw = build_override(BASE_OVERRIDES[g], g)
            charstrings[g] = charstring_from_ops(top, cff, ops, nw)
            hmtx[g] = (nw, 0)
            report.setdefault("overrides", []).append(g)
            report["slanted"] += 1
            continue
        ops, nw = build_master(cmds, w, g, upright=is_upper(g))
        charstrings[g] = charstring_from_ops(top, cff, ops, nw)
        hmtx[g] = (nw, 0)
        report["slanted"] += 1

    # 2. hand-drawn alternate masters (same ductus so they share ink)
    lunate_built = None
    for name, drawer in ALTERNATES.items():
        # t_dce75f19: the even-odd lunate has no baked lean — slant it.
        # Restored final ς already has ductus lean in the path; a second
        # _slant_ops would double-italic it.
        if name == "lunateSigma":
            ops, w = build_override(drawer, name)
        elif name in SKIP_HANDWRITTEN:
            ops, w = drawer()
            slanted = []
            for cont in _contours(ops):
                slanted.extend(_slant_ops(cont))
                slanted.append(("closePath", ()))
            ops = slanted
            right = 0.0
            for cont in _contours(ops):
                for x, _y in _contour_pts(cont):
                    right = max(right, x)
            w = max(w, int(math.ceil(right)) + 8)
        else:
            ops, w = drawer()
            ops = handwritten_body(ops, name)
        if name not in order:
            order.append(name)
        set_charstring(top, cff, name, charstring_from_ops(top, cff, ops, w))
        hmtx[name] = (w, 0)
        report["alternates"].append(name)
        if name == "lunateSigma":
            lunate_built = ops

    # 3. rho.longtail (from the freshly slanted rho outline)
    rho_cmds = _rec(font.getGlyphSet(), "rho")
    rho_w = hmtx["rho"][0]
    ops, w = master_rho_longtail(rho_cmds, rho_w)
    if "rho.longtail" not in order:
        order.append("rho.longtail")
    set_charstring(top, cff, "rho.longtail",
                   charstring_from_ops(top, cff, ops, w))
    hmtx["rho.longtail"] = (w, 0)
    report["alternates"].append("rho.longtail")

    # t_dce75f19: compact -ος (scan λόγος). Gazis side-by-side o+C is two
    # x-height letters; Estienne nests a small lunate on the omicron.
    if lunate_built is not None and "omicron" in hmtx and "omicronsigma" in hmtx:
        os_ops, os_w = compose_os_ligature(
            _rec(font.getGlyphSet(), "omicron"), hmtx["omicron"][0],
            lunate_built)
        set_charstring(top, cff, "omicronsigma",
                       charstring_from_ops(top, cff, os_ops, os_w))
        hmtx["omicronsigma"] = (os_w, 0)
        report.setdefault("overrides", []).append("omicronsigma")

    font.setGlyphOrder(order)
    font["hmtx"].metrics = hmtx
    font["maxp"].numGlyphs = len(order)
    try:
        charset = list(top.charset)
        for g in order:
            if g not in charset:
                charset.append(g)
        top.charset = charset
        top.encoding = charset
    except Exception as exc:
        print("charset note:", exc)

    # 4. cmap: lunate sigma codepoint -> new master; close the keraia gap
    #    (corpus elisions use U+02BC; the base derivative only mapped U+2019,
    #    so these 19 corpus words rendered tofu upstream too)
    for t in font["cmap"].tables:
        if t.isUnicode():
            t.cmap[0x03F2] = "lunateSigma"
            t.cmap[0x02BC] = "quoteright"     # greek keraia = right quote
            t.cmap[0x02BF] = "quoteright"     # greek koronis-ish fallback
    report["cmap_added"]["U+03F2"] = "lunateSigma"
    report["cmap_added"]["U+02BC"] = "quoteright (keraia — closes base tofu)"

    # 5. GSUB: drop the inherited table and rebuild everything (liga + locl
    #    + calt) from one fea source -> lookup indices are deterministic and
    #    application order (liga -> locl -> calt) is explicit.
    liga_fea = make_fea(font)
    if "GSUB" in font:
        del font["GSUB"]
    addOpenTypeFeaturesFromString(font, liga_fea)

    # 6. naming + OFL attribution
    ps = "GrecsRoiGreekCursive-Regular"
    for rec in font["name"].names:
        if rec.nameID in (1, 16):
            rec.string = "GrecsRoi Greek Cursive"
        elif rec.nameID == 4:
            rec.string = "GrecsRoi Greek Cursive Regular"
        elif rec.nameID == 6:
            rec.string = ps
        elif rec.nameID == 3:
            rec.string = f"1.003;GDR;{ps}"
        elif rec.nameID == 0:
            rec.string = (
                "Derived from GFS Gazis (c) Greek Font Society, OFL 1.1. "
                "Grecs du Roi Phase 2.1 slanted cursive masters: slant "
                "transformation with handwritten minuscule ductus "
                "(broad-nib stroke contrast, organic cubics, attached terminals), upright "
                "polytonic marks, hand-drawn positional alternates "
                "(locl/calt). Reserved Font Name 'GFS Gazis' is not used."
            )
        elif rec.nameID == 8:
            rec.string = "Greek Font Society (derivative: Grecs du Roi project)"
        elif rec.nameID == 9:
            rec.string = "George D. Matthiopoulos; Grecs du Roi cursive masters"

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    font.flavor = "woff2"
    font.save(str(out))
    print(f"wrote {out} ({out.stat().st_size} bytes)")
    font.flavor = None
    otf = out.with_suffix(".otf")
    font.save(str(otf))
    print(f"wrote {otf} ({otf.stat().st_size} bytes)")
    meta = out.with_suffix(".masters.json")
    meta.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")
    print(f"masters: slanted={report['slanted']} "
          f"alternates={report['alternates']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
