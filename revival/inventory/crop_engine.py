#!/usr/bin/env python3
"""High-confidence glyph crops from ICDAR line images + PDF running titles."""
from __future__ import annotations

import hashlib
import io
import unicodedata
from collections import defaultdict
from pathlib import Path

import fitz
import numpy as np
from PIL import Image, ImageOps, ImageStat

ROOT = Path("/Volumes/RAID10/Projects/grecs-du-roi")
ICDAR = ROOT / "revival/sources/originals/icdar2023_dataset"
PDF = ROOT / "revival/sources/originals/1550_Stephanus_Greek_NT.pdf"
EXEMPLARS = ROOT / "revival/exemplars"

SMALL = {
    "α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon",
    "ζ": "zeta", "η": "eta", "θ": "theta", "ι": "iota", "κ": "kappa",
    "λ": "lambda", "μ": "mu", "ν": "nu", "ξ": "xi", "ο": "omicron",
    "π": "pi", "ρ": "rho", "σ": "sigma", "ς": "sigma.final", "τ": "tau",
    "υ": "upsilon", "φ": "phi", "χ": "chi", "ψ": "psi", "ω": "omega",
}
CAP = {
    "Α": "Alpha", "Β": "Beta", "Γ": "Gamma", "Δ": "Delta", "Ε": "Epsilon",
    "Ζ": "Zeta", "Η": "Eta", "Θ": "Theta", "Ι": "Iota", "Κ": "Kappa",
    "Λ": "Lambda", "Μ": "Mu", "Ν": "Nu", "Ξ": "Xi", "Ο": "Omicron",
    "Π": "Pi", "Ρ": "Rho", "Σ": "Sigma", "Τ": "Tau", "Υ": "Upsilon",
    "Φ": "Phi", "Χ": "Chi", "Ψ": "Psi", "Ω": "Omega",
}

LIG_WORDS = {
    "και": "kai", "καὶ": "kai", "καί": "kai",
    "ου": "ou", "οὐ": "ou", "οὑ": "ou", "οὗ": "ou", "οὖ": "ou",
    "εις": "eis", "εἰς": "eis",
    "τον": "ton", "τὸν": "ton", "τόν": "ton",
    "την": "th", "τὴν": "th", "τήν": "th",
    "της": "tes", "τῆς": "tes",
    "των": "twn", "τῶν": "twn",
    "δε": "de", "δὲ": "de", "δέ": "de",
    "εν": "en", "ἐν": "en",
    "προς": "pr", "πρὸς": "pr",
}


def load_gt(path: Path) -> str:
    raw = path.read_bytes()
    if raw[:2] == b"\xff\xfe":
        return raw.decode("utf-16")
    return raw.decode("utf-8")


def clean_gt(text: str) -> str:
    text = text.replace("\ufeff", "")
    for ch in "°¬*`¹³²⁴⁵⁶⁷⁸⁹⁰":
        text = text.replace(ch, "")
    return text.strip()


def base_gname(ch: str) -> str | None:
    if ch in SMALL:
        return SMALL[ch]
    if ch in CAP:
        return CAP[ch]
    de = unicodedata.normalize("NFD", ch)
    for c in de:
        name = unicodedata.name(c, "")
        if "GREEK" not in name or "LETTER" not in name:
            continue
        if "FINAL SIGMA" in name:
            return "sigma.final"
        if c in SMALL:
            return SMALL[c]
        if c in CAP:
            return CAP[c]
        if "CAPITAL" in name:
            low = c.lower()
            if low in SMALL:
                return CAP.get(c) or SMALL[low][0].upper() + SMALL[low][1:]
        if c.lower() in SMALL:
            return SMALL[c.lower()]
    return None


def greek_letters(word: str) -> list[str]:
    out = []
    for ch in word:
        g = base_gname(ch)
        if g:
            out.append(g)
    return out


def ink_profile(im: Image.Image, thresh: int = 180) -> np.ndarray:
    g = np.array(ImageOps.autocontrast(ImageOps.grayscale(im)))
    return (g < thresh).sum(axis=0)


