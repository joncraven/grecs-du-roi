#!/usr/bin/env python3
"""P5 (t_f19e5e23): draw John 1 ligature masters from harvested exemplars.

Ligature glyphs are NEW glyphs — the 64 frozen base/marks outlines must not
move (verified with tools/qa_masters_frozen.py). Drawing method is the SAME
exemplar-averaged vote + potrace loop as tools/revival_trace.py (P3b/P3c),
imported unchanged; per-slot extraction policies follow the same rules:

  * class A/B classification is MEASURED (median body vs 42 px x-height):
    pairs containing sigma.final (ος/εις/ους) are class B (tall zone),
    everything else class A;
  * FUSE (thresh 180 + 3 px close) is inherited for slots whose sequence
    contains a letter that needs it standalone (eta, gamma, kappa …);
  * baseline policies likewise (eta-foot for τη/της/ἦν, heel default);
  * detached marks above the mark floor are dropped from the DRAWN body —
    marks stay live Unicode characters positioned by GPOS (copy-paste
    invariant); the drawn glyph is the fused consonant skeleton only;
  * no Unicode on ligature glyphs: they are GSUB-only forms, cmap keeps 0
    PUA / 0 precomposed;
  * every ligature glyph carries a `top` anchor over the letter that
    TRULY carries the diacriticals in the attested corpus variants
    (variant census, /tmp enumeration archived in the card comment):
    breaths ride the diphthong's first vowel; ton's grave rides the ο;
    kai's grave rides the final ι; etc.

Usage:
    python3 tools/revival_ligatures.py <gname> [<gname>…] [--dry]
Writes into revival/ufo/GrecsDuRoi.ufo, archives consensus_vote.png into
qa-evidence/revival/<gname>/, prints geometry facts (zone exceptions
flagged). Afterwards run tools/revival_specimen.py <gname>.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np
import ufoLib2
from ufoLib2.objects import Anchor

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo_paths import EVIDENCE, ROOT  # noqa: E402
import revival_specimen as rs  # noqa: E402
import revival_trace as rt  # noqa: E402

UFO_PATH = ROOT / "revival/ufo/GrecsDuRoi.ufo"

# gname -> component letter glyph names (for policies + anchor geometry)
LIG_SEQ = {
    "ou": ["omicron", "upsilon"], "ei": ["epsilon", "iota"],
    "on": ["omicron", "nu"], "os": ["omicron", "sigma.final"],
    "au": ["alpha", "upsilon"], "kai": ["kappa", "alpha", "iota"],
    "ge": ["gamma", "epsilon"], "ton": ["tau", "omicron", "nu"],
    "hn": ["eta", "nu"], "th": ["tau", "eta"], "st": ["sigma", "tau"],
    "de": ["delta", "epsilon"], "eu": ["epsilon", "upsilon"],
    "men": ["mu", "epsilon", "nu"], "eis": ["epsilon", "iota", "sigma.final"],
    "pr": ["pi", "rho"], "twn": ["tau", "omega", "nu"],
    "ous": ["omicron", "upsilon", "sigma.final"],
    "peri": ["pi", "epsilon", "rho", "iota"], "tes": ["tau", "eta", "sigma.final"],
}
# which component letter the dominant attested diacritical sits over
# (variant census from the John 1 WH text, card comment 1678)
ANCHOR_LETTER = {
    "ou": 0, "ei": 0, "on": 0, "os": 0, "au": 0, "kai": 2, "ge": 1,
    "ton": 1, "hn": 0, "th": 1, "st": 1, "de": 1, "eu": 0, "men": 1,
    "eis": 0, "pr": 1, "twn": 1, "ous": 1, "peri": 3, "tes": 1,
}
# slots whose sequence contains a letter needing the fuse extraction alone
_NEEDS_FUSE = set(rt.FUSE)
LIG_FUSE = {g for g, seq in LIG_SEQ.items() if any(s in _NEEDS_FUSE
                                                    for s in seq)}
# eta-foot and other flat-bottom policies: any slot whose ANCHOR letter
# (or sole bottom) is flat-bottomed keeps the ink bottom == baseline
LIG_FOOT = {g for g, seq in LIG_SEQ.items()
            if seq[ANCHOR_LETTER[g]] in rt.FOOT_BASELINE
            or all(s in rt.FOOT_BASELINE for s in seq)}
# thin-diagonal / arch letters: allow vote closing to a single CC
LIG_CLOSE = {g for g, seq in LIG_SEQ.items()
             if any(s in rt.CLOSE_VOTE for s in seq)}


def ledger_entries(gname):
    led = EVIDENCE / "revival" / "ligature-harvest" / "ledger.json"
    if not led.is_file():
        return []
    import json
    return json.loads(led.read_text()).get(gname, [])


def exemplar_bands(gname):
    """Per-crop anchor-letter x-centre fractions (median) from the harvest
    ledger when present, else from band-less Phase-2 crops as None."""
    entries = ledger_entries(gname)
    fr = []
    ai = ANCHOR_LETTER[gname]
    for e in entries:
        if "bands" not in e or ai >= len(e["bands"]):
            continue
        b = e["bands"][ai]
        w = e["box"][2] - e["box"][0]
        fr.append(((b[0] + b[1]) / 2) / w)
    return float(np.median(fr)) if fr else None


def lig_stats(gname, pad=3):
    """Exemplar items for the VOTE with hard band-trim: the harvest ledger
    gives the exact x-window of the sequence inside each crop (from segs4
    segment boxes). Ink outside [bands[0][0]-pad, bands[-1][1]+pad] is
    neighbour-letter contamination (measured on pr: airy left/right
    neighbours rode into the vote, ink width 993 = 4 letters). Phase-2
    crops without ledger bands fall back to the raw body (unchanged)."""
    bodyfn = rt.body_fn(gname)[0] or rt.ta.traceable_body
    bfn = rt.baseline_fn(gname)
    path2entry = {e["path"]: e for e in ledger_entries(gname)}
    # ONLY the banded, ledger-validated crops: identity is proven against
    # segs4 base chars (revival_lig_validate.py) and the exact letter
    # x-window is known, so the neighbour-contamination trim below is
    # exact. Phase-2 isolated crops (00X.png) predate the base gate.
    pngs = sorted((ROOT / "revival/exemplars" / gname).glob("lig*.png"))
    items = []
    for p in pngs:
        e = path2entry.get(str(p.relative_to(ROOT)))
        im = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
        if im is None:
            continue
        if e and e.get("bands"):
            # FUSED extraction: the crops are word-internal ligatures -
            # at thresh 128 the fused block breaks into letter fragments
            # (ton: 3 CCs -> largest-CC picked a 15px stem, floating the
            # vote baseline). thresh 180 + 3px close (the proven FUSE
            # recipe) fuses the whole ligature to one CC; band-trim to
            # the exact letter window removes touching neighbours BEFORE
            # the CC step so airy flanks cannot ride in.
            x0 = max(0, e["bands"][0][0] - pad)
            x1 = min(im.shape[1], e["bands"][-1][1] + pad)
            ink = (im < rt.FUSE_INK_T).astype(np.uint8)
            ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE,
                                   np.ones((3, 3), np.uint8))
            win = np.zeros(ink.shape, bool)
            win[:, x0:x1] = True
            ink &= win
            n, lab, st, _ = cv2.connectedComponentsWithStats(ink, 8)
            if n < 2:
                continue
            areas = {i: int(st[i, 4]) for i in range(1, n)}
            bi = max(areas, key=areas.get)
            keep = (lab == bi)
            # mark floor: a CC entirely above (baseline - xheight - 1) is a
            # detached accent (rt.fuse_body rule); accents stay live
            # Unicode glyphs placed by GPOS (copy-paste invariant).
            ys = np.where(ink.any(axis=1))[0]
            mark_top = int(ys[-1]) - rt.CORPUS_XH_PX - 1
            for i in range(1, n):
                if i == bi:
                    continue
                if st[i, 1] + st[i, 3] <= mark_top:
                    keep &= ~(lab == i)
            # below-baseline tail fragments (rho/pi/phi descenders)
            bx, by, bw, bh = st[bi, :4]
            base_est = rs.body_baseline(keep)
            for i in range(1, n):
                if i == bi or areas[i] < 6:
                    continue
                cx, cy, cw, ch = st[i, :4]
                if cy >= base_est - 2 and cy + ch > base_est + 2 \
                        and cx < bx + bw + 2 and cx + cw > bx - 2:
                    keep |= (lab == i)
        else:
            keep = bodyfn(p)
        base = bfn(keep)
        top = rs.body_top(keep)
        items.append((keep, base, max(1, base - top)))
    if len(items) < 4:
        raise SystemExit(f"{gname}: {len(items)} trimmed exemplars (need >=4)")

    # Objective variant filter via body-height MODE clustering. The
    # baseline drifts with each physical text line (up to ~40px across the
    # corpus) so it is not a cluster key; body height IS sort-invariant,
    # and fused accents (grave/circumflex bridged onto the letters by the
    # fuse close) inflate body_top -> inflated h (ton clean 41..46 vs
    # contaminated 116..117; eis 41..46 vs 74..83). Take the largest
    # group of crops whose body heights agree within 15%; the survivors
    # are the clean same-sort punches and the heel baseline registers them.
    hs = np.array([h for _, _, h in items])
    order = np.argsort(hs)
    best_js = []
    for lo in range(len(items)):
        hi = hs[order[lo]] * 1.15
        js = [j for j in range(lo, len(items)) if hs[order[j]] <= hi]
        if len(js) > len(best_js):
            best_js = js
    keep_i = [items[i] for i in order[best_js]]
    if len(keep_i) < 3:
        raise SystemExit(f"{gname}: body-height mode group only "
                         f"{len(keep_i)} crops of {len(items)} — "
                         "unregisterable sort variance")
    if len(keep_i) < len(items):
        print(f"  ({gname}: body-h mode cluster kept {len(keep_i)}/"
              f"{len(items)} crops, h med "
              f"{np.median(hs[order[best_js]]):.0f}px)")
    items = keep_i
    return items, float(np.median([h for _, _, h in items]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("gnames", nargs="+")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--fuse", action="store_true", default=None)
    a = ap.parse_args()

    upm = rs.load_metrics()
    for gname in a.gnames:
        if gname not in LIG_SEQ:
            raise SystemExit(f"unknown ligature slot {gname}")
        # policies are the letter policies for the SEQUENCE's members
        use_fuse = gname in LIG_FUSE
        saved = set(rt.FUSE)
        if use_fuse:
            rt.FUSE.add(gname)
        saved_foot = set(rt.FOOT_BASELINE)
        if gname in LIG_FOOT:
            rt.FOOT_BASELINE.add(gname)
        saved_close = set(rt.CLOSE_VOTE)
        if gname in LIG_CLOSE:
            rt.CLOSE_VOTE.add(gname)
        try:
            items, med = lig_stats(gname)
            ratio = med / rt.CORPUS_XH_PX
            align = "left"
            # Word-internal crops are the SAME physical sort size as the
            # base letters (no isolated-punch size inflation), so the
            # class-B physical method (one constant scale px->upm via the
            # frozen em) is the right vote for every ligature slot; the
            # class-A per-crop body normalization would amplify any
            # residual anchor outlier by rescaling it to body height.
            ws = np.array([b.shape[1] for b, _, _ in items])
            medw = np.median(ws)
            sel = np.where(np.abs(ws - medw) <= 0.2 * medw)[0]
            if len(sel) >= 4 and len(sel) < len(items):
                items = [items[i] for i in sel]
                print(f"  ({gname}: kept median-width cluster "
                      f"{len(sel)}/{len(ws)} crops)")
            ws = np.array([b.shape[1] for b, _, _ in items])
            jitter = ws.max() / max(1, ws.min())
            f = rt.VOTE_BODY_H / med
            bodies = [rt.scale_mask(k, f) for k, _, _ in items]
            bases = [b * f for _, b, _ in items]
            if jitter > 1.3:
                bodies, bases = rt.register_align(bodies, bases)
            vote, base_row = rt.paste_vote(bodies, bases, align)
            scale = rt.UPM_PER_ICDAR_PX / f
            klass = "B" if ratio > 1.05 else "A"

            ev = EVIDENCE / "revival" / gname
            ev.mkdir(parents=True, exist_ok=True)
            span = int(ratio * rt.VOTE_BODY_H * 0.85) + 30
            crop = slice(max(0, base_row - span), base_row + span)
            cv2.imwrite(str(ev / "consensus_vote.png"),
                        (255 - 255 * np.clip(vote[crop], 0, 1)
                         ).astype(np.uint8))

            maj = rt.MAJ_INK.get(gname, rt.ta.MAJORITY)
            ink = vote >= maj
            if gname in rt.CLOSE_VOTE:
                L = rt.close_to_single(ink)
                if isinstance(L, int):
                    ink = cv2.morphologyEx(
                        ink.astype(np.uint8), cv2.MORPH_CLOSE,
                        np.ones((L, L), np.uint8)).astype(bool)
            majh = rt.MAJ_HOLE.get(gname)
            if majh is not None:
                ink = rt.fill_counter_hole(ink, vote, majh)
            binimg = ((~ink) * 255).astype(np.uint8)
            big = cv2.resize(binimg, (binimg.shape[1] * rt.ta.TRACE_UP,
                                      binimg.shape[0] * rt.ta.TRACE_UP),
                             interpolation=cv2.INTER_NEAREST)
            import potrace
            bpm = potrace.Bitmap(big)
            path = bpm.trace(turdsize=rt.ta.TURD_PX * rt.ta.TRACE_UP,
                             turnpolicy=potrace.POTRACE_TURNPOLICY_BLACK,
                             alphamax=1.0, opticurve=1, opttolerance=0.2)
            contours = []
            for curve in path:
                start = curve[-1].end_point
                pts = [(start.x / rt.ta.TRACE_UP,
                        start.y / rt.ta.TRACE_UP)]
                for seg in curve:
                    e = (seg.end_point.x / rt.ta.TRACE_UP,
                         seg.end_point.y / rt.ta.TRACE_UP)
                    if hasattr(seg, "c1"):
                        pts.append(("C", (seg.c1.x / rt.ta.TRACE_UP,
                                          seg.c1.y / rt.ta.TRACE_UP),
                                    (seg.c2.x / rt.ta.TRACE_UP,
                                     seg.c2.y / rt.ta.TRACE_UP), e))
                    else:
                        pts.append(("L", e))
                contours.append(pts)

            island_min = rt.ISLAND_MIN_UM2_DEFAULT / (scale ** 2)
            big_enough = [c for c in contours
                          if abs(rt.ta.area(c)) >= max(
                              (rt.ta.TURD_PX * 2) ** 2, island_min)]
            upm_c = rt.ta.upm_contours(big_enough, scale, base_row)
            pts = [p for c in upm_c for p in ([c[0]]
                                              + [s[-1] for s in c[1]])]
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            ink_w, ink_top, ink_bot = max(xs) - min(xs), max(ys), min(ys)
            sb = upm["sidebearingMedian"]
            advance = round(ink_w + 2 * sb)
            zone = ""
            if (ink_top > upm["ascenderZoneP90"]
                    or ink_bot < -upm["descenderDeepP90"]):
                zone = "  ZONE EXCEPTION (frozen -211..565)"
            print(f"{gname}: class {klass} (median body {med:.0f}px = "
                  f"{ratio:.2f} xh), contours {len(upm_c)}, ink w {ink_w:.0f} "
                  f"top {ink_top:.0f} bot {ink_bot:.0f}, advance {advance}, "
                  f"lsb {sb}{zone}")
        finally:
            rt.FUSE.clear()
            rt.FUSE |= saved
            rt.FOOT_BASELINE.clear()
            rt.FOOT_BASELINE |= saved_foot
            rt.CLOSE_VOTE.clear()
            rt.CLOSE_VOTE |= saved_close
        if a.dry:
            print(f"{gname}: (dry; UFO untouched)")
            continue

        # top anchor x over the attested mark carrier letter
        frac = exemplar_bands(gname)
        if frac is None:
            frac = (ANCHOR_LETTER[gname] + 0.5) / len(LIG_SEQ[gname])
        anchor_x = round(sb + frac * ink_w)
        anchor_y = upm["xHeight"] + 18

        font = ufoLib2.Font.open(str(UFO_PATH))
        g = font.newGlyph(gname) if gname not in font else font[gname]
        g.clear()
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
                    pen.curveTo((c1[0] + ox, c1[1]),
                                (c2[0] + ox, c2[1]),
                                (e[0] + ox, e[1]))
            pen.closePath()
        g.anchors = [Anchor(name="top", x=anchor_x, y=anchor_y)]
        font.save(str(UFO_PATH), overwrite=True)
        print(f"{gname}: saved top anchor ({anchor_x},{anchor_y}) "
              f"[carrier letter {LIG_SEQ[gname][ANCHOR_LETTER[gname]]}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
