#!/usr/bin/env python3
"""P5 whole-crop ligature template identity gate (t_f19e5e23).

A ligature crop is an OVERLAPPING pair by definition, so per-letter band
argmax clips shared strokes (measured: argmax went to mu/iota on clean au
crops). Objective identity instead: compose the template for a candidate
sequence — frozen master rasters placed at the crop's segs4 letter x-bands,
baseline-aligned (heel heuristic) — and require that the crop's best match
is its OWN sequence, beating all distractor sequences of the same letter
count and all single letters:

    PASS  iff  argmax_template == own slot  AND  IoU(body rows) >= --min.

Never GT-decode, never free vision naming (Phase-2 discipline). The gate
is CALIBRATED first: it must PASS Phase-2 vision-QC'd exemplars (ou/kai/
ton/pr crops from the inventory) and flag crops whose segs4 window fell on
a wrong glyph.

Usage:
  python3 tools/revival_lig_template_qc.py --calibrate
  python3 tools/revival_lig_template_qc.py [--cull] [--slot os,au] [--min 0.35]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo_paths import ROOT, EVIDENCE  # noqa: E402
import revival_lig_qc as Q  # rasterizer + registration  # noqa: E402

HARV = EVIDENCE / "revival" / "ligature-harvest"
LEDGER = HARV / "ledger.json"
UPM2PX = Q.UPM2PX


class Gate:
    BASE = 200            # canvas row of the baseline (room for marks above)

    def __init__(self, ufo_path):
        import ufoLib2
        ufo = ufoLib2.Font.open(str(ufo_path))
        self.rasters = {}
        for name in Q.MINUSCULE:
            if name not in ufo:
                continue
            m = Q.rasterize_master(ufo[name])
            if m[0] is not None:
                self.rasters[name] = m

    def crop_bands(self, png, seq_len):
        """Fallback bands when the ledger lacks them: split the crop's body
        ink columns into seq_len bands by master-advance proportions."""
        pass  # unused; ledger bands are authoritative

    def template(self, glyphs, bands):
        """Compose template ink (mask) in a canvas where the baseline sits
        at row self.BASE. Masters are ink-left aligned to each band start
        (multi-letter) or ink-centred (single)."""
        BASE = self.BASE
        parts = []
        for i, gl in enumerate(glyphs):
            m, mb = self.rasters[gl]
            xs = np.where(m.any(axis=0))[0]
            ys = np.where(m.any(axis=1))[0]
            m = m[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1]
            mb = mb - ys[0]
            if len(glyphs) == 1:
                w = bands[0][1] - bands[0][0]
                x = bands[0][0] + max(0, (w - m.shape[1]) // 2)
            else:
                x = bands[i][0] - xs[0]
            parts.append((m, mb, max(0, x)))
        W = max(x + m.shape[1] for m, mb, x in parts) + 8
        T = np.zeros((self.H(), W), bool)
        for m, mb, x in parts:
            r0 = BASE - int(mb)
            T[r0:r0 + m.shape[0], x:x + m.shape[1]] |= m
        return T

    def H(self):
        return self.BASE + 90

    def place_crop(self, ink, base_row, W):
        """Crop ink onto the same canvas convention (baseline row BASE)."""
        BASE = self.BASE
        h = max(self.H(), int(base_row) + ink.shape[0] - base_row + 40)
        H = max(self.H(), BASE - int(base_row) + ink.shape[0] + 40,
                BASE + 40)
        C = np.zeros((H, max(W, ink.shape[1]) + 8), bool)
        r0 = BASE - int(base_row)
        C[r0:r0 + ink.shape[0], :ink.shape[1]] |= ink
        return C

    def score(self, ink, base_row, glyphs, bands, body=44, tail=31):
        T = self.template(glyphs, bands)
        C = self.place_crop(ink, base_row, T.shape[1])
        W = min(C.shape[1], T.shape[1])
        C, T = C[:, :W], T[:, :W]
        BASE = self.BASE
        Hh = min(C.shape[0], T.shape[0])
        r0, r1 = BASE - body, min(BASE + tail, Hh)
        Cb, Tb = C[r0:r1], T[r0:r1]
        inter = int((Cb & Tb).sum())
        union = int((Cb | Tb).sum())
        return inter / union if union else 0.0

    def classify(self, ink, base_row, bands):
        n = len(bands)
        cands = [(g, [Q.L2G[c] for c in s])
                 for g, s in Q.LIGS.items() if len(s) == n]
        cands += [(f"L:{gl}", [gl]) for gl in self.rasters if n == 1]
        scores = []
        for g, glyphs in cands:
            try:
                scores.append((self.score(ink, base_row, glyphs, bands), g))
            except Exception:
                scores.append((0.0, g))
        scores.sort(reverse=True)
        return scores

    def judge(self, png, bands, own_slot, min_iou):
        cs = Q.crop_state(png, None)
        if cs is None:
            return "NO-INK", []
        ink, base_row = cs
        scores = self.classify(ink, base_row, bands)
        top = scores[0] if scores else (0, None)
        ok = top[1] == own_slot and top[0] >= min_iou
        return ("PASS" if ok else "FAIL"), \
               [(round(s, 3), g) for s, g in scores[:4]]


def ledger_band_entries(root, ledger):
    for g, entries in ledger.items():
        for e in entries:
            if "bands" in e:
                yield g, e


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-iou", type=float, default=0.35)
    ap.add_argument("--cull", action="store_true")
    ap.add_argument("--slot", default="")
    ap.add_argument("--calibrate", action="store_true")
    a = ap.parse_args()

    gate = Gate(ROOT / "revival/ufo/GrecsDuRoi.ufo")
    print(f"rasters: {len(gate.rasters)}")

    if a.calibrate:
        # Positive controls: Phase-2 ou exemplars (vision-QC'd clean ου) —
        # bands derived by splitting the crop at the largest internal body
        # gap; the two letter templates should beat all distractors.
        import glob
        print("== calibration (Phase-2 ou exemplars, split at widest gap)")
        for p in sorted((ROOT / "revival/exemplars/ou").glob("00*.png")):
            cs = Q.crop_state(p, None)
            if cs is None:
                continue
            ink, base_row = cs
            body0 = max(0, int(base_row) - 44)
            body = ink[body0:base_row + 1, :]
            colink = body.any(axis=0)
            # widest interior gap column run
            edges = np.flatnonzero(np.diff(
                np.concatenate(([0], colink.view(np.int8), [0]))))
            if len(edges) >= 4:  # >=2 runs
                rs_, re_ = edges[0::2], edges[1::2]
                gaps = rs_[1:] - re_[:-1]
                j = int(np.argmax(gaps))
                mid = int((re_[j] + rs_[j + 1]) / 2)
                bands = [(0, mid), (mid, ink.shape[1])]
                v, top = gate.judge(p, bands, "ou", a.min_iou)
                print(f"  {p.name}: {v} {top}")
        return 0

    ledger = json.loads(LEDGER.read_text())
    only = set(a.slot.split(",")) if a.slot else None
    out = {}
    keep = {}
    for g, entries in ledger.items():
        if only and g not in only:
            continue
        rows = []
        keep[g] = []
        for e in entries:
            p = ROOT / e["path"]
            if not p.is_file() or "bands" not in e:
                continue
            v, top = gate.judge(p, [tuple(b) for b in e["bands"]],
                                g, a.min_iou)
            rows.append({**e, "verdict": v, "top4": top})
            if v == "PASS":
                keep[g].append(e["path"])
        out[g] = rows
        kp = sum(1 for r in rows if r["verdict"] == "PASS")
        print(f"{g:5s}: {kp}/{len(rows)} pass")
        for r in rows:
            if r["verdict"] != "PASS":
                print(f"   {r['path'].split('/')[-1]} {r['verdict']} {r['top4']}")
        if a.cull:
            for r in rows:
                if r["verdict"] != "PASS":
                    p = ROOT / r["path"]
                    p.rename(p.parent / (p.stem + "_QCFAIL" + p.suffix))
    (HARV / "qc_template.json").write_text(json.dumps(out, indent=1))
    json.dump(keep, (HARV / "qc_template_keep.json").open("w"), indent=1)
    print("wrote", HARV / "qc_template.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
