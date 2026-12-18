#!/usr/bin/env python3
"""P5 (t_f19e5e23): ligature exemplar re-harvester — global ranking edition.

The Phase-2 harvest required >=8 px isolation on BOTH sides, structurally
killing word-internal ligatures (ον/ει/αυ/γε…) — 12 of 21 slots came home
empty. This re-harvest searches EVERY occurrence of each inventoried Greek
sequence on the whole folio corpus (ICDAR2023 labels + segs4 boxes) and
RANKS all candidates globally by objective fusion + cleanliness evidence,
instead of taking the first N it sees:

  internal_gap  = max gap between the component letters' seg boxes
                  (0/negative = the ink actually touches => a fused sort);
  width_err     = |crop width / expected width from frozen masters| - 1;
  neighbour_gap = min gap to the flanking letters (contamination proxy);
  stray         = ink area outside the window body band (two-line bleed).

Per slot it emits the top --per ranked crops plus a CENSUS: how many
occurrences on the page have internal_gap <= 2 (truly fused), <=6, <=12,
or only airy spacing. If the fused census is ~0 across the whole folio,
there IS no fused sort for that sequence — a WRITTEN DEFERRAL backed by
numbers, not a shrug (charter: evidence, not vibes).

Gates before ranking (all objective):
  G2 neighbour separation >= NEIGH_MIN (skippable --no-g2 for tight words)
  G4 width prior [0.60,1.40] x (sum of master advances) scaled to ICDAR px
  G5 body band: block CC sized like a x-height body, one line pitch

Usage:
  python3 tools/revival_lig_harvest.py --all [--per 8] [--write]
  python3 tools/revival_lig_harvest.py --slot os,au --per 10 --write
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
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo_paths import ROOT, EVIDENCE  # noqa: E402

MAIN = Path("/Volumes/RAID10/Projects/grecs-du-roi")
SEGS = next(p for p in (ROOT / "revival/pipeline/out/segs4.json",
                        MAIN / "revival/pipeline/out/segs4.json")
            if p.is_file())
ICDAR = next(p for p in (ROOT / "revival/sources/originals/icdar2023_dataset",
                         MAIN / "revival/sources/originals/icdar2023_dataset")
             if p.is_dir())
EXDIR = ROOT / "revival/exemplars"
HARV = EVIDENCE / "revival" / "ligature-harvest"

NEIGH_MIN = 3
XH_PX = 42.0
DEEP_PX = 31.0
UPM2PX = 147.0 / 1000.0
INK_T = 140
PAD = 3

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


def read_label(ln):
    for sp in ("train", "val", "test"):
        q = ICDAR / "labels" / sp / (ln + ".gt.txt")
        if q.exists():
            raw = q.read_bytes()
            for enc in ("utf-8", "utf-16"):
                try:
                    return raw.decode(enc)
                except Exception:
                    pass
    return ""


def base_str(t):
    return "".join(c.lower() for c in ud.normalize("NFD", t)
                   if not ud.combining(c) and c.isalpha())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--slot", default="")
    ap.add_argument("--per", type=int, default=8)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--ink-t", type=int, default=INK_T)
    ap.add_argument("--gap-cap", type=int, default=14,
                    help="max internal seg-box gap admitted to ranking")
    ap.add_argument("--min-neigh", type=int, default=0,
                    help="neighbour gap floor for ranking admission")
    a = ap.parse_args()

    slots = list(LIGS) if a.all or not a.slot else a.slot.split(",")
    segs = json.load(open(SEGS))
    byline = collections.defaultdict(list)
    for s in segs:
        byline[s["line"]].append(s)
    for ln in byline:
        byline[ln].sort(key=lambda s: s["idx"])

    import ufoLib2
    ufo = ufoLib2.Font.open(str(ROOT / "revival/ufo/GrecsDuRoi.ufo"))
    adv = {g.name: g.width for g in ufo}

    cache = {}

    def line_img(ln):
        im = cache.get(ln)
        if im is None:
            for sp in ("train", "val", "test"):
                q = ICDAR / "images" / sp / (ln + ".png")
                if q.exists():
                    im = Image.open(q).convert("L")
                    break
            if len(cache) > 400:
                cache.clear()
            cache[ln] = im
        return im

    HARV.mkdir(parents=True, exist_ok=True)
    ledger = {}
    census_all = {}
    for g in slots:
        seq = LIGS[g]
        comps = [L2G[c] for c in seq]
        if any(c not in adv for c in comps):
            print(f"{g}: NO MASTER for {comps}, skip")
            continue
        # expected ink width: sum of master INK widths (advance - 2*sb)
        ink_w = 0
        for c in comps:
            gsrc = ufo[c]
            xs = [p.x for cn in gsrc for p in cn]
            ink_w += (max(xs) - min(xs)) if xs else 0
        expect_px = ink_w * UPM2PX
        cands = []
        census = collections.Counter()
        total = 0
        for ln in sorted(byline):
            B = base_str(read_label(ln))
            ss = {s["idx"]: s for s in byline[ln]}
            pos = B.find(seq)
            while pos >= 0:
                k = pos
                pos = B.find(seq, pos + 1)
                total += 1
                if not all(i in ss for i in range(k, k + len(seq))):
                    census["no-segs"] += 1
                    continue
                win = [ss[i] for i in range(k, k + len(seq))]
                # HARD identity gate: each segment's recorded base letter
                # must equal the label letter (case/space folded). Lines
                # whose segmentation drifts vs the label (punctuation or
                # supers tokens consumed an idx) fail here, not downstream.
                exp = [seq[j] for j in range(len(seq))]
                got = [(s.get("base") or "").strip().lower()
                       for s in win]
                if got != exp:
                    census["base-mismatch"] += 1
                    continue
                gaps = [win[j + 1]["box"][0] - win[j]["box"][1]
                        for j in range(len(win) - 1)]
                ig = int(max(gaps))
                census["fused<=2" if ig <= 2 else
                       "near<=6" if ig <= 6 else
                       "touching<=12" if ig <= 12 else "airy"] += 1
                if ig > a.gap_cap:
                    continue
                prev = [s["box"][1] for s in byline[ln] if s["idx"] == k - 1]
                nxt = [s["box"][0] for s in byline[ln]
                       if s["idx"] == k + len(seq)]
                st = min(s["box"][0] for s in win)
                en = max(s["box"][1] for s in win)
                ng = min(st - prev[0] if prev else 999,
                         nxt[0] - en if nxt else 999)
                if ng < a.min_neigh:
                    census["tight-flank"] += 1
                    continue
                im = line_img(ln)
                if im is None:
                    continue
                a0 = np.asarray(im, float)
                x0, x1 = max(0, st - PAD), min(im.width, en + PAD)
                ink = (a0[:, x0:x1] < a.ink_t).astype(np.uint8)
                if a.ink_t != INK_T:
                    ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE,
                                           np.ones((3, 3), np.uint8))
                n, lab, stt, _ = cv2.connectedComponentsWithStats(ink, 8)
                if n < 2:
                    continue
                wx0, wx1 = st - x0, en - x0
                cand = [i for i in range(1, n)
                        if stt[i, 0] < wx1 + 2
                        and stt[i, 0] + stt[i, 2] > wx0 - 2
                        and stt[i, 4] >= 40]
                if not cand:
                    continue
                big = max(cand, key=lambda i: stt[i, 4])
                base_row = int(stt[big, 1] + stt[big, 3])
                bh = int(stt[big, 3])
                if bh > 1.5 * 147 or bh < XH_PX * 0.6:
                    census["band"] += 1
                    continue
                w = x1 - x0
                wr = w / expect_px
                if not (0.60 <= wr <= 1.40):
                    census["width"] += 1
                    continue
                y0 = max(0, base_row - int(1.2 * 147))
                y1 = min(a0.shape[0], base_row + int(DEEP_PX) + 3)
                # stray ink OUTSIDE the window x-range inside the body band
                band = ink[base_row - int(XH_PX):base_row + 3, :]
                outband = int(band[:, :max(0, wx0 - 1)].sum()
                              + band[:, min(band.shape[1], wx1 + 2):].sum())
                cands.append(dict(
                    line=ln, k=k, ig=ig, ng=ng, wr=wr, stray=outband,
                    crop=im.crop((x0, y0, x1, y1)), box=(x0, y0, x1, y1),
                    bands=[[int(ss[i]["box"][0] - x0),
                            int(ss[i]["box"][1] - x0)]
                           for i in range(k, k + len(seq))],
                    score=abs(ig) * 2.0 + abs(wr - 1.0) * 60
                    + min(ng, 24) * 0.2 + outband * 0.05))
        cands.sort(key=lambda c: c["score"])
        top = cands[:a.per]
        ledger[g] = []
        tiles = []
        if a.write:
            d = EXDIR / g
            d.mkdir(parents=True, exist_ok=True)
            # ranking replaced the previous candidate set: clear stale
            # ligature crops ONCE (not inside the loop -- globbing lig*.png
            # per-iteration deleted the files written earlier in the loop)
            for old in d.glob("lig*.png"):
                old.unlink()
        for i, c in enumerate(top):
            fn = f"lig{i+1:03d}.png"
            d = EXDIR / g
            if a.write:
                c["crop"].save(d / fn)
            ledger[g].append({"path": f"revival/exemplars/{g}/{fn}",
                              "line": c["line"], "box": list(c["box"]),
                              "bands": c["bands"], "internal_gap": c["ig"],
                              "neigh_gap": c["ng"],
                              "width_ratio": round(c["wr"], 3),
                              "stray_px": c["stray"],
                              "score": round(c["score"], 2)})
            im2 = cv2.resize(np.asarray(c["crop"]), None, fx=2, fy=2,
                             interpolation=cv2.INTER_NEAREST)
            im2 = cv2.copyMakeBorder(im2, 14, 4, 4, 4,
                                     cv2.BORDER_CONSTANT, value=200)
            cv2.putText(im2, f"{i+1} g{c['ig']} w{c['wr']:.2f} n{c['ng']}",
                        (5, 11), cv2.FONT_HERSHEY_SIMPLEX, 0.35, 0, 1)
            tiles.append(im2)
        if tiles:
            H = max(t.shape[0] for t in tiles)
            W = sum(t.shape[1] for t in tiles) + 2 * len(tiles) + 4
            row = np.full((H, W), 235, np.uint8)
            x = 0
            for t in tiles:
                t2 = cv2.copyMakeBorder(t, 0, H - t.shape[0], 0, 0,
                                        cv2.BORDER_CONSTANT, value=235)
                row[:H, x:x + t2.shape[1]] = t2
                x += t2.shape[1] + 2
            cv2.imwrite(str(HARV / f"sheet_{g}.png"), row)
        census["total_occurrences"] = total
        census["admitted"] = len(cands)
        census["written"] = len(top)
        census_all[g] = dict(census)
        print(f"{g:5s}: wrote {len(top)}/{len(cands)} admitted | census "
              f"{dict(census)}")
    led_p = HARV / "ledger.json"
    merged = json.loads(led_p.read_text()) if led_p.is_file() else {}
    merged.update(ledger)
    led_p.write_text(json.dumps(merged, indent=1))
    cen_p = HARV / "census.json"
    cen_m = json.loads(cen_p.read_text()) if cen_p.is_file() else {}
    cen_m.update(census_all)
    cen_p.write_text(json.dumps(cen_m, indent=1))
    print("wrote", led_p, "and", cen_p, "(--write to emit exemplars)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
