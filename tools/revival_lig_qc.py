#!/usr/bin/env python3
"""P5 objective ligature-crop identity gate (t_f19e5e23).

A harvested ligature crop is trusted ONLY if each component letter band,
baseline-registered and at the frozen corpus scale, is argmax-matched to
the FROZEN master outline of the expected letter among all 24 minuscule
masters (never GT decode, never free vision naming — Phase-2 lesson:
low-res free naming misnames δ/ρ/ι/γ/λ and even whole pairs).

Method:
  * register the crop: baseline row = bottom of the largest body CC; scale
    = 1 (fount is fixed-size: 1 em = 1 line pitch, METRICS);
  * per component letter, take its segs4 x-band (ledger 'box' + window),
    dilate to the master's advance width, and for every minuscule master
    raster (x-height 42 px, baseline-anchored, ink-left aligned) take the
    best IoU over ±3 px shift;
  * PASS = argmax == expected letter for EVERY band, and IoU >= --min-iou,
    and the band's ink is fused (shared by revival_lig_harvest gates).

Usage:
  python3 tools/revival_lig_qc.py            # report only
  python3 tools/revival_lig_qc.py --cull     # move FAIL exemplars aside
Writes qa-evidence/revival/ligature-harvest/qc.json.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
import unicodedata as ud
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo_paths import ROOT, EVIDENCE  # noqa: E402

EXDIR = ROOT / "revival/exemplars"
HARV = EVIDENCE / "revival" / "ligature-harvest"
LEDGER = HARV / "ledger.json"
XH = 42.0
UPM2PX = 147.0 / 1000.0
INK_T = 140

LIGS = {
    "ou": "ου", "ei": "ει", "on": "ον", "os": "ος", "au": "αυ", "kai": "και",
    "ge": "γε", "ton": "τον", "hn": "ην", "th": "τη", "st": "στ", "de": "δε",
    "eu": "ευ", "men": "μεν", "eis": "εις", "pr": "πρ", "twn": "των",
    "ous": "ους", "peri": "περι", "tes": "της",
}
L2G = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta",
       "ε": "epsilon", "ζ": "zeta", "η": "eta", "θ": "theta",
       "ι": "iota", "κ": "kappa", "λ": "lambda", "μ": "mu", "ν": "nu",
       "ξ": "xi", "ο": "omicron", "π": "pi", "ρ": "rho",
       "σ": "sigma", "ς": "sigma.final", "τ": "tau", "υ": "upsilon",
       "φ": "phi", "χ": "chi", "ψ": "psi", "ω": "omega"}

MINUSCULE = sorted(set(L2G.values()))


def rasterize_master(glyph, scale=UPM2PX, pad=6):
    """Ink mask for a UFO glyph at corpus scale via RecordingPen; cubic and
    quadratic segments sampled flat. Returns (mask, baseline_row) or
    (None, None) for empty glyphs."""
    from PIL import Image, ImageDraw
    from fontTools.pens.recordingPen import RecordingPen
    rp = RecordingPen()
    glyph.draw(rp)

    def px(p):
        return (p[0] * scale, -p[1] * scale)

    polys = []
    cur = None
    poly = []
    for op, args in rp.value:
        if op == "moveTo":
            cur = args[0]
            poly = [px(cur)]
        elif op == "lineTo":
            cur = args[0]
            poly.append(px(cur))
        elif op in ("curveTo", "qCurveTo"):
            cps = [cur] + list(args)
            cur = cps[-1]
            if len(cps) == 4:      # cubic
                for u in np.linspace(0, 1, 12, endpoint=False):
                    b = ((1 - u) ** 3, 3 * u * (1 - u) ** 2,
                         3 * u * u * (1 - u), u ** 3)
                    poly.append((sum(bi * p[0] for bi, p in zip(b, cps))
                                 * scale,
                                 -sum(bi * p[1] for bi, p in zip(b, cps))
                                 * scale))
            else:                  # quadratic (possibly multi-pass)
                if len(cps) > 3:   # TrueType implied on-curve points
                    mid = [((cps[i][0] + cps[i + 1][0]) / 2,
                            (cps[i][1] + cps[i + 1][1]) / 2)
                           for i in range(1, len(cps) - 1)]
                    seq = [cps[0]]
                    for i in range(1, len(cps) - 1):
                        seq += [cps[i], mid[i - 1]]
                    seq.append(cps[-1])
                else:
                    seq = cps
                for j in range(0, len(seq) - 2, 2):
                    p0, p1, p2 = seq[j], seq[j + 1], seq[j + 2]
                    for u in np.linspace(0, 1, 12, endpoint=False):
                        b = ((1 - u) ** 2, 2 * u * (1 - u), u * u)
                        poly.append((sum(bi * p[0]
                                         for bi, p in zip(b, (p0, p1, p2)))
                                     * scale,
                                     -sum(bi * p[1]
                                          for bi, p in zip(b, (p0, p1, p2)))
                                     * scale))
        elif op == "closePath" or op == "endPath":
            if len(poly) >= 3:
                polys.append(poly)
            poly = []
    if not polys:
        return None, None
    xs = [p[0] for poly in polys for p in poly]
    ys = [p[1] for poly in polys for p in poly]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    w = int(x1 - x0) + 2 * pad
    h = int(y1 - y0) + 2 * pad
    img = Image.new("L", (max(w, 1), max(h, 1)), 0)
    d = ImageDraw.Draw(img)
    for poly in polys:
        d.polygon([(x - x0 + pad, y - y0 + pad) for x, y in poly], fill=255)
    mask = np.asarray(img) > 127
    baseline_row = int(0 - y0 + pad)          # y=0 (baseline) in mask rows
    return mask, baseline_row


def crop_state(png, ledger_box):
    """Register a harvested crop the SAME way the letter tracer does:
    body = largest CC (+ tail) of the thresholded crop, baseline = the
    proven heel heuristic from revival_specimen. Returns (ink, base_row)
    where ink is the FULL-crop mask (bands slice it later)."""
    import revival_specimen as rs
    im = cv2.imread(str(png), cv2.IMREAD_GRAYSCALE)
    if im is None:
        return None
    ink = im < INK_T
    n, lab, stt, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), 8)
    if n < 2:
        return None
    cand = [i for i in range(1, n) if stt[i, 4] >= 40
            and stt[i, 1] + stt[i, 3] < im.shape[0]]
    if not cand:
        return None
    big = max(cand, key=lambda i: stt[i, 4])
    body = (lab == big)
    base_row = rs.body_baseline(body)
    return ink, base_row


def band_iou(ink, base_row, x0, x1, master_mask, m_base,
             shifts=range(-3, 4, 1)):
    """Best IoU of the master raster vs the ink band [x0,x1) restricted to
    the x-height..baseline rows (detached marks excluded). Alignment:
    master baseline row == crop baseline row; horizontal wobble ±3 px."""
    rows0 = max(0, int(base_row - XH - 2))
    band = ink[rows0:base_row + 1, max(0, x0):x1]
    ys = np.where(band.any(axis=1))[0]
    xs = np.where(band.any(axis=0))[0]
    if len(ys) < 8 or len(xs) < 4:
        return 0.0
    # trim to ink bbox, remember where the baseline was inside it
    band_base = base_row - (rows0 + ys[0])
    band = band[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1]
    ys2 = np.where(master_mask.any(axis=1))[0]
    xs2 = np.where(master_mask.any(axis=0))[0]
    if len(ys2) == 0:
        return 0.0
    M = master_mask[ys2[0]:ys2[-1] + 1, xs2[0]:xs2[-1] + 1]
    mb = m_base - ys2[0]              # master baseline inside M
    if mb <= 0 or mb > M.shape[0]:
        return 0.0
    H = max(band_base + M.shape[0], mb + band.shape[0]) + 8
    W = max(band.shape[1], M.shape[1]) + 16
    Bc = np.zeros((H, W), bool)
    r0 = max(0, band_base - band.shape[0] + 1)
    Bc[r0:r0 + band.shape[0], 8:8 + band.shape[1]] |= band
    best = 0.0
    for sh in shifts:
        c0 = 8 + sh
        if c0 < 0 or c0 + M.shape[1] > W:
            continue
        Mc = np.zeros((H, W), bool)
        m0 = max(0, band_base - mb + 1)
        Mc[m0:m0 + M.shape[0], c0:c0 + M.shape[1]] |= M
        inter = int((Bc & Mc).sum())
        union = int((Bc | Mc).sum())
        if union:
            best = max(best, inter / union)
    return best


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-iou", type=float, default=0.42)
    ap.add_argument("--cull", action="store_true")
    ap.add_argument("--slot", default="")
    ap.add_argument("--selftest", action="store_true",
                    help="validate the gate on known Phase-2 letter exemplars")
    a = ap.parse_args()

    import ufoLib2
    ufo = ufoLib2.Font.open(str(ROOT / "revival/ufo/GrecsDuRoi.ufo"))
    rasters = {}
    for name in MINUSCULE:
        if name not in ufo:
            continue
        m = rasterize_master(ufo[name])
        if m[0] is not None:
            rasters[name] = m
    print(f"master rasters: {len(rasters)}")

    ledger = json.loads(LEDGER.read_text())
    only = set(a.slot.split(",")) if a.slot else None

    # SELF-TEST: the gate must return the known gname for Phase-2 isolated
    # letter exemplars (bands = full width, baseline via largest body CC).
    if a.selftest:
        ok_n = 0
        tot = 0
        for gl in MINUSCULE:
            d = EXDIR / gl
            if not d.is_dir():
                continue
            for p in sorted(d.glob("*.png"))[:3]:
                cs = crop_state(p, None)
                if cs is None:
                    continue
                ink, base_row = cs
                x1 = ink.shape[1]
                scores = []
                for name, (mm, mb) in rasters.items():
                    scores.append((band_iou(ink, base_row, 0, x1, mm, mb),
                                   name))
                scores.sort(reverse=True)
                tot += 1
                good = scores[0][1] == gl and scores[0][0] >= a.min_iou
                ok_n += good
                if not good:
                    print(f"  SELFTEST miss {gl}: "
                          f"{[(round(s,3), n) for s, n in scores[:2]]}")
        print(f"self-test: {ok_n}/{tot} correct at min-iou {a.min_iou}")
        return 0 if ok_n >= 0.8 * max(tot, 1) else 1

    qcx = {}
    keep = {}
    for g, entries in ledger.items():
        if only and g not in only:
            continue
        seq = LIGS[g]
        expect = [L2G[c] for c in seq]
        rows = []
        keep[g] = []
        for e in entries:
            p = ROOT / e["path"]
            if not p.is_file() or "bands" not in e:
                continue
            cs = crop_state(p, e["box"])
            if cs is None:
                rows.append({**e, "verdict": "NO-INK"})
                continue
            ink, base_row = cs
            per = []
            for i, gl in enumerate(expect):
                x0, x1 = e["bands"][i]
                scores = []
                for name, (mm, mb) in rasters.items():
                    s = band_iou(ink, base_row, x0, x1, mm, mb)
                    scores.append((s, name))
                scores.sort(reverse=True)
                per.append({"expect": gl,
                            "top": [(round(s, 3), n) for s, n in scores[:3]]})
            ok = all(p["top"][0][1] == p["expect"]
                     and p["top"][0][0] >= a.min_iou for p in per)
            verdict = "PASS" if ok else "FAIL"
            rows.append({**e, "bands_match": per, "verdict": verdict})
            if ok:
                keep[g].append(e["path"])
        qcx[g] = rows
        n = len(rows)
        kp = sum(1 for r in rows if r["verdict"] == "PASS")
        print(f"{g:5s}: {kp}/{n} pass")
        if a.cull:
            for r in rows:
                if r["verdict"] != "PASS":
                    p = ROOT / r["path"]
                    q = p.parent / (p.stem + "_QCFAIL" + p.suffix)
                    p.rename(q)
    (HARV / "qc.json").write_text(json.dumps(qcx, indent=1))
    json.dump(keep, (HARV / "qc_keep.json").open("w"), indent=1)
    print("wrote", HARV / "qc.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
