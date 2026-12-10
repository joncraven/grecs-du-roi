#!/usr/bin/env python3
"""Derive and freeze the GrecsDuRoi em metrics from the 1550 exemplar corpus.

P3a (t_52781ca4). Emits revival/ufo/METRICS.json (machine) consumed by
tools/revival_specimen.py and tools/revival_trace.py; the human derivation is
revival/ufo/METRICS.md. Later cards (P3b/P3c/P4/P5) MUST use the frozen
METRICS.json values — never re-derive. Re-run only to re-validate the corpus.

Method
------
All measurements are in ICDAR line-crop pixels, one single self-consistent
scale (the exemplar PNGs under revival/exemplars/ were cropped from these
same line images).

Scale cross-check (recorded, not used for mapping):
  The ICDAR set was acquired from the bibles-online scan that also produced
  revival/sources/originals/1550_Stephanus_Greek_NT.pdf. At PDF render 4x the
  John 1 body pitch measures ~125-130 px vs 146 px ICDAR-native: ICDAR is
  ~1.15x the PDF@4x scale. Because every ratio below is measured inside one
  scale, the upm mapping is scale-invariant and the PDF is not needed.

Corpus geometry (per ICDAR line image, dominant gros-parangon cluster only):
  threshold im<128; 8-connected components; keep area>=25, width<35 % of the
  line (drops rules/ornament), inside 2-98 % of the width;
  baseline = smoothed mode of component bottoms (40-92 % crop band);
  x-height = median span of components standing on the baseline whose span is
  within +-25 % of the rough median (excludes caps, ascenders, mark debris).
  Keep lines with 35 <= x-height <= 46 px: the body size of the whole John 1
  text. On those lines (same scale):
    ascender / asc-zone  = p50 / p90 of foot-standing component heights in
                           (1.2, 3.0) x x-height (delta/lambda/phi/beta zone)
    descender            = p50 / p90 of below-baseline depth of components
                           spanning the x-height line (rho/zeta/pi/phi tails)
    mark zone            = floating components entirely above the x-height
                           line (breathings/accents): p50 of bottoms above
                           baseline, p90 of tops above baseline  (P4 anchors)
    intra-word gap       = p50 of horizontal gaps between adjacent foot
                           standing x-height comps (sidebearing source)
  Line pitch (the body/em, the folio is set at leading ~= body): per page,
  for consecutive line crops L, L+1:
  pitch = (cropHeight_L - baseline_L) + baseline_{L+1}; medians over pages of
  the same size cluster.

Mapping: 1 em = 1 body = 1 line pitch -> unitsPerEm 1000 at body_px; every
px measurement scales by 1000 / body_px.

Usage: python3 tools/revival_metrics.py [--write]
  --write also saves revival/ufo/METRICS.json
"""
from __future__ import annotations

import glob
import json
import re
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo_paths import ROOT  # noqa: E402

# gitignored originals live in the MAIN checkout (worktrees have empty dirs)
MAIN = Path("/Volumes/RAID10/Projects/grecs-du-roi")
ICDAR = MAIN / "revival/sources/originals/icdar2023_dataset"
if not ICDAR.exists():
    ICDAR = ROOT / "revival/sources/originals/icdar2023_dataset"
METRICS_JSON = ROOT / "revival/ufo/METRICS.json"

XPIXEL = (35, 46)   # gros-parangon x-height cluster, ICDAR px


def line_geom(im):
    """Per-line geometry in ratios to x-height, or None (off-size/noisy)."""
    th = (im < 128).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(th, 8)
    H, W = im.shape
    comps = [tuple(st[i]) for i in range(1, n)
             if st[i, 4] >= 25 and st[i, 2] < 0.35 * W
             and st[i, 0] > 0.02 * W and st[i, 0] + st[i, 2] < 0.98 * W]
    if len(comps) < 40:
        return None
    bottoms = np.array([y + h for x, y, w, h, a in comps])
    heights = np.array([h for x, y, w, h, a in comps])
    tops = np.array([y for x, y, w, h, a in comps])
    hist = np.bincount(bottoms, minlength=H)
    sm = np.convolve(hist, np.ones(5), mode="same")
    lo, hi = int(0.40 * H), int(0.92 * H)
    band = sm.copy()
    band[:lo] = 0
    band[hi:] = 0
    base = int(np.argmax(band))
    if band[base] < 10:
        return None
    on_foot = np.abs(bottoms - base) <= 3
    spans = heights[on_foot]
    if len(spans) < 25:
        return None
    xh0 = np.median(spans)
    xs = spans[(spans >= 0.75 * xh0) & (spans <= 1.25 * xh0)]
    if len(xs) < 15:
        return None
    xh = float(np.median(xs))
    if not (XPIXEL[0] <= xh <= XPIXEL[1]):
        return None
    fh = heights[on_foot] / xh
    tall = fh[(fh > 1.2) & (fh < 3.0)]
    dsel = ((bottoms > base + 0.15 * xh) & (tops < base - 0.4 * xh)
            & (heights < 2.4 * xh))
    deep = (bottoms[dsel] - base) / xh
    fx = sorted((x, x + w) for (x, y, w, h, a), f in zip(comps, on_foot)
                if f and h <= 1.3 * xh)
    gaps = np.array([(bx0 - ax1) / xh
                     for (ax0, ax1), (bx0, bx1) in zip(fx, fx[1:])
                     if 0 <= bx0 - ax1 <= 0.8 * xh])
    msel = ((bottoms < base - xh + 3) & (tops > base - 3.5 * xh)
            & (heights < 1.4 * xh))
    mb = (base - bottoms[msel]) / xh if msel.sum() >= 8 else np.array([])
    mt = (base - tops[msel]) / xh if msel.sum() >= 8 else np.array([])
    return dict(xh=xh, base=base, H=H, tall=tall, deep=deep, gaps=gaps,
                mb=mb, mt=mt)


