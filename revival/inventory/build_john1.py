#!/usr/bin/env python3
"""Phase 2: John 1 ink inventory + exemplar crops from high-dpi 1550 sources.

Does not draw UFO outlines. Does not touch src/estienne-john1.html.
Does not run deploy.sh. Crops come from ICDAR line images and the
bibles-online PDF folio (PDF page 195 = printed 161), not from the
812 px overlay JPEG as the sole source.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import fitz
from PIL import Image, ImageOps, ImageFilter, ImageStat

from crop_engine import (
    collect_letter_crops as icdar_letter_crops,
    extra_titling_from_pdf as pdf_titling_and_furniture,
)

ROOT = Path("/Volumes/RAID10/Projects/grecs-du-roi")
ICDAR = ROOT / "revival/sources/originals/icdar2023_dataset"
PDF = ROOT / "revival/sources/originals/1550_Stephanus_Greek_NT.pdf"
EXEMPLARS = ROOT / "revival/exemplars"
INVENTORY = ROOT / "revival/inventory/john1.json"
JOHN_RENDER = Path("/tmp/john1-p195.png")
JOHN_PDF_PAGE = 195  # 1-indexed; printed folio 161, ΚΑΤΑ ΙΩΑΝΝΗΝ headpiece

SMALL = {
    "α": "alpha",
    "β": "beta",
    "γ": "gamma",
    "δ": "delta",
    "ε": "epsilon",
    "ζ": "zeta",
    "η": "eta",
    "θ": "theta",
    "ι": "iota",
    "κ": "kappa",
    "λ": "lambda",
    "μ": "mu",
    "ν": "nu",
    "ξ": "xi",
    "ο": "omicron",
    "π": "pi",
    "ρ": "rho",
    "σ": "sigma",
    "ς": "sigma.final",
    "τ": "tau",
    "υ": "upsilon",
    "φ": "phi",
    "χ": "chi",
    "ψ": "psi",
    "ω": "omega",
}
CAP = {
    "Α": "Alpha",
    "Β": "Beta",
    "Γ": "Gamma",
    "Δ": "Delta",
    "Ε": "Epsilon",
    "Ζ": "Zeta",
    "Η": "Eta",
    "Θ": "Theta",
    "Ι": "Iota",
    "Κ": "Kappa",
    "Λ": "Lambda",
    "Μ": "Mu",
    "Ν": "Nu",
    "Ξ": "Xi",
    "Ο": "Omicron",
    "Π": "Pi",
    "Ρ": "Rho",
    "Σ": "Sigma",
    "Τ": "Tau",
    "Υ": "Upsilon",
    "Φ": "Phi",
    "Χ": "Chi",
    "Ψ": "Psi",
    "Ω": "Omega",
    "Ἰ": "Iota",  # handled via NFD too
}

# Sequences that usually print as one fused sort on this punch-set.
# Inventory slots (role=ligature) plus crop targets.
LIGATURES = [
    ("kai", ["κ", "α", "ὶ"], "καὶ", "και"),
    ("ou", ["ο", "υ"], "ου", "οῦ", "οὺ", "οὐ", "οὕ", "οὖ"),
    ("os", ["ο", "ς"], "ος", "ὸς", "ός", "ὅς"),
    ("on", ["ο", "ν"], "ον", "ὸν", "όν"),
    ("st", ["σ", "τ"], "στ"),
    ("pr", ["π", "ρ"], "πρ"),
    ("ge", ["γ", "ε"], "γε", "γέ", "γὲ"),
    ("eis", ["ε", "ι", "ς"], "εις", "εἰς"),
    ("ton", ["τ", "ο", "ν"], "τον", "τὸν", "τόν"),
    ("tes", ["τ", "η", "ς"], "της", "τῆς", "τὴς"),
    ("twn", ["τ", "ω", "ν"], "των", "τῶν"),
    ("au", ["α", "υ"], "αυ", "αὐ", "αὕ", "αὖ"),
    ("eu", ["ε", "υ"], "ευ", "εὐ", "εὕ"),
    ("ei", ["ε", "ι"], "ει", "εἰ", "εἵ", "εῖ"),
    ("th", ["τ", "η"], "τη", "τὴ", "τή", "τῆ"),
    ("hn", ["η", "ν"], "ην", "ὴν", "ήν", "ἦν"),
    ("men", ["μ", "ε", "ν"], "μεν", "μὲν"),
    ("de", ["δ", "ε"], "δε", "δὲ", "δέ"),
    ("ous", ["ο", "υ", "ς"], "ους", "οὺς", "ούς", "οὖς"),
    ("peri", ["π", "ε", "ρ", "ι"], "περι", "περὶ"),
]


def load_gt(path: Path) -> str:
    raw = path.read_bytes()
    if raw[:2] == b"\xff\xfe":
        return raw.decode("utf-16")
    return raw.decode("utf-8")


def nfd(s: str) -> str:
    return unicodedata.normalize("NFD", s)


def base_gname(ch: str) -> str | None:
    """Map a Greek character (precomposed or not) to a minuscule/capital gname."""
    if ch in SMALL:
        return SMALL[ch]
    if ch in CAP:
        return CAP[ch]
    de = nfd(ch)
    for c in de:
        name = unicodedata.name(c, "")
        if "GREEK" not in name or "LETTER" not in name:
            continue
        if c in SMALL:
            return SMALL[c]
        if c in CAP:
            return CAP[c]
        # FINAL SIGMA etc.
        if "FINAL SIGMA" in name:
            return "sigma.final"
        low = c.lower()
        if low in SMALL and "CAPITAL" in name:
            return CAP.get(c) or SMALL[low][0].upper() + SMALL[low][1:]
        if low in SMALL:
            return SMALL[low]
    return None


def is_combining(ch: str) -> bool:
    return unicodedata.combining(ch) != 0


def clean_gt(text: str) -> str:
    # Drop ICDAR editorial markers; keep Greek, spaces, punct.
    # Do NOT use a char-range that spans ¹..⁹ — that eats Greek Extended.
    text = text.replace("\ufeff", "")
    for ch in "°¬*`":
        text = text.replace(ch, "")
    for ch in "¹²³⁴⁵⁶⁷⁸⁹⁰":
        text = text.replace(ch, "")
    return text


def letter_weights(text: str) -> list[tuple[str, str, float]]:
    """[(gname, raw, weight), ...] for proportional x assignment."""
    out = []
    i = 0
    s = nfd(text)
    while i < len(s):
        ch = s[i]
        if ch.isspace():
            out.append(("space", ch, 0.45))
            i += 1
            continue
        if is_combining(ch):
            i += 1
            continue
        g = base_gname(ch)
        w = 1.0
        if g in {"iota", "Iota"}:
            w = 0.42
        elif g in {"omega", "Omega", "mu", "pi", "phi", "psi", "nu"}:
            w = 1.15
        elif g == "sigma.final":
            w = 0.7
        elif ch in ".,;:·'’᾽᾿()":
            w = 0.35
            g = g or "punct"
        elif g is None:
            w = 0.6
            g = "other"
        out.append((g, ch, w))
        i += 1
    return out


def binarize(im: Image.Image) -> Image.Image:
    g = ImageOps.grayscale(im)
    g = ImageOps.autocontrast(g)
    # ink is dark
    t = 180
    return g.point(lambda p: 0 if p < t else 255)


def ink_bbox(im: Image.Image, pad: int = 2) -> tuple[int, int, int, int] | None:
    bw = binarize(im)
    inv = ImageOps.invert(bw)
    box = inv.getbbox()
    if not box:
        return None
    x0, y0, x1, y1 = box
    x0 = max(0, x0 - pad)
    y0 = max(0, y0 - pad)
    x1 = min(im.width, x1 + pad)
    y1 = min(im.height, y1 + pad)
    if x1 - x0 < 4 or y1 - y0 < 6:
        return None
    return (x0, y0, x1, y1)


def crop_window(im: Image.Image, x_mid: float, half_w: float) -> Image.Image | None:
    x0 = int(max(0, x_mid - half_w))
    x1 = int(min(im.width, x_mid + half_w))
    if x1 - x0 < 6:
        return None
    tile = im.crop((x0, 0, x1, im.height))
    box = ink_bbox(tile, pad=3)
    if not box:
        return None
    cropped = tile.crop(box)
    # reject full-line leftovers / fused blobs for base letters
    if cropped.width > im.height * 1.65:
        return None
    if cropped.height < 12 or cropped.width < 4:
        return None
    # too empty
    g = ImageOps.grayscale(cropped)
    if ImageStat.Stat(g).mean[0] > 245:
        return None
    return cropped


def iter_icdar_lines():
    img_root = ICDAR / "images"
    lab_root = ICDAR / "labels"
    for split in ("train", "val", "test"):
        for png in sorted((img_root / split).glob("*.png")):
            gt = lab_root / split / (png.stem + ".gt.txt")
            if not gt.exists():
                continue
            yield png, load_gt(gt)


def collect_letter_crops(per_letter: int = 8) -> dict[str, list[Path]]:
    EXEMPLARS.mkdir(parents=True, exist_ok=True)
    saved: dict[str, list[Path]] = defaultdict(list)
    want = set(SMALL.values()) | set(CAP.values())
    # psi may be absent on John 1; still useful if we slot it — we won't.
    counts = Counter()
    for png_path, gt in iter_icdar_lines():
        if all(len(saved[g]) >= per_letter for g in want if g in saved) and len(saved) >= 40:
            # keep scanning until every wanted gname that appears in GT has enough
            missing = [g for g in want if len(saved[g]) < per_letter]
            if not missing:
                break
        text = clean_gt(gt)
        items = letter_weights(text)
        if not items:
            continue
        total_w = sum(w for _, _, w in items) or 1.0
        try:
            im = Image.open(png_path).convert("RGB")
        except OSError:
            continue
        x = 0.0
        # skip first/last 2% (frayed line ends)
        usable = im.width * 0.96
        origin = im.width * 0.02
        for gname, raw, w in items:
            span = usable * (w / total_w)
            mid = origin + x + span / 2
            x += span
            if gname not in want:
                continue
            if len(saved[gname]) >= per_letter:
                continue
            # prefer interior of the line
            if mid < im.width * 0.04 or mid > im.width * 0.96:
                continue
            half = max(im.height * 0.42, span * 0.9)
            crop = crop_window(im, mid, half)
            if crop is None:
                continue
            # iota should be thin; omega/mu wider — already filtered
            dest_dir = EXEMPLARS / gname
            dest_dir.mkdir(parents=True, exist_ok=True)
            n = len(saved[gname]) + 1
            dest = dest_dir / f"{n:03d}.png"
            crop.save(dest, optimize=True)
            saved[gname].append(dest)
            counts[gname] += 1
    print("letter crops", {k: len(v) for k, v in sorted(saved.items())})
    return saved


def collect_ligature_crops(per: int = 4) -> dict[str, list[Path]]:
    saved: dict[str, list[Path]] = defaultdict(list)
    # longest first
    specs = sorted(LIGATURES, key=lambda s: -len(s[2]))
    for png_path, gt in iter_icdar_lines():
        if all(len(saved[s[0]]) >= per for s in specs):
            break
        text = clean_gt(gt)
        fold = text
        try:
            im = Image.open(png_path).convert("RGB")
        except OSError:
            continue
        for gname, _uni, *forms in specs:
            if len(saved[gname]) >= per:
                continue
            pos = -1
            hit = None
            for f in forms:
                pos = fold.find(f)
                if pos >= 0:
                    hit = f
                    break
            if hit is None:
                continue
            # proportional x from raw string index
            frac = (pos + len(hit) / 2) / max(len(fold), 1)
            mid = im.width * frac
            half = im.height * (0.55 + 0.15 * len(hit))
            crop = crop_window(im, mid, half)
            if crop is None:
                continue
            # ligatures may be wider; re-crop with looser width cap
            dest_dir = EXEMPLARS / gname
            dest_dir.mkdir(parents=True, exist_ok=True)
            n = len(saved[gname]) + 1
            dest = dest_dir / f"{n:03d}.png"
            crop.save(dest, optimize=True)
            saved[gname].append(dest)
    print("ligature crops", {k: len(v) for k, v in sorted(saved.items())})
    return saved


def render_john_page() -> Image.Image:
    if JOHN_RENDER.exists() and JOHN_RENDER.stat().st_size > 10_000:
        return Image.open(JOHN_RENDER).convert("RGB")
    doc = fitz.open(PDF)
    page = doc.load_page(JOHN_PDF_PAGE - 1)
    zoom = 2400 / page.rect.width
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
    pix.save(str(JOHN_RENDER))
    doc.close()
    print("rendered", JOHN_RENDER, pix.width, pix.height)
    return Image.open(JOHN_RENDER).convert("RGB")


def save_named_crop(im: Image.Image, box: tuple[int, int, int, int], gname: str, n: int) -> Path | None:
    x0, y0, x1, y1 = box
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(im.width, x1), min(im.height, y1)
    if x1 - x0 < 8 or y1 - y0 < 8:
        return None
    tile = im.crop((x0, y0, x1, y1))
    box2 = ink_bbox(tile, pad=4)
    if box2:
        tile = tile.crop(box2)
    dest_dir = EXEMPLARS / gname
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{n:03d}.png"
    tile.save(dest, optimize=True)
    return dest


def crops_from_john_page(im: Image.Image) -> dict[str, list[Path]]:
    """Furniture, title, drop-cap, nomina from the high-dpi folio render.

    Coordinates are fractions of the 2400-wide render (measured on p195).
    """
    w, h = im.size
    print("john page", w, h)
    saved: dict[str, list[Path]] = defaultdict(list)

    def boxf(fx0, fy0, fx1, fy1):
        return (int(fx0 * w), int(fy0 * h), int(fx1 * w), int(fy1 * h))

    # Approximate layout of Estienne 1550 John 1 (folio 161) on this PDF:
    # headpiece band, then two title lines, then drop-cap + body.
    jobs = [
        ("headpiece", boxf(0.18, 0.10, 0.84, 0.22), 1),
        ("initial.E", boxf(0.16, 0.28, 0.38, 0.48), 1),
        ("folio.digits", boxf(0.72, 0.05, 0.86, 0.10), 1),
        ("endmark.li", boxf(0.62, 0.78, 0.78, 0.84), 1),
        # title roman capitals (first line ΤΟ ΚΑΤΑ ΙΩΑΝΝΗΝ ΑΓΙΟΝ)
        ("Tau.titling", boxf(0.22, 0.215, 0.28, 0.255), 1),
        ("Omicron.titling", boxf(0.28, 0.215, 0.33, 0.255), 1),
        ("Kappa.titling", boxf(0.33, 0.215, 0.38, 0.255), 1),
        ("Alpha.titling", boxf(0.38, 0.215, 0.43, 0.255), 1),
        ("Iota.titling", boxf(0.48, 0.215, 0.52, 0.255), 1),
        ("Omega.titling", boxf(0.52, 0.215, 0.57, 0.255), 1),
        ("Nu.titling", boxf(0.57, 0.215, 0.62, 0.255), 1),
        ("Eta.titling", boxf(0.62, 0.215, 0.66, 0.255), 1),
        ("Gamma.titling", boxf(0.70, 0.215, 0.75, 0.255), 1),
        # second title line ΕΥΑΓΓΕΛΙΟΝ
        ("Epsilon.titling", boxf(0.30, 0.25, 0.35, 0.29), 1),
        ("Upsilon.titling", boxf(0.35, 0.25, 0.40, 0.29), 1),
        ("Lambda.titling", boxf(0.48, 0.25, 0.53, 0.29), 1),
        # body capital Nu after drop cap
        ("Nu", boxf(0.38, 0.285, 0.42, 0.32), 1),
    ]
    for gname, box, n in jobs:
        p = save_named_crop(im, box, gname, n)
        if p:
            saved[gname].append(p)
    return saved


def extra_titling_from_pdf() -> dict[str, list[Path]]:
    """≥5 titling-cap exemplars from running titles on neighbouring gospel pages."""
    saved: dict[str, list[Path]] = defaultdict(list)
    # PDF pages with ΚΑΤΑ ΙΩΑΝ / ΕΥΑΓΓ running titles
    pages = list(range(196, 221)) + list(range(170, 185))
    doc = fitz.open(PDF)
    # running title sits in the top 12%
    for n in pages:
        page = doc.load_page(n - 1)
        r = page.rect
        clip = fitz.Rect(r.x0, r.y0, r.x1, r.y0 + r.height * 0.12)
        zoom = 1800 / r.width
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=clip, alpha=False)
        im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        w, h = im.size
        # centre band of the header
        # split the header into ~11 equal letter windows across the title words
        # We only need extra crops of titling caps that appear on John 1 title:
        # Α Γ Ε Η Ι Κ Λ Ν Ο Τ Υ Ω
        # Heuristic: take connected components in the middle 70% and keep letter-sized ones.
        bw = binarize(im)
        inv = ImageOps.invert(bw)
        # simple CC via PIL? walk columns
        pixs = inv.load()
        # find vertical ink columns
        cols = []
        for x in range(w):
            ink = sum(1 for y in range(h) if pixs[x, y] > 0)
            cols.append(ink)
        # runs
        runs = []
        in_run = False
        x0 = 0
        for x, ink in enumerate(cols):
            if ink > 3 and not in_run:
                in_run = True
                x0 = x
            elif ink <= 3 and in_run:
                in_run = False
                if x - x0 > 4:
                    runs.append((x0, x))
        if in_run and w - x0 > 4:
            runs.append((x0, w))
        # keep runs that look like letters
        letter_runs = []
        for a, b in runs:
            width = b - a
            if 8 <= width <= int(h * 1.4):
                letter_runs.append((a, b))
        # map by approximate shape later; for now dump as titling.misc then we
        # assign round-robin to needed gnames — better: save under _titling_raw
        # Actually assign sequentially to a rotating list of needed names after
        # filtering. We'll store as numbered extras on each titling gname by
        # matching width rank... too fuzzy.
        # Save the 8 largest centre runs as generic then skip.
        centre = [rb for rb in letter_runs if w * 0.15 < (rb[0] + rb[1]) / 2 < w * 0.85]
        for i, (a, b) in enumerate(centre[:12]):
            tile = im.crop((max(0, a - 3), 0, min(w, b + 3), h))
            box = ink_bbox(tile, pad=2)
            if not box:
                continue
            tile = tile.crop(box)
            if tile.height < 10:
                continue
            # stash under a holding name; reassigned below by aspect
            aspect = tile.width / max(tile.height, 1)
            if aspect < 0.25:
                g = "Iota.titling"
            elif aspect > 1.15:
                g = "Omega.titling"
            elif 0.7 < aspect < 0.95:
                g = "Nu.titling"
            else:
                g = "Alpha.titling"
            if len(saved[g]) >= 10:
                continue
            dest_dir = EXEMPLARS / g
            dest_dir.mkdir(parents=True, exist_ok=True)
            nslot = len(list(dest_dir.glob("*.png"))) + 1
            dest = dest_dir / f"{nslot:03d}.png"
            tile.save(dest, optimize=True)
            saved[g].append(dest)
        if sum(len(v) for v in saved.values()) > 80:
            break
    doc.close()
    print("titling extras", {k: len(v) for k, v in sorted(saved.items())})
    return saved


JOHN1_TEXT = """
ΤΟ ΚΑΤΑ ΙΩΑΝΝΗΝ ΑΓΙΟΝ ΕΥΑΓΓΕΛΙΟΝ.
Ἐν ἀρχῇ ἦν ὁ λόγος, καὶ ὁ λόγος ἦν πρὸς τὸν Θεόν, καὶ Θεὸς ἦν ὁ λόγος.
Οὗτος ἦν ἐν ἀρχῇ πρὸς τὸν Θεόν.
Πάντα δι᾽ αὐτοῦ ἐγένετο, καὶ χωρὶς αὐτοῦ ἐγένετο οὐδὲ ἕν. ὃ γέγονεν.
Ἐν αὐτῷ ζωὴ ἦν, καὶ ἡ ζωὴ ἦν τὸ φῶς τῶν ἀνθρώπων:
καὶ τὸ φῶς ἐν τῇ σκοτίᾳ φαίνει, καὶ ἡ σκοτία αὐτὸ οὐ κατέλαβεν.
Ἐγένετο ἄνθρωπος ἀπεσταλμένος παρὰ Θεοῦ, ὄνομα αὐτῷ Ἰωάννης.
Οὗτος ἦλθεν εἰς μαρτυρίαν, ἵνα μαρτυρήσῃ περὶ τοῦ φωτός, ἵνα πάντες πιστεύσωσιν δι᾽ αὐτοῦ.
Οὐκ ἦν ἐκεῖνος τὸ φῶς, ἀλλ᾽ ἵνα μαρτυρήσῃ περὶ τοῦ φωτός.
Ἦν τὸ φῶς τὸ ἀληθινόν, ὃ φωτίζει πάντα ἄνθρωπον ἐρχόμενον εἰς τὸν κόσμον.
Ἐν τῷ κόσμῳ ἦν, καὶ ὁ κόσμος δι᾽ αὐτοῦ ἐγένετο, καὶ ὁ κόσμος αὐτὸν οὐκ ἔγνω.
Εἰς τὰ ἴδια ἦλθε, καὶ οἱ ἴδιοι αὐτὸν οὐ παρέλαβον.
Ὅσοι δὲ ἔλαβον αὐτόν, ἔδωκεν αὐτοῖς ἐξουσίαν τέκνα Θεοῦ γενέσθαι, τοῖς πιστεύουσιν εἰς τὸ ὄνομα αὐτοῦ:
Οἳ ἐκ αἵματος οὐδὲ ἐκ θελήματος σαρκός, οὐδὲ ἐκ θελήματος ἀνδρός, ἀλλ᾽ ἐκ Θεοῦ ἐγεννήθησαν.
Καὶ ὁ λόγος σὰρξ ἐγένετο, καὶ ἐσκήνωσεν ἐν ἡμῖν, (καὶ ἐθεασάμεθα τὴν δόξαν αὐτοῦ, δόξαν ὡς μονογενοῦς παρὰ πατρός,) πλήρης χάριτος καὶ ἀληθείας.
Ἰωάννης μαρτυρεῖ περὶ αὐτοῦ, καὶ κέκραγε λέγων, Οὗτος ἦν ὃν εἶπον, Ὁ ὀπίσω μου ἐρχόμενος ἔμπροσθέν μου γέγονεν, ὅτι πρῶτός μου ἦν.
Καὶ ἐκ τοῦ πληρώματος αὐτοῦ ἡμεῖς πάντες ἐλάβομεν, καὶ χάριν ἀντὶ χάριτος.
ὅτι ὁ νόμος διὰ Μωσέως ἐδόθη, ἡ χάρις καὶ ἡ ἀλήθεια διὰ Ἰησοῦ Χριστοῦ ἐγένετο.
Θεὸν οὐδεὶς ἑώρακεν πώποτε· ὁ μονογενὴς υἱός, ὁ ὢν εἰς τὸν κόλπον τοῦ πατρός, ἐκεῖνος ἐξηγήσατο.
Καὶ αὕτη ἐστὶν ἡ μαρτυρία τοῦ Ἰωάννου, ὅτε
"""

MARGIN_TEXT = """
Κολοσ. α´. Γ´ Ματθ. γ´. Α´ Λκ. γ´. Α´ ζ´. ιβ´. Ε´. Η´ Ε´ἐρ. ιβ´. Λ´
Ματθ. α´. Γ´ Λκ. β´. Δ´ Ματθ. ιζ´. Λ´ β´. πε. α´. Δ´ Κολοσ. α´. Γ´
ζ´. β´. Β´ Κσφ. ε´. Ε´ α´. ιω´. η´. Γ´ α´. ιμ´. ε´. Δ´ Ματθ. γ´. Α´ Λκ. γ´. Δ´
B Γ
"""


def count_gnames(text: str) -> Counter:
    c = Counter()
    for ch in text:
        g = base_gname(ch)
        if g:
            c[g] += 1
    return c


def rel(p: Path) -> str:
    try:
        return str(p.relative_to(ROOT))
    except ValueError:
        return str(p)


def build_inventory(letter_files: dict[str, list[Path]], extra: dict[str, list[Path]]) -> dict:
    body = count_gnames(JOHN1_TEXT)
    margin = count_gnames(MARGIN_TEXT)
    # letters attested on the folio (body + title + margin furniture)
    on_page = body + margin
    # title also contributes roman caps; body already counted capitals in JOHN1_TEXT

    slots = []

    def add(gname, unicode, role, count, paths, note=None):
        seen = set()
        uniq = [rel(p) for p in paths if not (str(p) in seen or seen.add(str(p)))]
        rec = {
            "gname": gname,
            "unicode": unicode,
            "role": role,
            "count_on_page": int(count),
            "exemplars": uniq,
        }
        if note:
            rec["note"] = note
        slots.append(rec)

    uni_small = {v: k for k, v in SMALL.items()}
    uni_cap = {v: k for k, v in CAP.items()}

    # Minuscules actually on the page (psi is not).
    for g, ch in SMALL.items():
        pass
    present_small = [
        g
        for g, n in on_page.items()
        if g in SMALL.values()
    ]
    # always include sigma.final if sigma present
    for gname in [
        "alpha",
        "beta",
        "gamma",
        "delta",
        "epsilon",
        "zeta",
        "eta",
        "theta",
        "iota",
        "kappa",
        "lambda",
        "mu",
        "nu",
        "xi",
        "omicron",
        "pi",
        "rho",
        "sigma",
        "sigma.final",
        "tau",
        "upsilon",
        "phi",
        "chi",
        "omega",
    ]:
        # beta is margin-only (section B / β´); still ink
        if gname == "beta" and on_page[gname] == 0:
            # B in margin
            pass
        add(
            gname,
            [uni_small[gname]],
            "letter",
            on_page[gname],
            letter_files.get(gname, []),
        )

    present_caps = [
        "Alpha",
        "Beta",
        "Gamma",
        "Delta",
        "Epsilon",
        "Eta",
        "Theta",
        "Iota",
        "Kappa",
        "Lambda",
        "Mu",
        "Nu",
        "Omicron",
        "Pi",
        "Tau",
        "Upsilon",
        "Chi",
        "Omega",
    ]
    for gname in present_caps:
        add(
            gname,
            [uni_cap[gname]],
            "letter",
            on_page[gname],
            letter_files.get(gname, []) + extra.get(gname, []),
        )

    # Titling (roman Greek of the head-title — distinct punches from cursive caps)
    titling_map = {
        "Alpha.titling": "Α",
        "Gamma.titling": "Γ",
        "Epsilon.titling": "Ε",
        "Eta.titling": "Η",
        "Iota.titling": "Ι",
        "Kappa.titling": "Κ",
        "Lambda.titling": "Λ",
        "Nu.titling": "Ν",
        "Omicron.titling": "Ο",
        "Tau.titling": "Τ",
        "Upsilon.titling": "Υ",
        "Omega.titling": "Ω",
    }
    for gname, ch in titling_map.items():
        add(
            gname,
            [ch],
            "letter",
            1,
            extra.get(gname, []),
            note="Roman/upright title cut on fol. 161, not the cursive gros-parangon capital.",
        )

    # Marks (separate punches / combining ink)
    marks = [
        ("oxia", ["\u0301"], "acute"),
        ("varia", ["\u0300"], "grave"),
        ("perispomeni", ["\u0342"], "circumflex"),
        ("psili", ["\u0313"], "smooth breathing"),
        ("dasia", ["\u0314"], "rough breathing"),
        ("iota.sub", ["\u0345"], "iota subscript"),
        ("dialytika", ["\u0308"], "diaeresis"),
        ("macron.overline", ["\u0304"], "nomen sacrum overline"),
    ]
    for gname, uni, note in marks:
        add(gname, uni, "mark", 1, extra.get(gname, []), note=note)

    # Ligatures attested as fused ink on this folio
    lig_notes = {
        "kai": "και / καὶ fused sort (ϗ-like)",
        "ou": "ου monograph, very frequent",
        "os": "ος / ὸς fused",
        "on": "ον fused",
        "st": "στ (stigma-shaped sort in μαρτυρία, ἐστὶν, Χριστοῦ…)",
        "pr": "πρ (πρὸς, πρῶτος)",
        "ge": "γε in ἐγένετο / γέγονεν",
        "eis": "εἰς fused",
        "ton": "τὸν fused",
        "tes": "τῆς fused",
        "twn": "τῶν fused",
        "au": "αὐ / αυ",
        "eu": "εὐ / ευ",
        "ei": "ει / εἰ",
        "th": "τη / τὴν",
        "hn": "ην / ἦν",
        "men": "μεν",
        "de": "δὲ",
        "ous": "ους",
        "peri": "περὶ",
    }
    for gname, uni, *forms in LIGATURES:
        add(
            gname,
            uni,
            "ligature",
            1,
            extra.get(gname, []) + letter_files.get(gname, []),
            note=lig_notes.get(gname),
        )

    # Nomina sacra (overlined ΘΥ, ΙΥ, ΧΥ) — distinct ink from full Θεοῦ
    add("nomen.ThetaUpsilon", ["Θ", "Υ", "\u0304"], "nomen", 4, extra.get("nomen.ThetaUpsilon", []),
        note="Overlined ΘΥ at Θεοῦ/Θεόν sites (1:6, 1:12, 1:13, and contested 1:1).")
    add("nomen.IotaUpsilon", ["Ι", "Υ", "\u0304"], "nomen", 1, extra.get("nomen.IotaUpsilon", []),
        note="Overlined ΙΥ = Ἰησοῦ (1:17).")
    add("nomen.ChiUpsilon", ["Χ", "Υ", "\u0304"], "nomen", 1, extra.get("nomen.ChiUpsilon", []),
        note="Overlined ΧΥ = Χριστοῦ (1:17).")

    # Circled article / abbreviation sorts visible on the leaf
    add("circ.article", ["ὁ"], "ligature", 4, extra.get("circ.article", []),
        note="Circled ὁ/τὸ/τοῦ abbreviation sorts (e.g. near ἐκεῖνος, εἰς τὸν κόλπον).")

    # Punctuation
    punct = [
        ("period", ["."], "full stop"),
        ("comma", [","], "comma"),
        ("colon", [":"], "raised/upper colon before v5"),
        ("semicolon", ["·"], "ano teleia / high stop"),
        ("apostrophe", ["’"], "elision (δι᾽, ἀλλ᾽)"),
        ("paren.left", ["("], "1:14 parenthesis"),
        ("paren.right", [")"], "1:14 parenthesis"),
        ("hyphen.lineend", ["-"], "line-end continuation hyphen"),
        ("keraia", ["´"], "numeral keraia in margin (α´)"),
        ("stigma.numeral", ["ϛ"], "verse-6 numeral if present; stigma/στ sort"),
    ]
    for gname, uni, note in punct:
        add(gname, uni, "punct", 1, extra.get(gname, []), note=note)

    add("endmark.li", ["l", ".", "i"], "punct", 1, extra.get("endmark.li", []),
        note="l.i. catchword/endmark, lower right of type area.")
    add("folio.digits", ["1", "6"], "punct", 1, extra.get("folio.digits", []),
        note="Printed folio number 161, latin digits, upper outer corner.")

    # Ornaments
    add("headpiece", [], "ornament", 1, extra.get("headpiece", []),
        note="Woodcut headpiece (putti / foliage), not a type punch.")
    add("initial.E", ["Ε"], "ornament", 1, extra.get("initial.E", []),
        note="Floriate woodcut drop-cap Ε (Ἐν ἀρχῇ). Distinct from titling Epsilon.")

    # Marginal sigla treated as smaller greek letters already counted;
    # slot the unclear blot as ornament/punct
    add("siglum.unclear", [], "ornament", 2, [],
        note="Unclear marginal book-siglum (μδρ/ρδρ) at vv. 7 and 19.")

    return {
        "page": "estienne-1550-john1",
        "folio": "161",
        "pdf_page": JOHN_PDF_PAGE,
        "overlay_target": "src/estienne-scan.jpg",
        "source_highdpi": {
            "icdar_line_crops": "revival/sources/originals/icdar2023_dataset/images",
            "folio_pdf_page": JOHN_PDF_PAGE,
            "folio_pdf": "revival/sources/originals/1550_Stephanus_Greek_NT.pdf",
        },
        "slots": slots,
    }


def main() -> int:
    EXEMPLARS.mkdir(parents=True, exist_ok=True)
    (ROOT / "revival/inventory").mkdir(parents=True, exist_ok=True)

    print("== letter/ligature crops from ICDAR (word-aligned) ==")
    letters = icdar_letter_crops(per_letter=8)
    print("== render folio 161 ==")
    john = render_john_page()
    print("== titling + furniture from PDF ==")
    titling = pdf_titling_and_furniture(john)

    extra: dict[str, list[Path]] = defaultdict(list)
    for k, v in titling.items():
        extra[k].extend(v)
    # ligature gnames live in the letter dict too
    lig_names = {
        "kai", "ou", "os", "on", "st", "pr", "ge", "eis", "ton", "tes",
        "twn", "au", "eu", "ei", "th", "hn", "men", "de", "ous", "peri", "en",
    }
    for k, v in letters.items():
        if k in lig_names:
            extra[k].extend(v)

    inv = build_inventory(letters, extra)
    INVENTORY.write_text(json.dumps(inv, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote", INVENTORY, "slots", len(inv["slots"]))

    bad = []
    for s in inv["slots"]:
        if s["role"] != "letter":
            continue
        n = len(s["exemplars"])
        missing = [p for p in s["exemplars"] if not (ROOT / p).exists()]
        if n < 5 or missing:
            bad.append((s["gname"], n, missing[:3]))
    print("letter slots short or broken:", bad)
    return 0 if not bad else 2


if __name__ == "__main__":
    raise SystemExit(main())
