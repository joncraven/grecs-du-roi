#!/usr/bin/env python3
"""P3b (t_79c78fd6): generic exemplar-averaged master tracer.

Generalises tools/revival_trace_alpha.py (P3a pilot, untouched as the alpha
record) to any glyph with >=5 exemplars in revival/exemplars/<gname>/.
Potrace parameters, winding normalisation and sidebearings are imported
UNCHANGED from the pilot module.

Two vertical-scaling classes, per METRICS.md and the approved P3a standard:

  class A (x-height class): every exemplar body is normalised
      top..baseline -> frozen xHeight (the pilot's canonical_vote), so
      per-crop body_top under-reads average out in the vote.

  class B (tall-zone letters, median body > corpus x-height 42 px:
      sigma.final lambda delta beta xi tau eta ...): a SINGLE per-letter
      constant physical scale (1 ICDAR px = 1000/147 upm). The letter
      keeps its true height above x-height - squashing these would erase
      the height feature that is their identity.

Classification is MEASURED (median body / 42 px); zone rule: masters stay
in [-211 .. +565] upm, exceptions printed + recorded in the letter's qa dir.

Per-letter extraction policies (each justified by the CC dumps logged in
the card handoff, never by taste):
  eta   fuse mask: the h-skeleton breaks into stems at thresh 128 (largest
        CC kept one stem -> master 60 upm wide). thresh 180 + closing +
        mark-floor at the x-height row (GT words ἡ ἡ ἡ καὶ ἡ: every crop
        carries a detached breathing; measured always fully above base-42).
  tau   foot baseline: the heel heuristic locks onto the heavy crossbar and
        split the tau set into a false 29/79 px bimodal; the stem foot IS
        the baseline (GT template-match NCC 1.000 inside τ-words proves the
        set is true taus despite free-naming drift).
  rho   tail-chain: bowl is one solid CC at 128 but the tail leaves it in
        fragments that swing LEFT of the bowl x-band; merge with a 5 px
        vertical bridge, anchor the vote on the bowl's stable RIGHT edge,
        and below the baseline use a relaxed majority (tail depth varies
        genuinely punch to punch; 1/2 amputates to the shallowest). The
        evidence frame MUST use the same baseline function for the tiles
        (profile: bowl bottom) or every tile mis-registers vertically.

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
    "Alpha": 0x0391, "Beta": 0x0392, "Gamma": 0x0393, "Delta": 0x0394,
    "Epsilon": 0x0395, "Zeta": 0x0396, "Eta": 0x0397, "Theta": 0x0398,
    "Iota": 0x0399, "Kappa": 0x039A, "Lambda": 0x039B, "Mu": 0x039C,
    "Nu": 0x039D, "Xi": 0x039E, "Omicron": 0x039F, "Pi": 0x03A0,
    "Rho": 0x03A1, "Sigma": 0x03A3, "Tau": 0x03A4, "Upsilon": 0x03A5,
    "Phi": 0x03A6, "Chi": 0x03A7, "Psi": 0x03A8, "Omega": 0x03A9,
}

_INV_SLOTS = None


def inventory_slot(gname):
    """John 1 slot dict, or None. Capitals live in cap-<Name>/ on this
    case-insensitive volume; titling in <Name>.titling/. Never glob
    revival/exemplars/<gname> for a capital — it aliases the minuscule."""
    global _INV_SLOTS
    if _INV_SLOTS is None:
        import json
        inv = json.loads((ROOT / "revival/inventory/john1.json").read_text())
        _INV_SLOTS = {s["gname"]: s for s in inv["slots"]}
    return _INV_SLOTS.get(gname)


def exemplar_pngs(gname):
    slot = inventory_slot(gname)
    if slot and slot.get("exemplars"):
        paths = [ROOT / p for p in slot["exemplars"]]
        return [p for p in paths if p.is_file()]
    return sorted((ROOT / "revival/exemplars" / gname).glob("*.png"))


def evidence_key(gname):
    """qa-evidence/revival/<key>/ — use the exemplar folder name so
    capitals (Alpha) do not collide with minuscules (alpha) on APFS."""
    slot = inventory_slot(gname)
    if slot and slot.get("exemplars"):
        return Path(slot["exemplars"][0]).parent.name
    return gname


def unicode_for(gname, override=None):
    """cmap codepoint, or None for .titling (same letter as the capital;
    encoding both would collide). Inventory unicode is the display letter."""
    if override is not None:
        return override
    if ".titling" in gname:
        return None
    if gname in UNICODE:
        return UNICODE[gname]
    slot = inventory_slot(gname)
    if slot and slot.get("unicode"):
        return ord(slot["unicode"][0])
    return None


# policies (see module docstring)
# FUSE: punch skeletons that BREAK into stems/arch fragments at thresh 128
# (eta's h, mu's three-stem-and-arches): largest-CC keeps one fragment.
# thresh 180 + closing bridges the hairline breaks; the x-height-row mark
# floor excludes detached breathings (GT words prove every eta/rho crop
# carries one; measured always fully above base-42 px).
# gamma: the shoulder->tail hairline is faint ink (profiles: 2-4px rows
# across all 5 punches); at thresh 128 the letter breaks into 2-4 CCs and
# the largest-CC body is a fragment -> bimodal baseline anchors (body h
# 34 vs 58-62 px). thresh 180 + 3px close bridges the hairline: every
# punch fuses to ONE CC spanning rows 0..~65 (measured, see card).
# beta: same failure at 128 on 001 (7 CCs - bowl arcs and stem fragment)
# -> bimodal anchors, master-vs-exemplar IoU 0.027..0.404. thresh 180 +
# 3px close fuses one CC (a1203..2207) on ALL 6 punches (measured).
FUSE = {
    "eta", "mu", "gamma", "beta", "xi", "chi",
    # P3c capitals: largest-CC at 128 keeps the interior bar (Theta) or
    # splits the ring (Omicron/Omega/Phi). thresh 180 + 3px close is the
    # same fuse measured on minuscule theta/beta.
    "Theta", "Omicron", "Omega", "Phi", "Alpha", "Beta",
    "Omicron.titling", "Omega.titling", "Alpha.titling", "Phi.titling",
    # P3c KO (t_46cd680d): re-gated Kappa/Mu/Upsilon traced as bare stems
    # (ink w 143, IoU 0.11-0.14 vs the clean K/M/Y punches the seed gate
    # selected) — at thresh 128 the faint diagonal arms leave the largest
    # CC (specimen tiles 4-8 stem-only). thresh 180 + 3px close is the
    # same fuse measured on minuscule kappa/mu/upsilon.
    "Kappa", "Mu", "Upsilon", "Lambda", "Nu", "Eta", "Pi",
    # Tau.titling: the title-bar right tip is faint ink; the vote lost it
    "Tau.titling", "Lambda.titling",
}
FUSE_INK_T = 180


def fuse_theta(png_path):
    """theta: the thin ring arcs are faint (min px 37..87 -> at thresh 128
    the ring breaks into 3-6 stem fragments, largest CC = 1/3 of the
    letter, body anchors bimodal). thresh 180 + 3px close fuses the ring
    to ONE CC (measured a260..390 spanning the crop body on all 12); the
    keep rule is bbox-objective, not a band: keep a fragment only if its
    bbox INTERSECTS the ring bbox (dilated 2px) - excludes the corner
    mark at cols 0..2 (001-003) and left-neighbour slivers at cols 0..5
    (004/005/009-012) while keeping genuine arc pieces overlapping the
    ring columns (007 a14@r29..33c2..10)."""
    im = cv2.imread(str(png_path), cv2.IMREAD_GRAYSCALE)
    if im is None:
        raise SystemExit(f"unreadable exemplar {png_path}")
    ink = (im < FUSE_INK_T).astype(np.uint8)
    ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink, 8)
    if n < 2:
        raise SystemExit(f"no ink in {png_path}")
    areas = {i: int(st[i, 4]) for i in range(1, n)}
    bi = max(areas, key=areas.get)
    bx, by, bw, bh = st[bi, :4]
    keep = np.zeros(ink.shape, bool)
    keep[max(0, by - 2):by + bh + 2, max(0, bx - 2):bx + bw + 2] = True
    return (ink.astype(bool)) & keep


# THETA_BBOX: letters whose crop neighbours sit in the left margin band and
# whose identity arcs are faint - use the bbox-intersection fuse.
THETA_BBOX = {"theta"}
# (mu stays on the heel baseline: its clean punches carry a first-stem tail
# below the baseline; the pilot heel rule stops at the strong stem row.)
FOOT_BASELINE = {"eta", "tau", "theta", "Theta", "Tau", "Eta"}   # flat-bottomed: ink bottom = baseline
# theta: the fused ring sits flat on the baseline (ring bottom = baseline),
# so ink-bottom anchoring registers the interior bar at a stable relative
# height across punches (heel heuristic read the ring arcs as a tail ->
# bar smeared, master came out counter-empty 'q').
# rho: the PILOT extraction is right (bowl is one solid CC; tail fragments
# merge with the pilot's tail rule), but the 1/2 majority breaks the tail
# into dots (tail wobble +/-1 px across punches drops the vote to 0.4-0.6)
# and the tail is vision-confirmed CONTINUOUS on all 7 punches. Fix =
# relaxed majority BELOW the baseline (only tail ink lives there; breath-
# ings are above): black-ink convention, ink where vote >= 3/7 below the
# baseline row. ISLAND_MIN_UM2 then drops trace residue below a real
# stroke footprint (thinnest stroke ~27 upm wide; residue measured
# 223..587 upm2). Resulting tail depth -262 is vision-confirmed authentic
# on the punches -> recorded zone exception (frozen zone -211).
MAJ_BELOW = {"rho": 3 / 7}
# zeta: 12 punches are a thin S; 1/2 majority splits the mid-stroke
# (vote raster is one curve, measured) into two contours. 0.30 is the
# first threshold that leaves a single stroke on the consensus vote.
MAJ_INK = {"zeta": 0.30,
           # Epsilon (t_46cd680d): after the IoU-outlier cull the 3 thin arms
           # of the E wobble under the 1/2 majority (master ink w halved
           # 340->171); 0.35 restores the full-width arms (same class as
           # zeta's thin S).
           "Epsilon": 0.35}
# theta: the interior dot/bar is on EVERY vision-QC'd punch (all 12 crops
# carry an enclosed counter) but wobbles +/-1 ICDAR px, so its per-pixel
# vote tops out at 0.42 < the 1/2 majority and the master came out an
# empty-counter 'o'. Objective plateau: inside the counter hole, pixels at
# vote >=0.35 are exactly 3109 and >=0.40 the SAME 3109 (measured) - the
# consensus dot. MAJ_HOLE@0.35 lands mostly edge-adjacent to the ring wall
# (this face's bar FUSES with the lower-left ring arc, ASCII dumps of the
# punches), so the net effect is the authentic fused-bar wall, not a
# floating dot; the counter (c2, -8197 upm2 vs bare-vote 8900) survives.
# Island floor stays DEFAULT 2000: the only 1000..2000 contour measured
# (1508 upm2, x191..240 y-9..39) is the bar's protruding end separated by
# +/-1px punch wobble in the vote (MORPH_CLOSE cannot bridge 161+px
# without filling the counter) -> dropped as a floating sliver; the loss
# is a terminal detail, the floating island would be a defect.
MAJ_HOLE = {"theta": 0.35, "beta": 0.35, "Theta": 0.35, "Omicron": 0.35, "Beta": 0.35}
# beta: with the two bowls' counters the vote MERGED them into one hole
# (a1997 @upm y50..425) - the bowl junction stroke is thin ink wobbling
# +/-1px, same failure class as theta's bar; MAJ_HOLE re-adds it and
# re-splits the counters (checked: hole census 2 after fill).
ISLAND_MIN_UM2_DEFAULT = 2000
# kappa: punches are fully connected (vision sweep of all 9), but the thin
# DIAGONAL arm wobbles +/-1-2 ICDAR px across punches, so the averaged vote
# dips under 1/2 near the arm tip and the traced master came out with the
# arm as a detached island (contours at y 191..286 vs body -7..223; the
# gap runs diagonally - the boxes even overlap vertically). Fix: MORPH_CLOSE
# the binarised ink with the SMALLEST square kernel (searched 3..161 vote
# px, ~1..72 upm) that leaves the foreground ONE connected component -
# objective, no magic constant. Flagged thin-diagonal letters only; if no
# size connects, keep the unclosed ink and let the reviewer see the dots.
CLOSE_VOTE = {
    "kappa", "lambda", "chi", "pi", "theta", "gamma", "zeta",
    "Kappa", "Lambda", "Chi", "Upsilon", "Alpha",
    "Lambda.titling", "Upsilon.titling", "Upsilon",
}


def fill_counter_hole(ink, vote, majh):
    """Inside every enclosed counter HOLE of the 1/2-majority ink, re-add
    pixels whose vote >= majh (plurality consensus mark, e.g. theta's
    wobbling dot). Holes = background CCs not touching the raster border."""
    ink8 = ink.astype(np.uint8)
    bg = 1 - ink8
    n, lab, st, _ = cv2.connectedComponentsWithStats(bg, 8)
    h, w = bg.shape
    out = ink.copy()
    added = 0
    for i in range(1, n):
        x, y, cx, cy, a = st[i]
        if a < 50 or x <= 0 or y <= 0 or x + cx >= w or y + cy >= h:
            continue                       # border background, not a hole
        m = (lab == i) & (vote >= majh)
        added += int(m.sum())
        out |= m
    print(f"counter-hole fill @maj {majh}: +{added}px inside holes")
    return out


def register_align(bodies, bases):
    """Register body crops to the median-area crop by max-integer-shift
    ink intersection (FFT cross-correlation - objective, no thresholds).
    Returns re-cropped shifted bodies + corrected base rows. Used for
    ALIGN_NCC letters where per-crop scaling amplifies punch jitter and
    the 1/2 majority smears thin consensus marks (theta's bar)."""
    crops, cropped_bases = [], []
    for b, bs in zip(bodies, bases):
        ys, xs = np.where(b.any(axis=1))[0], np.where(b.any(axis=0))[0]
        y0, y1, x0, x1 = ys[0], ys[-1], xs[0], xs[-1]
        crops.append(b[y0:y1 + 1, x0:x1 + 1].astype(np.float32))
        cropped_bases.append(bs - y0)
    order = sorted(range(len(crops)), key=lambda i: crops[i].sum())
    ri = order[len(order) // 2]
    ref = crops[ri]
    H = max(c.shape[0] for c in crops) + ref.shape[0]
    W = max(c.shape[1] for c in crops) + ref.shape[1]
    F = np.fft.rfft2(ref, (H, W))
    out, obases = [], []
    for c, bs in zip(crops, cropped_bases):
        G = np.fft.rfft2(c, (H, W))
        cc = np.fft.irfft2(G * np.conj(F), (H, W))
        dy, dx = np.unravel_index(np.argmax(cc), cc.shape)
        dy = dy - H if dy > H // 2 else dy
        dx = dx - W if dx > W // 2 else dx
        big = np.zeros((H, W), np.float32)
        rs0, cs0 = ref.shape[0] // 2, ref.shape[1] // 2
        r0, c0 = rs0 + dy, cs0 + dx
        r1, c1 = r0 + c.shape[0], c0 + c.shape[1]
        big[max(0, r0):min(H, r1), max(0, c0):min(W, c1)] = \
            c[max(0, -r0):c.shape[0] - max(0, r1 - H),
              max(0, -c0):c.shape[1] - max(0, c1 - W)]
        ys, xs = np.where(big.any(axis=1))[0], np.where(big.any(axis=0))[0]
        out.append(big[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1] > 0.5)
        obases.append(bs + dy - ys[0] + rs0 if False else bs + dy)
        # base bookkeeping: crop content moved down by dy inside the ref
        # frame anchored at ref bbox top; paste_vote re-anchors on base,
        # so express the new base in the NEW crop's row frame.
        obases[-1] = cropped_bases[len(out) - 1] + dy - ys[0] + rs0 \
            if False else bs + dy
    # recompute cleanly: new base = old base + dy, then re-expressed after
    # the final bbox re-crop (rows above content trimmed by ys0_new-...).
    return out, obases


def close_to_single(ink):
    """Smallest square MORPH_CLOSE kernel leaving ink one CC; None if the
    ink is already single, 'fail' if nothing connects it."""
    ink8 = ink.astype(np.uint8)
    n0, _ = cv2.connectedComponents(ink8, 8)
    if n0 <= 2:
        return None
    for L in range(3, 162, 2):
        k = np.ones((L, L), np.uint8)
        closed = cv2.morphologyEx(ink8, cv2.MORPH_CLOSE, k)
        n, _ = cv2.connectedComponents(closed, 8)
        if n <= 2:
            return L
    return "fail"


def fuse_body(png_path):
    im = cv2.imread(str(png_path), cv2.IMREAD_GRAYSCALE)
    if im is None:
        raise SystemExit(f"unreadable exemplar {png_path}")
    ink = (im < FUSE_INK_T).astype(np.uint8)
    ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink, 8)
    if n < 2:
        raise SystemExit(f"no ink in {png_path}")
    areas = {i: int(st[i, 4]) for i in range(1, n)}
    bi = max(areas, key=areas.get)
    ys = np.where(ink.any(axis=1))[0]
    mark_top = int(ys[-1]) - int(CORPUS_XH_PX) - 1
    cx = st[bi, 0] + st[bi, 2] / 2
    band = max(24, int(st[bi, 2]) + 8)
    keep = np.zeros(ink.shape, bool)
    for i in range(1, n):
        if areas[i] < 6:
            continue
        x, y, w, h = st[i, :4]
        if y + h <= mark_top:            # detached accent/breathing
            continue
        if abs(x + w / 2 - cx) > band:   # fused neighbour / hyphen
            continue
        keep |= (lab == i)
    return keep


def body_fn(gname):
    """(fn(png)->mask | None, name). None = P3a largest-CC + tail."""
    if gname in FUSE:
        return fuse_body, "fuse"
    if gname in THETA_BBOX:
        return fuse_theta, "fuse-bbox"
    return None, "largestCC+tail"


def baseline_fn(gname):
    """fn(mask) -> baseline row. Policy letters get stable definitions;
    default = pilot heel heuristic."""
    if gname in FOOT_BASELINE:
        def foot(mask):
            ys = np.where(mask.any(axis=1))[0]
            return int(ys[-1])
        return foot
    return rs.body_baseline


def classify(gname):
    """('A'|'B', median body height in ICDAR px)."""
    _, med = exemplar_stats(gname)
    return ("B" if med / CORPUS_XH_PX > 1.05 else "A"), med


def exemplar_stats(gname):
    """(list of (mask, base_row, body_h), median body height in ICDAR px).
    body_h = baseline - stable top (arch top for profile letters, else the
    shared body_top heuristic - the same anchors the vote pastes on)."""
    bfn = baseline_fn(gname)
    tfn = body_fn(gname)[0] or ta.traceable_body
    items = []
    for p in exemplar_pngs(gname):
        keep = tfn(p)
        base = bfn(keep)
        top = rs.body_top(keep)
        items.append((keep, base, max(1, base - top)))
    if len(items) < 5:
        raise SystemExit(f"{gname}: {len(items)} exemplars (need >=5)")
    return items, float(np.median([h for _, _, h in items]))


def scale_mask(mask, s):
    return cv2.resize((mask * 255).astype(np.uint8),
                      (max(1, round(mask.shape[1] * s)),
                       max(1, round(mask.shape[0] * s))),
                      interpolation=cv2.INTER_AREA) > 127


def paste_vote(bodies, base_rows, align="left", w=None, base_row=None):
    """Align bodies on median anchor edge (left, or right for stable-right
    letters) + shared baseline; return (mean vote, base row)."""
    if align == "right":
        anchors = [int(np.where(b.any(axis=0))[0][-1]) for b in bodies]
    else:
        anchors = [int(np.where(b.any(axis=0))[0][0]) for b in bodies]
    a_med = np.median(anchors)
    w = w or int(max(b.shape[1] for b in bodies) + 160)
    h = 2 * VOTE_BODY_H + 400
    base_row = base_row or 200 + VOTE_BODY_H
    acc = np.zeros((h, w), np.float32)
    for big, bb, a in zip(bodies, base_rows, anchors):
        dx = int(round(a_med - a))
        dy = int(round(base_row - bb))
        xs0, ys0 = max(0, dx), max(0, dy)
        xs1, ys1 = min(w, dx + big.shape[1]), min(h, dy + big.shape[0])
        if xs1 > xs0 and ys1 > ys0:
            src = big[ys0 - dy:ys1 - dy, xs0 - dx:xs1 - dx]
            acc[ys0:ys1, xs0:xs1] += src
    return acc / len(bodies), base_row


def iou_frame(gname, vote_h=640):
    """Class-aware evidence frame for tools/revival_specimen.py.

    Returns (klass, display_fixed_scale, norm_fn, master_scale, align,
    bodyfn). norm_fn ALWAYS uses the letter's stable baseline function so
    tiles and master agree vertically even for policy letters whose masks
    defeat the generic heel heuristic (rho)."""
    klass, med = classify(gname)
    bodyfn = body_fn(gname)[0]
    align = "left"
    bfn = baseline_fn(gname)

    def norm_fn(mask):
        base = bfn(mask)
        top = rs.body_top(mask)
        f = vote_h / (med if klass == "B" else max(1, base - top))
        big = scale_mask(mask, f)
        return big, int(round(base * f)), \
            int(round(rs.anchor_edge(mask, align) * f))

    if klass == "A":
        return "A", None, norm_fn, None, align, bodyfn
    disp = rs.PX_PER_UPM * (1000.0 / 147.0)
    f = vote_h / med
    return "B", disp, norm_fn, f / UPM_PER_ICDAR_PX, align, bodyfn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("gname")
    ap.add_argument("--class", dest="klass", choices="AB", default=None)
    ap.add_argument("--unicode", type=lambda s: int(s, 0), default=None)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    gname = a.gname
    uni = unicode_for(gname, a.unicode)
    if uni is None and ".titling" not in gname:
        raise SystemExit(f"no unicode mapping for {gname}; pass --unicode")

    upm = rs.load_metrics()
    items, med = exemplar_stats(gname)
    ratio = med / CORPUS_XH_PX
    klass = a.klass or ("B" if ratio > 1.05 else "A")
    align = "left"

    if klass == "A":
        # pilot method: per-crop body -> VOTE_BODY_H; back-scale to upm xh
        bodies = [scale_mask(k, VOTE_BODY_H / hgt) for k, _, hgt in items]
        bases = [base * VOTE_BODY_H / hgt for _, base, hgt in items]
        vote, base_row = paste_vote(bodies, bases, align)
        scale = upm["xHeight"] / VOTE_BODY_H       # upm per vote px
    else:
        # physical method: one constant scale, px -> upm via frozen em
        f = VOTE_BODY_H / med                       # vote px per ICDAR px
        bodies = [scale_mask(k, f) for k, _, _ in items]
        bases = [b * f for _, b, _ in items]
        vote, base_row = paste_vote(bodies, bases, align)
        scale = UPM_PER_ICDAR_PX / f                # upm per vote px

    ev = EVIDENCE / "revival" / evidence_key(gname)
    ev.mkdir(parents=True, exist_ok=True)
    span = int(ratio * VOTE_BODY_H * 0.85) + 30
    crop = slice(max(0, base_row - span), base_row + span)
    cv2.imwrite(str(ev / "consensus_vote.png"),
                (255 - 255 * np.clip(vote[crop], 0, 1)).astype(np.uint8))

    # binarise at the pilot majority; potrace foreground is BLACK = ink.
    # Below the shared baseline, letters with genuinely variable tail
    # depth use the relaxed majority (vision-confirmed continuous tails
    # wobble +/-1 px and would break into dots at 1/2).
    maj = MAJ_INK.get(gname, ta.MAJORITY)
    ink = vote >= maj
    majb = MAJ_BELOW.get(gname)
    if majb is not None:
        below = np.broadcast_to(
            (np.arange(vote.shape[0])[:, None] > base_row), vote.shape)
        ink = np.where(below, vote >= majb, ink)
    if gname in CLOSE_VOTE:
        L = close_to_single(ink)
        if isinstance(L, int):
            ink = cv2.morphologyEx(
                ink.astype(np.uint8), cv2.MORPH_CLOSE,
                np.ones((L, L), np.uint8)).astype(bool)
            print(f"{gname}: vote ink closed with {L}px kernel -> single CC")
        elif L == "fail":
            print(f"{gname}: vote ink never becomes one CC "
                  "(review the vote raster)", file=sys.stderr)
    majh = MAJ_HOLE.get(gname)
    if majh is not None:
        ink = fill_counter_hole(ink, vote, majh)
    binimg = ((~ink) * 255).astype(np.uint8)
    big = cv2.resize(binimg, (binimg.shape[1] * ta.TRACE_UP,
                              binimg.shape[0] * ta.TRACE_UP),
                     interpolation=cv2.INTER_NEAREST)
    import potrace
    bpm = potrace.Bitmap(big)
    path = bpm.trace(turdsize=ta.TURD_PX * ta.TRACE_UP,
                     turnpolicy=potrace.POTRACE_TURNPOLICY_BLACK,
                     alphamax=1.0, opticurve=1, opttolerance=0.2)
    contours = []
    for curve in path:
        start = curve[-1].end_point
        pts = [(start.x / ta.TRACE_UP, start.y / ta.TRACE_UP)]
        for seg in curve:
            e = (seg.end_point.x / ta.TRACE_UP, seg.end_point.y / ta.TRACE_UP)
            if hasattr(seg, "c1"):
                pts.append(("C", (seg.c1.x / ta.TRACE_UP, seg.c1.y / ta.TRACE_UP),
                            (seg.c2.x / ta.TRACE_UP, seg.c2.y / ta.TRACE_UP), e))
            else:
                pts.append(("L", e))
        contours.append(pts)

    vote_px2upm = scale                           # upm per vote px
    island_min_vote = ISLAND_MIN_UM2_DEFAULT / (vote_px2upm ** 2)
    big_enough = [c for c in contours
                  if abs(ta.area(c)) >= max((ta.TURD_PX * 2) ** 2,
                                            island_min_vote)]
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
    print(f"{gname}: class {klass} (median body {med:.0f}px = {ratio:.2f} xh, "
          f"align {align}), contours {len(upm_c)}, ink w {ink_w:.0f} "
          f"top {ink_top:.0f} bot {ink_bot:.0f}, advance {advance}, "
          f"lsb {sb}{zone}")
    if a.dry:
        print("(dry run: UFO untouched)")
        return

    font = ufoLib2.Font.open(str(UFO_PATH))
    g = font.newGlyph(gname) if gname not in font else font[gname]
    g.clear()
    if uni is not None:
        g.unicode = uni
    else:
        g.unicodes = []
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