def corpus():
    by_page: dict[int, dict[int, dict]] = {}
    for p in sorted(glob.glob(str(ICDAR / "images" / "*" / "*.png"))):
        m = re.search(r"_v1_(\d+)_(\d+)\.png", p)
        if not m:
            continue
        im = cv2.imread(p, 0)
        if im is None or im.shape[1] < 900:
            continue
        g = line_geom(im)
        if g is None:
            continue
        g["li"] = int(m.group(2))
        by_page.setdefault(int(m.group(1)), {})[g["li"]] = g
    xs, talls, deeps, gaps, mbs, mts, pitches = [], [], [], [], [], [], []
    for pg, lines in by_page.items():
        rows = [lines[li] for li in sorted(lines)]
        if len(rows) < 4:
            continue
        vals = [(a["H"] - a["base"]) + b["base"]
                for a, b in zip(rows, rows[1:]) if b["li"] == a["li"] + 1]
        if not vals:
            continue
        med_p = float(np.median(vals))
        if not (100 <= med_p <= 260):
            continue
        xs.append(float(np.median([r["xh"] for r in rows])))
        pitches.append(med_p)
        for r in rows:
            talls.append(r["tall"])
            deeps.append(r["deep"])
            gaps.append(r["gaps"])
            mbs.append(r["mb"])
            mts.append(r["mt"])
    return dict(
        pages=len(xs),
        xh_px=float(np.median(xs)),
        body_px=float(np.median(pitches)),
        tall=np.concatenate(talls) if talls else np.array([0.0]),
        deep=np.concatenate(deeps) if deeps else np.array([0.0]),
        gap=np.concatenate(gaps) if gaps else np.array([0.0]),
        mb=np.concatenate([a for a in mbs if len(a)]) if any(len(a) for a in mbs) else np.array([0.0]),
        mt=np.concatenate([a for a in mts if len(a)]) if any(len(a) for a in mts) else np.array([0.0]),
    )


def main():
    c = corpus()
    xh, body = c["xh_px"], c["body_px"]
    s = 1000.0 / body  # upm per ICDAR px; 1 em = 1 body = line pitch

    def upm_from_xh(ratio_xh):
        return round(ratio_xh * xh * s)

    q = lambda a, p: float(np.percentile(a, p))
    out = {
        "task": "t_52781ca4 P3a",
        "unitsPerEm": 1000,
        "scale": "ICDAR line-crop px; 1 em = 1 body = 1 line pitch",
        "corpus": {
            "pages_used": c["pages"],
            "xheight_px": xh,
            "line_pitch_px_body": body,
            "xh_over_body": round(xh / body, 4),
        },
        "ratios_to_xheight": {
            "ascender_p50": round(q(c["tall"], 50), 4),
            "ascender_zone_p90": round(q(c["tall"], 90), 4),
            "descender_typical_p50": round(q(c["deep"], 50), 4),
            "descender_deep_p90": round(q(c["deep"], 90), 4),
            "mark_bottom_p50": round(q(c["mb"], 50), 4),
            "mark_top_p90": round(q(c["mt"], 90), 4),
            "intra_word_gap_p50": round(q(c["gap"], 50), 4),
        },
        "frozen_upm_1000": {
            "xHeight": round(xh * s),
            "ascenderMinuscule": upm_from_xh(q(c["tall"], 50)),
            "ascenderZoneP90": upm_from_xh(q(c["tall"], 90)),
            "descenderTypical": upm_from_xh(q(c["deep"], 50)),
            "descenderDeepP90": upm_from_xh(q(c["deep"], 90)),
            "markBottom": upm_from_xh(q(c["mb"], 50)),
            "markTopP90": upm_from_xh(q(c["mt"], 90)),
            "sidebearingMedian": upm_from_xh(q(c["gap"], 50) / 2),
        },
    }
    f = out["frozen_upm_1000"]
    # shipping vertical metrics (web defaults; CSS governs the folio in P6a)
    f["winAscent"] = max(900, f["markTopP90"] + 120)
    f["winDescent"] = -(max(f["descenderDeepP90"], 220) + 30)
    f["hheaAscender"] = f["winAscent"]
    f["hheaDescender"] = f["winDescent"]
    f["lineGap"] = 0
    print(json.dumps(out, indent=2))
    if "--write" in sys.argv:
        METRICS_JSON.parent.mkdir(parents=True, exist_ok=True)
        METRICS_JSON.write_text(json.dumps(out, indent=2) + "\n")
        print(f"wrote {METRICS_JSON}", file=sys.stderr)
    return out


if __name__ == "__main__":
    main()
