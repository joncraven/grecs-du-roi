#!/usr/bin/env python3
"""High-confidence glyph crops from ICDAR line images + PDF running titles."""
from __future__ import annotations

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
    dest_dir = exemplar_dir(gname)
    dest_dir.mkdir(parents=True, exist_ok=True)
    n = len(saved[gname]) + 1
    dest = dest_dir / f"{n:03d}.png"
    im.save(dest, optimize=True)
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
                    wclean = word.strip(".,;:·’'`()[]¬")
                    if wclean in LIG_WORDS and len(saved[LIG_WORDS[wclean]]) < 6:
                        crop = tight_crop(im, word_im_box)
                        if crop is not None:
                            save_crop(crop, LIG_WORDS[wclean], saved, 6)
                    continue

                # Pass 2: first ink-run of an exactly-aligned word = first letter.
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


def collect_from_known_string(im: Image.Image, expected: str, y0: int, y1: int,
                              saved: dict[str, list[Path]], suffix: str, per: int) -> None:
    """Segment a horizontal band whose ink is `expected` (spaces included)."""
    band = im.crop((0, y0, im.width, y1))
    ink = ink_profile(band)
    runs = merge_close_runs(runs_from_profile(ink, band.height, min_frac=0.05, min_w=3), gap=1)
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
    letters = []
    for ch in expected:
        if ch.isspace() or ch in ".,;:":
            continue
        g = base_gname(ch)
        if g:
            letters.append(g + suffix)
    runs = [r for r in runs if (r[1] - r[0]) < band.height * 2.2]
    if len(runs) == len(letters):
        best = runs
    elif not letters:
        return
    elif len(runs) > len(letters):
        # Titling diacritics/period: keep the N widest runs in x-order.
        keep = sorted(runs, key=lambda r: r[1] - r[0], reverse=True)[: len(letters)]
        best = sorted(keep, key=lambda r: r[0])
    else:
        return
    for g, (a, b) in zip(letters, best):
        crop = tight_crop(band, (a, 0, b, band.height), pad=2)
        if crop is None:
            continue
        save_crop(crop, g, saved, per)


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

    # Running titles on neighbouring gospel pages
    doc = fitz.open(PDF)
    page = doc.load_page(2)
    r = page.rect
    zoom = 2000 / r.width
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
    p3 = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    h3 = p3.height
    collect_from_known_string(p3, "ΤΗΣ ΚΑΙΝΗΣ ΔΙΑΘΗΚΗΣ ΑΠΑΝΤΑ", int(h3 * 0.10), int(h3 * 0.17), saved, ".titling", 8)
    collect_from_known_string(p3, "ΕΥΑΓΓΕΛΙΟΝ", int(h3 * 0.17), int(h3 * 0.24), saved, ".titling", 8)
    collect_from_known_string(p3, "ΠΡΑΞΕΙΣ ΤΩΝ ΑΠΟΣΤΟΛΩΝ", int(h3 * 0.30), int(h3 * 0.38), saved, ".titling", 8)
    for n in list(range(196, 222)) + list(range(170, 190)):
        page = doc.load_page(n - 1)
        r = page.rect
        clip = fitz.Rect(r.x0, r.y0 + r.height * 0.03, r.x1, r.y0 + r.height * 0.12)
        zoom = 1800 / r.width
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=clip, alpha=False)
        im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        # try both running titles
        collect_from_known_string(im, "ΚΑΤΑ ΙΩΑΝ", 0, im.height, saved, ".titling", 8)
        collect_from_known_string(im, "ΕΥΑΓΓ", 0, im.height, saved, ".titling", 8)
        collect_from_known_string(im, "ΚΑΤΑ ΛΟΥΚ", 0, im.height, saved, ".titling", 8)
        if all(len(saved[g]) >= 5 for g in (
            "Alpha.titling", "Gamma.titling", "Epsilon.titling", "Eta.titling",
            "Iota.titling", "Kappa.titling", "Lambda.titling", "Nu.titling",
            "Omicron.titling", "Tau.titling", "Upsilon.titling", "Omega.titling",
        )):
            break
    doc.close()
    print("titling/furniture", {k: len(v) for k, v in sorted(saved.items())})
    return saved