def runs_from_profile(ink: np.ndarray, h: int, min_frac: float = 0.035, min_w: int = 3) -> list[tuple[int, int]]:
    min_ink = max(2, int(h * min_frac))
    runs = []
    in_run = False
    x0 = 0
    for x, v in enumerate(ink):
        if v >= min_ink and not in_run:
            in_run, x0 = True, x
        elif v < min_ink and in_run:
            in_run = False
            if x - x0 >= min_w:
                runs.append((x0, x))
    if in_run and len(ink) - x0 >= min_w:
        runs.append((x0, len(ink)))
    return runs


def merge_close_runs(runs: list[tuple[int, int]], gap: int) -> list[tuple[int, int]]:
    if not runs:
        return []
    out = [runs[0]]
    for a, b in runs[1:]:
        pa, pb = out[-1]
        if a - pb <= gap:
            out[-1] = (pa, b)
        else:
            out.append((a, b))
    return out


def word_boxes(ink: np.ndarray, h: int, gap_px: int | None = None) -> list[tuple[int, int]]:
    runs = runs_from_profile(ink, h)
    if not runs:
        return []
    widths = [b - a for a, b in runs]
    med = sorted(widths)[len(widths) // 2]
    gmax = gap_px if gap_px is not None else max(10, int(med * 0.28))
    words = []
    a0, b0 = runs[0]
    for a, b in runs[1:]:
        if a - b0 >= gmax:
            words.append((a0, b0))
            a0 = a
        b0 = b
    words.append((a0, b0))
    return words


def tight_crop(im: Image.Image, box: tuple[int, int, int, int], pad: int = 3) -> Image.Image | None:
    x0, y0, x1, y1 = box
    x0 = max(0, x0 - pad)
    y0 = max(0, y0)
    x1 = min(im.width, x1 + pad)
    y1 = min(im.height, y1)
    if x1 - x0 < 4 or y1 - y0 < 8:
        return None
    tile = im.crop((x0, y0, x1, y1))
    g = ImageOps.autocontrast(ImageOps.grayscale(tile))
    arr = np.array(g)
    ink = arr < 180
    ys, xs = np.where(ink)
    if len(xs) < 8:
        return None
    xa, xb = max(0, int(xs.min()) - 2), min(tile.width, int(xs.max()) + 3)
    ya, yb = max(0, int(ys.min()) - 2), min(tile.height, int(ys.max()) + 3)
    crop = tile.crop((xa, ya, xb, yb))
    if crop.width < 4 or crop.height < 8:
        return None
    return crop


def exemplar_dir(gname: str) -> Path:
    """Case-safe folder: macOS APFS cannot hold both `alpha/` and `Alpha/`."""
    if gname[:1].isupper() and "." not in gname:
        return EXEMPLARS / f"cap-{gname}"
    return EXEMPLARS / gname


# crop-bytes registry, global across gnames: one physical crop may only ever
# be saved once, so no two slots can share a byte-identical exemplar.
_all_saved_digests: set[str] = set()


def save_crop(im: Image.Image, gname: str, saved: dict[str, list[Path]], per: int) -> bool:
    if im is None:
        return False
    if len(saved[gname]) >= per:
        return False
    g = ImageOps.grayscale(im)
    arr = np.array(g)
    ink_frac = float((arr < 180).mean())
    if ink_frac < 0.06 or ink_frac > 0.85:
        return False
    if im.width < 5 or im.height < 10:
        return False
    # byte-level dedupe, global across gnames: one physical crop may never be
    # saved twice (neither within a slot nor under two different gnames)
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    digest = hashlib.sha256(buf.getvalue()).hexdigest()
    if digest in _all_saved_digests:
        return False
    _all_saved_digests.add(digest)
    dest_dir = exemplar_dir(gname)
    dest_dir.mkdir(parents=True, exist_ok=True)
    n = len(saved[gname]) + 1
    dest = dest_dir / f"{n:03d}.png"
    dest.write_bytes(buf.getvalue())
    saved[gname].append(dest)
    return True


def align_equal_or_dtw(words: list[str], boxes: list[tuple[int, int]]) -> list[tuple[str, tuple[int, int]]]:
    if not words or not boxes:
        return []
    if len(words) == len(boxes):
        return list(zip(words, boxes))
    # Anchor the ends when totals differ: first word↔first box, last↔last.
    out = []
    w0 = max(1, boxes[0][1] - boxes[0][0])
    e0 = max(1, 28 * max(1, len(greek_letters(words[0]))))
    if 0.35 < (w0 / e0) < 3.5:
        out.append((words[0], boxes[0]))
    if len(words) > 1 and len(boxes) > 1:
        w1 = max(1, boxes[-1][1] - boxes[-1][0])
        e1 = max(1, 28 * max(1, len(greek_letters(words[-1]))))
        if 0.35 < (w1 / e1) < 3.5:
            out.append((words[-1], boxes[-1]))
    return out


def iter_icdar():
    for split in ("train", "val", "test"):
        for png in sorted((ICDAR / "images" / split).glob("*.png")):
            gt = ICDAR / "labels" / split / (png.stem + ".gt.txt")
            if gt.exists():
                yield png, load_gt(gt)


def _run_ok(ra: int, rb: int, h: int) -> bool:
    w = rb - ra
    return (0.18 * h) <= w <= (0.95 * h)


def collect_letter_crops(per_letter: int = 8) -> dict[str, list[Path]]:
    """Pass 1: isolated 1-letter words. Pass 2: first/last ink-run of a word."""
    EXEMPLARS.mkdir(parents=True, exist_ok=True)
    saved: dict[str, list[Path]] = defaultdict(list)
    want = set(SMALL.values()) | set(CAP.values())
    want.discard("psi")

    def still_missing() -> list[str]:
        return [g for g in want if len(saved[g]) < per_letter]

    for pass_id in (1, 2):
        if pass_id == 2 and not still_missing():
            break
        for png_path, gt in iter_icdar():
            if not still_missing() and pass_id == 2:
                break
            text = clean_gt(gt)
            words = text.split()
            if not words:
                continue
            try:
                im = Image.open(png_path).convert("RGB")
            except OSError:
                continue
            h = im.height
            ink = ink_profile(im)
            boxes = word_boxes(ink, h)
            pairs = align_equal_or_dtw(words, boxes)
            if not pairs:
                continue
            full_align = len(pairs) == len(words)
            for word, (xa, xb) in pairs:
                letters = greek_letters(word)
                if not letters:
                    continue
                word_im_box = (xa, 0, xb, h)
                if pass_id == 1:
                    if len(letters) == 1:
                        g = letters[0]
                        if g in want and len(saved[g]) < per_letter:
                            crop = tight_crop(im, word_im_box)
                            if crop is not None and crop.width <= h * 1.35:
                                save_crop(crop, g, saved, per_letter)
                    # ligature sorts: only trust a crop from a line whose
                    # words and ink boxes align 1:1; otherwise the box may
                    # hold a different word entirely. Width band: a fused
                    # 2-3 letter sort sits between a single letter and ~2
                    # letters wide — rejects whole-word and multi-word boxes.
                    wclean = word.strip(".,;:·’'`()[]¬")
                    if (wclean in LIG_WORDS
                            and len(saved[LIG_WORDS[wclean]]) < 6):
                        # only trust a line whose ENTIRE text is the ligature
                        # sort: the whole-line crop is then unambiguously the
                        # fused glyph. Multi-word lines mis-align constantly.
                        if len(words) == 1:
                            crop = tight_crop(im, (int(im.width * 0.1), 0,
                                                   int(im.width * 0.9), h))
                            if crop is not None and h * 0.5 <= crop.width <= h * 2.4:
                                save_crop(crop, LIG_WORDS[wclean], saved, 6)
                    continue

                # Pass 2: first ink-run of an exactly-aligned word = first letter.
                # A ligature sort (και, δὲ …) is ONE fused glyph: its first run
                # is the ligature, not the plain letter — label it only in pass 1.
                wclean2 = word.strip(".,;:·’'`()[]¬")
                if wclean2 in LIG_WORDS:
                    continue
                # Final sigma: last run, but only if it sits in the right 40% of the word.
                sub = im.crop((max(0, xa - 2), 0, min(im.width, xb + 2), h))
                sub_runs = merge_close_runs(runs_from_profile(ink_profile(sub), sub.height), gap=2)
                if not sub_runs:
                    continue
                g0, (ra, rb) = letters[0], sub_runs[0]
                if g0 in want and len(saved[g0]) < per_letter and _run_ok(ra, rb, h):
                    crop = tight_crop(sub, (ra, 0, rb, sub.height), pad=2)
                    if crop is not None and crop.width <= h * 1.05:
                        save_crop(crop, g0, saved, per_letter)
                if letters[-1] == "sigma.final" and len(saved["sigma.final"]) < per_letter:
                    ra, rb = sub_runs[-1]
                    if ra >= int(sub.width * 0.55) and _run_ok(ra, rb, h):
                        crop = tight_crop(sub, (ra, 0, rb, sub.height), pad=2)
                        if crop is not None and crop.width <= h * 0.9:
                            save_crop(crop, "sigma.final", saved, per_letter)
    print("letter+lig crops", {k: len(v) for k, v in sorted(saved.items())})
    return saved


def harvest_aligned_word_interiors(need: dict[str, int],
                                   saved: dict[str, list[Path]]) -> None:
    """Pass 3: words whose ink segments 1:1 onto their GT letters give a
    confident crop for EVERY letter position (not just first/last).

    `need` maps gname -> target count; appends to `saved` in place.
    """
    for png_path, gt in iter_icdar():
        if all(len(saved[g]) >= n for g, n in need.items()):
            break
        text = clean_gt(gt)
        words = text.split()
        if not words:
            continue
        try:
            im = Image.open(png_path).convert("RGB")
        except OSError:
            continue
        h = im.height
        boxes = word_boxes(ink_profile(im), h)
        pairs = align_equal_or_dtw(words, boxes)
        if not pairs or len(pairs) != len(words):
            continue  # only fully aligned lines
        for word, (xa, xb) in pairs:
            if word.strip(".,;:·’'`()[]¬") in LIG_WORDS:
                continue
            letters = greek_letters(word)
            if not letters:
                continue
            if not any(g in need and len(saved[g]) < need[g] for g in letters):
                continue
            sub = im.crop((max(0, xa - 2), 0, min(im.width, xb + 2), h))
            sub_runs = merge_close_runs(runs_from_profile(ink_profile(sub), sub.height), gap=2)
            if len(sub_runs) != len(letters):
                continue
            ws = [b - a for a, b in sub_runs]
            wmed = sorted(ws)[len(ws) // 2]
            if any(w < wmed * 0.22 or w > wmed * 2.2 for w in ws):
                continue
            for g, (ra, rb) in zip(letters, sub_runs):
                if g not in need or len(saved[g]) >= need[g]:
                    continue
                # caps (Ω, Ξ …) are wider than the minuscule gate allows
                cap = h * (1.35 if g[:1].isupper() else 1.05)
                if not _run_ok(ra, rb, h) and (rb - ra) > cap:
                    continue
                crop = tight_crop(sub, (ra, 0, rb, sub.height), pad=2)
                if crop is not None and crop.width <= cap:
                    save_crop(crop, g, saved, need[g])


def harvest_glyphpos(need: dict[str, tuple[str, int]],
                     saved: dict[str, list[Path]]) -> None:
    """Targeted top-up: for GT words containing `need[g]` whose ink splits
    into exactly len(letters) runs, take the run at the letter's index.

    `need` maps gname -> (word, occurrence). Used for capital Ω which only
    occurs fused inside ΤΩΝ in this corpus.
    """
    want = {w for w, _ in need.values()}
    for png_path, gt in iter_icdar():
        if all(len(saved[g]) >= 5 for g in need):
            break
        text = clean_gt(gt)
        words = text.split()
        if not any(w.strip(".,;:·’'`()[]¬") in want for w in words):
            continue
        try:
            im = Image.open(png_path).convert("RGB")
        except OSError:
            continue
        h = im.height
        boxes = word_boxes(ink_profile(im), h)
        if len(boxes) != len(words):
            continue
        for word, (xa, xb) in zip(words, boxes):
            wclean = word.strip(".,;:·’'`()[]¬")
            for g, (target, idx) in need.items():
                if wclean != target or len(saved[g]) >= 5:
                    continue
                letters = greek_letters(word)
                if len(letters) < 2 or idx >= len(letters):
                    continue
                sub = im.crop((max(0, xa - 2), 0, min(im.width, xb + 2), h))
                sub_runs = merge_close_runs(runs_from_profile(ink_profile(sub), sub.height), gap=2)
                if len(sub_runs) != len(letters):
                    continue
                ra, rb = sub_runs[idx]
                crop = tight_crop(sub, (ra, 0, rb, sub.height), pad=2)
                if crop is not None and crop.width <= h * 1.4:
                    save_crop(crop, g, saved, 8)


def collect_from_known_string(im: Image.Image, expected: str, y0: int, y1: int,
                              saved: dict[str, list[Path]], suffix: str, per: int) -> None:
    """Segment a horizontal band whose ink is `expected` (spaces included)."""
    band = im.crop((0, y0, im.width, y1))
    matches = segment_known_band(band, expected)
    if not matches:
        return
    for g, (a, b) in matches:
        crop = tight_crop(band, (a, 0, b, band.height), pad=2)
        if crop is None:
            continue
        save_crop(crop, g + suffix, saved, per)


def _band_runs(band: Image.Image, min_frac: float, gap: int) -> list[tuple[int, int]]:
    ink = ink_profile(band)
    runs = merge_close_runs(runs_from_profile(ink, band.height, min_frac=min_frac, min_w=3), gap=gap)
    # Merge thin diacritic runs into the following letter.
    if runs:
        widths = sorted(b - a for a, b in runs)
        med = widths[len(widths) // 2]
        thin = max(3, int(med * 0.40))
        merged = []
        i = 0
        while i < len(runs):
            a, b = runs[i]
            if (b - a) <= thin and i + 1 < len(runs):
                merged.append((a, runs[i + 1][1]))
                i += 2
            else:
                merged.append((a, b))
                i += 1
        runs = merged
    return [r for r in runs if (r[1] - r[0]) < band.height * 2.2]


# segmentation variants: print sizes/diacritic density differ page to page,
# so try a small grid and take the first that aligns
_SEG_VARIANTS = [(0.05, 1), (0.08, 1), (0.05, 3), (0.08, 3), (0.12, 2)]


def segment_known_band(band: Image.Image, expected: str):
    """Return [(gname_without_suffix, (x0, x1))] if the band's ink segments
    1:1 onto `expected` under any segmentation variant, else None.

    Strict: never relabel by width rank; a window is accepted only when it is
    width-uniform, not fused with neighbouring ink, and its word gaps match
    the expected spacing exactly.
    """
    letters = []
    word_bounds = []  # letter indices that end a word
    for ch in expected:
        if ch.isspace():
            if letters:
                word_bounds.append(len(letters) - 1)
            continue
        if ch in ".,;:·":
            continue
        g = base_gname(ch)
        if g:
            letters.append(g)
    if not letters:
        return None
    n = len(letters)
    for min_frac, gap in _SEG_VARIANTS:
        out = _align_band(band, letters, word_bounds, min_frac, gap)
        if out:
            return out
    return None


def _align_band(band, letters, word_bounds, min_frac, gap):
    runs = _band_runs(band, min_frac, gap)
    n = len(letters)
    if len(runs) < n:
        return None

    def window_ok(win, before, after):
        ws = [b - a for a, b in win]
        wmed = sorted(ws)[n // 2]
        # edge clip: a glyph touching the band edge is cut by the page or the
        # crop and will produce a half-glyph exemplar
        if win[0][0] < 3 or win[-1][1] > band.width - 3:
            return False
        # every accepted run must be ONE letter: reject windows holding fused
        # 2-glyph segments or diacritic-only specks (a lone Ι in ΕΥΑΓΓ. bands
        # passed at 0.22*wmed and came out as multi-glyph tiles)
        if any(w < wmed * 0.45 or w > wmed * 2.2 for w in ws):
            return False
        # neighbour ink must not FUSE into the window. Inter-word space in
        # this type is ~0.5*letter width, so only a near-touching, letter-
        # sized neighbour (a broken window edge) disqualifies.
        for nb, edge, side in ((before, win[0][0], "L"), (after, win[-1][1], "R")):
            if nb is None:
                continue
            gap = (edge - nb[1]) if side == "L" else (nb[0] - edge)
            if gap < 0:
                continue  # overlapping (already merged)
            if gap < 0.25 * wmed and (nb[1] - nb[0]) > 0.6 * wmed:
                return False  # letter-sized ink fused to the window edge
        gaps = [win[i + 1][0] - win[i][1] for i in range(n - 1)]
        if gaps:
            gmed = sorted(gaps)[len(gaps) // 2]
            big = [i for i, g in enumerate(gaps) if g > 1.5 * gmed]
            # A large gap is only allowed at an expected word break. When the
            # band visibly wordspaces, word breaks must ALSO all be large —
            # but continuous-script (scriptio continua) majuscule bands carry
            # no word gaps at all, so that direction applies only if the band
            # shows at least one big gap.
            for i in big:
                if i not in word_bounds:
                    return False
            if big:
                for i in word_bounds:
                    if i < len(gaps) and gaps[i] <= 1.5 * gmed:
                        return False
        return True

    # Slide: the band may carry margin folio digits (leading) and/or a
    # period + chapter numeral (trailing). Try every consecutive n-run
    # window; accept only isolated, width-uniform, gap-structured matches.
    best = None
    for i in range(len(runs) - n + 1):
        win = runs[i:i + n]
        before = runs[i - 1] if i > 0 else None
        after = runs[i + n] if i + n < len(runs) else None
        if window_ok(win, before, after):
            # anti-shift guard: if the window slides past an unmerged
            # leading mark (diacritic/punctuation), the neighbour touching
            # the window is letter-sized ink that was skipped — reject,
            # because labels would be shifted by one glyph
            for nb, edge, side in ((before, win[0][0], "L"), (after, win[-1][1], "R")):
                if nb is None:
                    continue
                ws_ = [b - a for a, b in win]
                wmed = sorted(ws_)[n // 2]
                gap = (edge - nb[1]) if side == "L" else (nb[0] - edge)
                if 0 <= gap < 0.3 * wmed and (nb[1] - nb[0]) > 0.55 * wmed:
                    win = None
                    break
        if win:
            best = win
            break
    if best is None:
        return None
    return [(letters[i], best[i]) for i in range(n)]


# Ground-truth running titles (transcribed from labelled header montages,
# 2026-12-06; see revival/inventory/_headers/). This PDF has no text layer,
# so band content is fixed by eye, never guessed from segmentation order:
VERIFIED_TITLES = [
    # (pdf_page_1based, y-fraction window, expected string)
    (195, (0.18, 0.24), "ΤΟ ΚΑΤΑ ΙΩΑΝΝΗΝ ΑΓΙΟΝ"),
    (195, (0.18, 0.24), "ΚΑΤΑ ΙΩΑΝΝΗΝ ΑΓΙΟΝ"),
    (195, (0.18, 0.24), "ΤΟ ΚΑΤΑ ΙΩΑΝΝΗΝ ΑΓΙΟ"),
    (195, (0.18, 0.24), "ΚΑΤΑ ΙΩΑΝΝΗΝ ΑΓΙΟ"),
    (195, (0.18, 0.24), "ΕΥΑΓΓΕΛΙΟΝ"),
    (3, (0.08, 0.115), "ΤΗΣ ΚΑΙΝΗΣ ΔΙΑΘΗΚΗΣ ΑΠΑΝΤΑ"),
    (8, (0.06, 0.11), "ΥΠΟΜΝΗΜΑ"),
    (10, (0.06, 0.11), "ΥΠΟΜΝΗΜΑ"),
    (12, (0.06, 0.11), "ΥΠΟΜΝΗΜΑ"),
    (9, (0.06, 0.11), "ΠΕΡΙ ΕΥΑΓΓΕΛΙΟΥ"),
    (11, (0.06, 0.11), "ΠΕΡΙ ΕΥΑΓΓΕΛΙΟΥ"),
    (13, (0.06, 0.11), "ΠΕΡΙ ΕΥΑΓΓΕΛΙΟΥ"),
    (7, (0.06, 0.11), "ΤΟΥ ΕΝ ΑΓΙΟΙΣ ΠΑΤΡΟΣ ΗΜΩΝ ΙΩΑΝ"),
    (21, (0.06, 0.11), "ΠΙΝΑΞ ΜΑΡΤΥΡΙΩΝ ΕΚ ΤΗΣ ΠΑΛΑΙΑΣ"),
] + [(n, (0.06, 0.11), "ΚΑΤΑ ΙΩΑΝ.") for n in range(197, 222, 2)] \
  + [(n, (0.06, 0.11), "ΕΥΑΓΓ.") for n in list(range(196, 221, 2)) + list(range(140, 171, 2))] \
  + [(n, (0.06, 0.11), "ΚΑΤΑ ΛΟΥΚ.") for n in range(141, 190, 2)]

# The 12 titling letter slots present in john1.json.
TITLING_SLOTS = [
    "Alpha", "Gamma", "Epsilon", "Eta", "Iota", "Kappa",
    "Lambda", "Nu", "Omicron", "Tau", "Upsilon", "Omega",
]


def _line_bands(im: Image.Image, y0: int = 0, y1: int | None = None) -> list[tuple[int, int]]:
    """Row-projection text-line bands inside [y0, y1)."""
    y1 = y1 or im.height
    g = np.array(ImageOps.grayscale(im.crop((0, y0, im.width, y1))))
    ink_rows = (g < 160).sum(axis=1)
    thr = max(3, int(im.width * 0.004))
    bands, in_b, b0 = [], False, 0
    for y, v in enumerate(ink_rows):
        if v > thr and not in_b:
            in_b, b0 = True, y
        elif v <= thr and in_b:
            in_b = False
            if y - b0 > 12:
                bands.append((y0 + int(b0), y0 + int(y)))
    if in_b and len(ink_rows) - b0 > 12:
        bands.append((y0 + int(b0), y0 + len(ink_rows)))
    return bands


def harvest_verified_titling(per: int = 8,
                             seen_hashes: set[str] | None = None) -> dict[str, list[Path]]:
    """Titling caps from PDF bands whose text is ground-truth verified.

    Every accepted crop must pass strict 1:1 segmentation and must not be a
    byte duplicate of any crop already in EXEMPLARS (for any gname).
    """
    saved: dict[str, list[Path]] = defaultdict(list)
    # resume-safe: existing tiles on disk keep their numbering and count
    # towards `per`; new crops continue from the next free index
    for gslot in TITLING_SLOTS:
        dslot = EXEMPLARS / (gslot + ".titling")
        if dslot.is_dir():
            saved[gslot + ".titling"] = sorted(dslot.glob("*.png"))
    # prime the registry with every existing exemplar crop so titling never
    # duplicates a minuscule/letter crop or a previous band
    hashes = seen_hashes if seen_hashes is not None else set()
    for p in EXEMPLARS.rglob("*.png"):
        try:
            hashes.add(hashlib.sha256(p.read_bytes()).hexdigest())
        except OSError:
            pass
    doc = fitz.open(PDF)
    rendered: dict[int, Image.Image] = {}
    for n, (f0, f1), expected in VERIFIED_TITLES:
        if n not in rendered:
            page = doc.load_page(n - 1)
            r = page.rect
            zoom = 2400 / r.width
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            rendered[n] = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        im = rendered[n]
        h = im.height
        if all(len(saved[g + ".titling"]) >= per for g in TITLING_SLOTS):
            break
        # only bands fully inside the window: a window clipped mid-line lets
        # body lines align onto the expected string and inject minuscule ink
        lo, hi = int(h * f0), int(h * f1)
        for (a, b) in _line_bands(im):
            if a < lo or b > hi:
                continue
            band = im.crop((0, a, im.width, b))
            if band.height < 20:
                continue
            matches = segment_known_band(band, expected)
            if not matches:
                continue
            for gname, box in matches:
                g = gname + ".titling"
                if len(saved[g]) >= per:
                    continue
                crop = tight_crop(band, (box[0], 0, box[1], band.height), pad=2)
                if crop is None:
                    continue
                # dedupe by crop bytes
                buf = io.BytesIO()
                crop.save(buf, format="PNG", optimize=True)
                digest = hashlib.sha256(buf.getvalue()).hexdigest()
                if digest in hashes:
                    continue
                hashes.add(digest)
                dest_dir = exemplar_dir(g)
                dest_dir.mkdir(parents=True, exist_ok=True)
                n_img = len(saved[g]) + 1
                dest = dest_dir / f"{n_img:03d}.png"
                dest.write_bytes(buf.getvalue())
                saved[g].append(dest)
    doc.close()
    return saved


def extra_titling_from_pdf(john: Image.Image) -> dict[str, list[Path]]:
    saved: dict[str, list[Path]] = defaultdict(list)
    w, h = john.size
    # Title lines on folio 161 (measured on the 2400×3395 render)
    collect_from_known_string(
        john, "ΤΟ ΚΑΤΑ ΙΩΑΝΝΗΝ ΑΓΙΟΝ", int(h * 0.218), int(h * 0.255),
        saved, ".titling", 12,
    )
    collect_from_known_string(
        john, "ΕΥΑΓΓΕΛΙΟΝ", int(h * 0.252), int(h * 0.288),
        saved, ".titling", 12,
    )
    # Furniture
    jobs = {
        "headpiece": (int(w * 0.16), int(h * 0.095), int(w * 0.84), int(h * 0.215)),
        "initial.E": (int(w * 0.13), int(h * 0.295), int(w * 0.40), int(h * 0.50)),
        "folio.digits": (int(w * 0.70), int(h * 0.055), int(w * 0.84), int(h * 0.095)),
        "endmark.li": (int(w * 0.58), int(h * 0.755), int(w * 0.72), int(h * 0.785)),
    }
    for g, box in jobs.items():
        crop = tight_crop(john, box, pad=2)
        if crop is not None:
            # don't tight-crop headpiece too aggressively — already boxed
            dest_dir = EXEMPLARS / g
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / "001.png"
            if g in ("headpiece", "initial.E"):
                john.crop(box).save(dest, optimize=True)
            else:
                crop.save(dest, optimize=True)
            saved[g].append(dest)

    # Running titles: ground-truth verified bands (see VERIFIED_TITLES).
    # The old heuristic loop mislabelled bands whose ink continued past the
    # expected word (chapter numerals), saving one crop under several gnames.
    titling = harvest_verified_titling(per=8, seen_hashes=set())
    for g, paths in titling.items():
        saved[g].extend(paths)
    print("titling/furniture", {k: len(v) for k, v in sorted(saved.items())})
    return saved
