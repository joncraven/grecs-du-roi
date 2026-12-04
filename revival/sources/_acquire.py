#!/usr/bin/env python3
"""Phase 1 acquisition helper (run once). Not part of the shipped font."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("/Volumes/RAID10/Projects/grecs-du-roi")
SCRATCH = Path("/Volumes/RAID10/jon/scratch/grecs-du-roi-sources")
ORIGINALS = ROOT / "revival" / "sources" / "originals"
SAMPLES = ROOT / "revival" / "sources" / "samples"
PAGES = ORIGINALS / "bibles-online-1550-pages"
UA = "grecs-du-roi-revival/phase1 (research; OFL license spike)"


def sha256_file(path: Path, buf: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            b = f.read(buf)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        print(f"exists {dest} {dest.stat().st_size}")
        return
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    print(f"GET {url} -> {dest}")
    with urllib.request.urlopen(req, timeout=600) as r, tmp.open("wb") as f:
        shutil.copyfileobj(r, f)
    tmp.replace(dest)
    print(f"saved {dest} {dest.stat().st_size}")


def main() -> int:
    ORIGINALS.mkdir(parents=True, exist_ok=True)
    SAMPLES.mkdir(parents=True, exist_ok=True)
    PAGES.mkdir(parents=True, exist_ok=True)
    SCRATCH.mkdir(parents=True, exist_ok=True)

    zip_scratch = SCRATCH / "icdar2023_dataset.zip"
    zip_local = ORIGINALS / "icdar2023_dataset.zip"
    if zip_scratch.exists() and not zip_local.exists():
        os.link(zip_scratch, zip_local)
        print("hardlinked zenodo zip")
    elif zip_local.exists():
        print("zenodo zip already in originals")

    pdf_url = (
        "https://bibles-online.net/flippingbook/1550/files/assets/"
        "common/downloads/1550%20Stephanus%20Greek%20NT.pdf"
    )
    pdf_scratch = SCRATCH / "1550_Stephanus_Greek_NT.pdf"
    pdf_local = ORIGINALS / "1550_Stephanus_Greek_NT.pdf"
    download(pdf_url, pdf_scratch)
    if pdf_scratch.exists() and not pdf_local.exists():
        os.link(pdf_scratch, pdf_local)

    commons_url = "https://upload.wikimedia.org/wikipedia/commons/5/58/Gospel_Estienne_1550.jpg"
    commons = ORIGINALS / "Gospel_Estienne_1550.jpg"
    download(commons_url, commons)

    extract_dir = ORIGINALS / "icdar2023_dataset"
    if not (extract_dir / "images").exists():
        print("extracting zenodo zip...")
        with zipfile.ZipFile(zip_local) as z:
            z.extractall(ORIGINALS)
        print("extracted")
    else:
        print("already extracted")

    # Render 24 PD pages from the bibles-online PDF (1-indexed PDF pages).
    # Prefer text-bearing openings: title + early NT + John neighbourhood + later books.
    pdf_pages = [1, 3, 5, 8, 16, 32, 48, 64, 80, 96, 112, 128, 144, 160, 176, 192, 208, 224, 240, 256, 320, 400, 480, 512]
    rendered = []
    try:
        import fitz  # PyMuPDF
    except ImportError:
        fitz = None
        print("no pymupdf; will try pdftoppm")

    if fitz is not None:
        doc = fitz.open(pdf_local)
        print("pdf pages", doc.page_count)
        for n in pdf_pages:
            if n < 1 or n > doc.page_count:
                continue
            out = PAGES / f"p{n:03d}.jpg"
            if not out.exists():
                page = doc.load_page(n - 1)
                # ~2000 px wide
                zoom = 2000 / page.rect.width
                pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
                pix.save(str(out), jpg_quality=85)
            rendered.append(out)
        doc.close()
    else:
        for n in pdf_pages:
            out = PAGES / f"p{n:03d}.jpg"
            if not out.exists():
                subprocess.check_call(
                    [
                        "pdftoppm",
                        "-jpeg",
                        "-f",
                        str(n),
                        "-l",
                        str(n),
                        "-scale-to-x",
                        "2000",
                        "-scale-to-y",
                        "-1",
                        "-singlefile",
                        str(pdf_local),
                        str(out.with_suffix("")),
                    ]
                )
            rendered.append(out)

    # Small tracked samples: 3 line crops + 1 page + commons copy if small.
    pngs = sorted((extract_dir / "images").rglob("*.png"))
    sample_pngs = []
    wanted_pages = {35, 63, 91}
    for p in pngs:
        m = re.search(r"New_Testament_1550_v1_(\d+)_", p.name)
        if m and int(m.group(1)) in wanted_pages:
            dest = SAMPLES / p.name
            if not dest.exists():
                shutil.copy2(p, dest)
            sample_pngs.append(dest)
            wanted_pages.discard(int(m.group(1)))
            if not wanted_pages:
                break

    if rendered:
        sample_page = SAMPLES / rendered[14].name  # p176 neighbourhood
        src = rendered[14] if len(rendered) > 14 else rendered[0]
        if not sample_page.exists():
            shutil.copy2(src, sample_page)

    overlay = ROOT / "src" / "estienne-scan.jpg"

    files = []

    def add(path: Path, url: str, license_: str, pages, notes: str = "") -> None:
        rel = str(path) if path.is_absolute() and ROOT not in path.parents and path != ROOT else str(
            path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
        )
        rec = {
            "path": str(path),
            "repo_relpath": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else None,
            "url": url,
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
            "license": license_,
            "pages": pages,
        }
        if notes:
            rec["notes"] = notes
        files.append(rec)
        print("listed", rec["repo_relpath"] or rec["path"], rec["bytes"], rec["sha256"][:16])

    add(
        zip_local,
        "https://zenodo.org/api/records/7876098/files/icdar2023_dataset.zip/content",
        "CC-BY-4.0 (dataset); 1550 typeface is public domain. Derived outlines must carry dataset attribution if traced from these crops.",
        {
            "kind": "line-crops",
            "distinct_source_pages": 57,
            "line_crops": 2045,
            "page_ids": "New_Testament_1550_v1_{035..091}",
            "splits": {"train": 1431, "val": 204, "test": 410},
        },
        "ICDAR 2023 Estienne 1550 line-crop set. gitignored original. md5:8b36d55c1024b52ec3ffd64bc77fc4f5",
    )
    add(
        pdf_local,
        pdf_url,
        "1550 printed book: public domain. Digital scan hosted by bibles-online.net (ICDAR acquisition source). Site ToS: flipping-book viewer; PDF is a facsimile of the PD folio.",
        {"kind": "full-page-pdf", "pdf_pages": 512, "title": "1550 Stephanus Greek NT"},
        "gitignored original ~114 MB. Prefer this + Commons over BSB NoC-NC for tracing.",
    )
    add(
        overlay,
        "https://commons.wikimedia.org/wiki/File:Gospel_Estienne_1550.jpg",
        "Public domain (faithful 2D reproduction of 1550 print; Bridwell/SMU digitization on Commons)",
        {"kind": "single-page", "work": "Estienne 1550 NT, John 1", "width": 812, "height": 1276},
        "OVERLAY TARGET. Already in repo as src/estienne-scan.jpg.",
    )
    add(
        commons,
        commons_url,
        "Public domain",
        {"kind": "single-page", "work": "Estienne 1550 NT, John 1", "width": 812, "height": 1276},
        "Commons original bytes; compare to overlay target.",
    )
    for p in sorted(PAGES.glob("p*.jpg")):
        n = int(p.stem[1:])
        add(
            p,
            pdf_url + f"#page={n}",
            "Public domain (rendered from bibles-online 1550 folio PDF)",
            {"kind": "full-page-render", "pdf_page": n, "max_width_px": 2000},
        )
    for p in sorted(SAMPLES.glob("*")):
        if p.is_file():
            add(
                p,
                "derived: zenodo 7876098 or bibles-online PDF render",
                "see parent source",
                {"kind": "sample"},
                "Tracked small sample; do not treat as the full pack.",
            )

    png_count = len(list((extract_dir / "images").rglob("*.png")))
    page_ids = sorted(
        {
            int(m.group(1))
            for p in (extract_dir / "images").rglob("*.png")
            if (m := re.search(r"New_Testament_1550_v1_(\d+)_", p.name))
        }
    )

    manifest = {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "task": "t_bf1d5269",
        "overlay_target": {
            "path": "src/estienne-scan.jpg",
            "width": 812,
            "height": 1276,
            "license": "Public domain",
            "confirmed": True,
        },
        "counts": {
            "zenodo_line_crops_on_disk": png_count,
            "zenodo_distinct_pages": len(page_ids),
            "zenodo_page_ids": page_ids,
            "pd_full_page_renders": len(list(PAGES.glob("p*.jpg"))),
        },
        "storage": {
            "git_lfs": False,
            "originals_gitignored": True,
            "originals_dir": str(ORIGINALS),
            "scratch_copy": str(SCRATCH),
        },
        "files": files,
    }
    out = ROOT / "revival" / "sources" / "MANIFEST.json"
    out.write_text(json.dumps(manifest, indent=2) + "\n")
    print("wrote", out, "files", len(files), "pngs", png_count, "pages", len(page_ids))
    return 0


if __name__ == "__main__":
    sys.exit(main())
