#!/usr/bin/env python3
"""P3b (t_79c78fd6): generic exemplar-averaged master tracer.

Generalises tools/revival_trace_alpha.py (P3a pilot, which stays untouched
as the alpha record) to any glyph with >=5 exemplars in
revival/exemplars/<gname>/. Tail-fragment merge, mark exclusion, potrace
parameters, winding normalisation and sidebearings are imported UNCHANGED
from the pilot module.

Two vertical-scaling classes, per METRICS.md ("exemplar medians scaled to
the same x-height") and the approved P3a standard:

  class A (x-height class: the letter's body top IS the x-height):
      every exemplar body is normalised top..baseline -> frozen xHeight
      (exactly the pilot's canonical_vote). Required because per-crop
      body_top under-reads round/faint tops (theta ~14px vs true ~37):
      normalising per crop and voting averages that noise out.

  class B (tall class / ascender-zone letters: sigma.final lambda delta
      beta xi gamma ...): a SINGLE per-letter constant scale, 1 ICDAR px
      = 1000/147 upm (METRICS physical scale). The letter keeps its true
      height above the x-height; the corpus x-height and the exemplar
      crops share one pixel scale, so no normalisation is allowed here
      (squashing delta to x-height would erase the class the P2 reviews
      fought over).

Classification is measured from the exemplars (median body / corpus xh
42px); override with --class A|B when the material disagrees with the
letter (e.g. tau with fused accents). Zone rule: masters must stay inside
[-211 .. +565] upm; a measured exception is printed and must be recorded
in the letter's qa-evidence dir.

Usage:
    python3 tools/revival_trace.py <gname> [--class A|B] [--unicode 0x3BF] [--dry]
Writes the glyph into revival/ufo/GrecsDuRoi.ufo and
qa-evidence/revival/<gname>/consensus_vote.png; prints geometry facts.
Afterwards run tools/revival_specimen.py <gname> for the standing evidence.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np
import ufoLib2

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo_paths import EVIDENCE, ROOT  # noqa: E402
import revival_specimen as rs  # noqa: E402
import revival_trace_alpha as ta  # noqa: E402

UFO_PATH = ROOT / "revival/ufo/GrecsDuRoi.ufo"
VOTE_BODY_H = ta.VOTE_BODY_H
CORPUS_XH_PX = 42.0                       # METRICS.md derivation
UPM_PER_ICDAR_PX = 1000.0 / 147.0         # METRICS.md frozen mapping

UNICODE = {
    "alpha": 0x03B1, "beta": 0x03B2, "gamma": 0x03B3, "delta": 0x03B4,
    "epsilon": 0x03B5, "zeta": 0x03B6, "eta": 0x03B7, "theta": 0x03B8,
    "iota": 0x03B9, "kappa": 0x03BA, "lambda": 0x03BB, "mu": 0x03BC,
    "nu": 0x03BD, "xi": 0x03BE, "omicron": 0x03BF, "pi": 0x03C0,
    "rho": 0x03C1, "sigma": 0x03C3, "sigma.final": 0x03C2,
    "tau": 0x03C4, "upsilon": 0x03C5, "phi": 0x03C6, "chi": 0x03C7,
    "psi": 0x03C8, "omega": 0x03C9,
}


FOOT_BASELINE = {"tau"}   # letters whose body ends in a footed stem ON the
                          # baseline; the heel heuristic would lock onto the
                          # heavy crossbar instead of the foot

# Letters whose punches break into many stroke fragments at threshold 128
# (eta's thin h-shaped skeleton): the largest-CC body extraction keeps only
# one stem. Fuse mode rebuilds the body from ALL ink CCs in the letter's
# column band: a softer threshold + closing bridges hairline breaks, and CCs
# entirely above the mark-floor (baseline - markBottom) are excluded so
# detached breathings/accents never enter the vote.
FRAGILE = {"eta"}        # demonstrated 2026-12-10: eta's h-skeleton breaks
                          # into stems at thresh 128; add more only with CC
                          # evidence (do NOT guess per-letter)
FUSE_INK_T = 180          # same binarisation crop_engine uses
MARK_FLOOR_UPM = 446      # METRICS markBottom: ink entirely above baseline +
                          # this is a diacritic, never part of the body


def body_fn(gname):
    """(fn(png_path) -> bool mask, name). Largest-CC + tail (P3a pilot) by
    default; column-band fuse for the FRAGILE letters."""
    if gname in FRAGILE:
        def fuse(png_path):
            im = cv2.imread(str(png_path), cv2.IMREAD_GRAYSCALE)
            if im is None:
                raise SystemExit(f"unreadable exemplar {png_path}")
            ink = (im < FUSE_INK_T).astype(np.uint8)
            ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE,
                                   np.ones((3, 3), np.uint8))
            n, lab, st, _ = cv2.connectedComponentsWithStats(ink, 8)
            if n < 2:
                raise SystemExit(f"no ink in {png_path}")
            areas = {i: st[i, 4] for i in range(1, n)}
            bi = max(areas, key=areas.get)
            ys = np.where(ink.any(axis=1))[0]
            bottom = int(ys[-1])
            # measured on eta 2026-12-10: accents sit entirely above the
            # corpus x-height row; no letter body floats wholly above it
            # (the frozen markBottom zone floor UNDER-reads real breathings,
            # letting one leak into the first eta master).
            mark_top = bottom - int(CORPUS_XH_PX) - 1
            cx = st[bi, 0] + st[bi, 2] / 2
            band = max(24, st[bi, 2] + 8)
            keep = np.zeros(ink.shape, bool)
            for i in range(1, n):
                if areas[i] < 6:
                    continue
                x, y, w, h = st[i, :4]
                if y + h <= mark_top:          # detached accent/breathing
                    continue
                if abs(x + w / 2 - cx) > band:  # fused neighbour/hyphen
                    continue
                keep |= (lab == i)
            return keep
        return fuse, "fuse"
    return None, "largestCC"


def baseline_fn(gname):
    """(fn(mask) -> baseline row, name). Default = heel heuristic;
    foot mode for stem-footed letters; fuse-mode letters are flat-bottomed
    (their ink bottom IS the baseline - the fragments reach it directly)."""
    if gname in FOOT_BASELINE or gname in FRAGILE:
        def foot(mask):
            ys = np.where(mask.any(axis=1))[0]
            return int(ys[-1])
        return foot, "foot"
    return rs.body_baseline, "heel"


def classify(gname):
    """('A'|'B', median body height in ICDAR px). Class B = the exemplar
    median body exceeds the corpus x-height -> tall-zone letter, physical
    scale, no per-crop normalisation."""
    _, med = exemplar_stats(gname)
    return ("B" if med / CORPUS_XH_PX > 1.05 else "A"), med


def iou_frame(gname, vote_h=640):
    """Class-aware evidence frame for tools/revival_specimen.py.

    Returns (klass, display_fixed_scale, norm_fn, master_scale):
      display_fixed_scale: px per ICDAR px for exemplar tiles (class B),
        so tiles share the master's display scale PX_PER_UPM exactly
        (1 ICDAR px = 1000/147 upm = 0.2*1000/147 display px); None ->
        per-crop x-height normalisation (class A, P3a rule).
      norm_fn / master_scale: the same contract for agreement_iou, with
        vote px at vote_h; None -> P3a default behaviour.
    """
    import revival_specimen as rs_
    klass, med = classify(gname)
    bfn, _ = baseline_fn(gname)
    bodyfn, _ = body_fn(gname)
    if klass == "A":
        return "A", None, None, None, bfn, bodyfn
    disp = rs_.PX_PER_UPM * (1000.0 / 147.0)

    def norm_fn(mask):
        base = bfn(mask)
        f = vote_h / med
        big = scale_mask(mask, f)
        return big, int(round(base * f)), \
            int(round(rs_.body_left_edge(mask) * f))

    f = vote_h / med
    return "B", disp, norm_fn, f / UPM_PER_ICDAR_PX, bfn, bodyfn


def exemplar_stats(gname):
    """(list of (mask, base_row, body_h), median body height in ICDAR px)."""
    bfn, _ = baseline_fn(gname)
    tfn, _ = body_fn(gname)
    tfn = tfn or ta.traceable_body
    items = []
    for p in sorted((ROOT / "revival/exemplars" / gname).glob("*.png")):
        keep = tfn(p)
        base = bfn(keep)
        top = rs.body_top(keep)
        items.append((keep, base, max(1, base - top)))
    if len(items) < 5:
        raise SystemExit(f"{gname}: {len(items)} exemplars (need >=5)")
    return items, float(np.median([h for _, _, h in items]))


def paste_vote(bodies, base_rows, w=None, base_row=None):
    """Align bodies on median left edge + shared baseline; return mean vote."""
    left_med = np.median([int(np.where(b.any(axis=0))[0][0]) for b in bodies])
    w = w or int(max(b.shape[1] for b in bodies) + 160)
    h = 2 * VOTE_BODY_H + 400
    base_row = base_row or 200 + VOTE_BODY_H
    acc = np.zeros((h, w), np.float32)
    for big, bb in zip(bodies, base_rows):
        dx = int(round(left_med - int(np.where(big.any(axis=0))[0][0])))
        dy = int(round(base_row - bb))
        xs0, ys0 = max(0, dx), max(0, dy)
        xs1, ys1 = min(w, dx + big.shape[1]), min(h, dy + big.shape[0])
        if xs1 > xs0 and ys1 > ys0:
            src = big[ys0 - dy:ys1 - dy, xs0 - dx:xs1 - dx]
            acc[ys0:ys1, xs0:xs1] += src
    return acc / len(bodies), base_row


def scale_mask(mask, s):
    return cv2.resize((mask * 255).astype(np.uint8),
                      (max(1, round(mask.shape[1] * s)),
                       max(1, round(mask.shape[0] * s))),
                      interpolation=cv2.INTER_AREA) > 127


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("gname")
    ap.add_argument("--class", dest="klass", choices="AB", default=None)
    ap.add_argument("--unicode", type=lambda s: int(s, 0), default=None)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    gname = a.gname
    uni = a.unicode if a.unicode is not None else UNICODE.get(gname)
    if uni is None:
        raise SystemExit(f"no unicode mapping for {gname}; pass --unicode")

    upm = rs.load_metrics()
    items, med = exemplar_stats(gname)
    ratio = med / CORPUS_XH_PX
    klass = a.klass or ("B" if ratio > 1.05 else "A")

    if klass == "A":
        # pilot method: per-crop body -> VOTE_BODY_H; back-scale to upm xh
        bodies = []
        bases = []
        for keep, base, hgt in items:
            s = VOTE_BODY_H / hgt
            bodies.append(scale_mask(keep, s))
            bases.append(base * s)
        vote, base_row = paste_vote(bodies, bases)
        scale = upm["xHeight"] / VOTE_BODY_H       # upm per vote px
    else:
        # physical method: one constant scale, px -> upm via frozen em
        f = VOTE_BODY_H / med                       # vote px per ICDAR px
        bodies = [scale_mask(k, f) for k, _, _ in items]
        bases = [b * f for _, b, _ in items]
        vote, base_row = paste_vote(bodies, bases)
        scale = UPM_PER_ICDAR_PX / f                # upm per vote px

    ev = EVIDENCE / "revival" / gname
    ev.mkdir(parents=True, exist_ok=True)
    span = int(ratio * VOTE_BODY_H * 0.85) + 30
    crop = slice(max(0, base_row - span), base_row + span)
    cv2.imwrite(str(ev / "consensus_vote.png"),
                (255 - 255 * np.clip(vote[crop], 0, 1)).astype(np.uint8))

    contours_r = ta.potrace_vote(vote, base_row)
    big_enough = [c for c in contours_r
                  if abs(ta.area(c)) >= (ta.TURD_PX * 2) ** 2]
    upm_c = ta.upm_contours(big_enough, scale, base_row)
    pts = [p for c in upm_c for p in ([c[0]] + [s[-1] for s in c[1]])]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    ink_w, ink_top, ink_bot = max(xs) - min(xs), max(ys), min(ys)
    sb = upm["sidebearingMedian"]
    advance = round(ink_w + 2 * sb)
    zone = ""
    if ink_top > upm["ascenderZoneP90"] or ink_bot < -upm["descenderDeepP90"]:
        zone = "  ZONE EXCEPTION (frozen zone -211..565)"
    print(f"{gname}: class {klass} (median body {med:.0f}px = {ratio:.2f} xh), "
          f"contours {len(upm_c)}, ink w {ink_w:.0f} top {ink_top:.0f} "
          f"bot {ink_bot:.0f}, advance {advance}, lsb {sb}{zone}")
    if a.dry:
        print("(dry run: UFO untouched)")
        return

    font = ufoLib2.Font.open(str(UFO_PATH))
    g = font.newGlyph(gname) if gname not in font else font[gname]
    g.clear()
    g.unicode = uni
    g.width = advance
    pen = g.getPen()
    ox = sb - min(xs)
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
