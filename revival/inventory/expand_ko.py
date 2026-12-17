#!/usr/bin/env python3
"""P3c KO (t_46cd680d): re-pool capital/titling slots with a vision-confirmed seed.

The 0fcdfc0 re-harvest scored candidates against a MEDOID built from the
contaminated slot itself, so merged-neighbour crops kept recruiting similar
crops (Nu/Pi: nearly every punch IoU<0.40 vs the vote; Gamma/Eta: bimodal
IoU populations = two typefaces in one slot). This tool re-pools a slot from
scratch:

  * seed  = a crop vision-QC'd clean on the t_46cd680d sheets (per letter),
  * pool  = ICDAR crops whose word aligns 1:1 onto its GT text (first letter
            of a word, or any interior letter whose ink runs segment 1:1),
            for .titling slots only the ground-truth verified PDF title bands,
  * gate  = largest-CC isolation, then NCC >= NCC_MIN and shape IoU >= IOU_MIN
            against the SEED (both masks bbox-cropped, height-normalised,
            centre-aligned), plus an aspect-ratio band vs the seed. Detached
            floating marks above the letter are tolerated: revival_trace's
            mark-floor removes them at vote time.
  * slots are body-capital Cursive types and titling slots are the roman
            title types; the two never share a slot (class-B physical-scale
            frames make cross-type IoU bimodal).

The slot directory is rewritten 001..N in descending seed agreement and
revival/inventory/john1.json is updated in place. Usage:

    python3 revival/inventory/expand_ko.py <gname> [gname ...] [--dry]
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
from pathlib import Path

import cv2
import fitz
import numpy as np
from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
import crop_engine as ce  # noqa: E402

# operate on THIS checkout's exemplars/inventory (worktree-safe)
ce.EXEMPLARS = ROOT / "revival/exemplars"
EXEMPLARS = ce.EXEMPLARS
PDF = ce.PDF
INVENTORY = HERE / "john1.json"

NCC_MIN = 0.62
IOU_MIN = 0.55
ASPECT_TOL = 0.30          # |w/h - seed_w/h| / (seed_w/h)
TARGET = 8
MAX_POOL = 240

# vision-QC'd clean seeds (2026-12-17 review of per-letter contact sheets,
# tile verdicts recorded on card t_46cd680d)
SEEDS = {
    "Gamma": "cap-Gamma/006.png",
    "Epsilon": "cap-Epsilon/002.png",
    "Eta": "cap-Eta/003.png",
    "Theta": "cap-Theta/004.png",
    "Kappa": "cap-Kappa/004.png",
    "Lambda": "cap-Lambda/002.png",
    "Mu": "cap-Mu/004.png",
    "Nu": "Nu.titling/001.png",       # every legacy cap-Nu crop merged a neighbour
    "Pi": "cap-Pi/003.png",
    "Upsilon": "cap-Upsilon/001.png",
    "Lambda.titling": "Lambda.titling/003.png",
    "Tau.titling": "Tau.titling/008.png",
}


def load_mask(path):
    im = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if im is None:
        raise SystemExit(f"unreadable seed {path}")
    return im < 180


def crop_bbox(mask):
    ys, xs = np.where(mask)
    return ys.min(), ys.max() + 1, xs.min(), xs.max() + 1


def norm64(mask):
    y0, y1, x0, x1 = crop_bbox(mask)
    c = mask[y0:y1, x0:x1].astype(np.float32)
    w = max(1, round(c.shape[1] * 64 / c.shape[0]))
    r = cv2.resize(c, (w, 64), interpolation=cv2.INTER_AREA)
    return r > 0.5


def seed_score(seed, cand):
    s, c = norm64(seed), norm64(cand)
    w = max(s.shape[1], c.shape[1]) + 8

    def pad(m):
        cv = np.zeros((64, w), bool)
        off = (w - m.shape[1]) // 2
        cv[:, off:off + m.shape[1]] = m
        return cv
    s, c = pad(s), pad(c)
    iou = (s & c).sum() / max(1, (s | c).sum())
    a = s.astype(np.float32) - s.mean()
    b = c.astype(np.float32) - c.mean()
    ncc = float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum() + 1e-9))
    return iou, ncc


def largest_cc(mask):
    m = mask.astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    if n < 2:
        return mask
    areas = {i: int(st[i, 4]) for i in range(1, n)}
    bi = max(areas, key=areas.get)
    return lab == bi


def png_bytes(im):
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def icdar_pool(gname):
    """Crops of gname from ICDAR lines with a full 1:1 word alignment:
    first-letter runs and 1:1-segmented interiors. First runs do NOT
    require the rest of the word to segment 1:1 (a clean capital often
    sits in a word whose remaining letters fuse); the seed gate filters
    merged neighbours."""
    out = []
    for png_path, gt in ce.iter_icdar():
        if len(out) >= MAX_POOL:
            return out
        words = ce.clean_gt(gt).split()
        if not words:
            continue
        try:
            im = Image.open(png_path).convert("RGB")
        except OSError:
            continue
        h = im.height
        boxes = ce.word_boxes(ce.ink_profile(im), h)
        pairs = ce.align_equal_or_dtw(words, boxes)
        if not pairs or len(pairs) != len(words):
            continue
        for word, (xa, xb) in pairs:
            if word.strip(".,;:·’'`()[]¬") in ce.LIG_WORDS:
                continue
            letters = ce.greek_letters(word)
            if gname not in letters:
                continue
            sub = im.crop((max(0, xa - 2), 0, min(im.width, xb + 2), h))
            sub_runs = ce.merge_close_runs(
                ce.runs_from_profile(ce.ink_profile(sub), sub.height), gap=2)
            if not sub_runs:
                continue
            if letters[0] == gname:
                ra, rb = sub_runs[0]
                if (rb - ra) <= h * 1.2:
                    crop = ce.tight_crop(sub, (ra, 0, rb, sub.height), pad=1)
                    if crop is not None:
                        out.append(crop)
                        if len(out) >= MAX_POOL:
                            return out
            if len(sub_runs) != len(letters):
                continue
            for g, (ra, rb) in zip(letters, sub_runs):
                if g != gname:
                    continue
                crop = ce.tight_crop(sub, (ra, 0, rb, sub.height), pad=1)
                if crop is not None:
                    out.append(crop)
                    if len(out) >= MAX_POOL:
                        return out
    return out


_rendered = {}


def pdf_page_img(n):
    if n not in _rendered:
        doc = _rendered.setdefault("_doc", fitz.open(str(PDF)))
        page = doc.load_page(n - 1)
        zoom = 2400 / page.rect.width
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        _rendered[n] = Image.frombytes("RGB", (pix.width, pix.height),
                                       pix.samples)
    return _rendered[n]


def pdf_pool(gname):
    """Titling crops of gname from ground-truth verified title bands."""
    base = gname.replace(".titling", "")
    out = []
    for n, (f0, f1), expected in ce.VERIFIED_TITLES:
        im = pdf_page_img(n)
        h = im.height
        lo, hi = int(h * f0), int(h * f1)
        for (a, b) in ce._line_bands(im):
            if a < lo or b > hi:
                continue
            band = im.crop((0, a, im.width, b))
            if band.height < 20:
                continue
            matches = ce.segment_known_band(band, expected)
            if not matches:
                continue
            for g, (x0, x1) in matches:
                if g != base:
                    continue
                crop = ce.tight_crop(band, (x0, 0, x1, band.height), pad=1)
                if crop is not None:
                    out.append(crop)
    return out


def slot_dir(gname):
    d = EXEMPLARS / (f"cap-{gname}" if "." not in gname else gname)
    return d


def expand(gname, dry=False):
    seed = load_mask(EXEMPLARS / SEEDS[gname])
    s_y0, s_y1, s_x0, s_x1 = crop_bbox(largest_cc(seed))
    seed_aspect = (s_x1 - s_x0) / (s_y1 - s_y0)
    d = slot_dir(gname)
    # re-gate the slot's own crops too: a legacy crop that matches the
    # seed (incl. the seed itself) legitimately stays in the pool
    own = []
    if d.is_dir():
        own = [Image.open(p).convert("L") for p in sorted(d.glob("*.png"))]
    pool = own + (pdf_pool(gname) if ".titling" in gname
                  else icdar_pool(gname))
    scored, digests = [], set()
    for crop in pool:
        arr = np.array(ImageOps.grayscale(crop))
        if arr.shape[0] < 15 or arr.shape[1] < 4:
            continue
        m = largest_cc(mask_of := (arr < 180))
        if m.sum() < 30:
            continue
        y0, y1, x0, x1 = crop_bbox(m)
        ar = (x1 - x0) / (y1 - y0)
        if abs(ar - seed_aspect) / seed_aspect > ASPECT_TOL:
            continue
        iou, ncc = seed_score(seed, m)
        if ncc < NCC_MIN or iou < IOU_MIN:
            continue
        # tight-crop the largest-CC region for the saved crop
        sub = arr[max(0, y0 - 3):y1 + 3, max(0, x0 - 3):x1 + 3]
        out_im = Image.fromarray(sub)
        raw = png_bytes(out_im)
        dg = hashlib.sha256(raw).hexdigest()
        if dg in digests:
            continue
        digests.add(dg)
        scored.append(((iou + ncc) / 2, iou, ncc, out_im))
    scored.sort(key=lambda t: -t[0])
    chosen = scored[:TARGET]
    print(f"{gname}: pool {len(pool)} pass {len(scored)} chosen {len(chosen)}")
    for rank, (sc, iou, ncc, im) in enumerate(chosen):
        print(f"  {rank + 1:03d} ncc={ncc:.3f} iou={iou:.3f} "
              f"{im.size[0]}x{im.size[1]}")
    if dry:
        return
    if d.is_dir():
        for p in d.glob("*.png"):
            p.unlink()
    d.mkdir(parents=True, exist_ok=True)
    paths = []
    for rank, (_, _, _, im) in enumerate(chosen):
        p = d / f"{rank + 1:03d}.png"
        p.write_bytes(png_bytes(im))
        paths.append(p)
    inv = json.loads(INVENTORY.read_text())
    for s in inv["slots"]:
        if s["gname"] == gname:
            s["exemplars"] = [str(p.relative_to(ROOT)) for p in paths]
            break
    else:
        raise SystemExit(f"{gname}: no inventory slot")
    INVENTORY.write_text(json.dumps(inv, ensure_ascii=False, indent=2))
    print(f"  wrote {d}/ 001..{len(paths):03d} + john1.json")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("gname", nargs="+")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    for g in a.gname:
        expand(g, dry=a.dry)
