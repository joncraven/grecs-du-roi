#!/usr/bin/env python3
import hashlib
import json
from pathlib import Path

from PIL import Image

root = Path("/Volumes/RAID10/Projects/grecs-du-roi")
man = json.loads((root / "revival/sources/MANIFEST.json").read_text())
print("counts", man["counts"])
print("overlay_target", man["overlay_target"])

im = Image.open(root / "src/estienne-scan.jpg")
print("overlay_jpeg", im.size, im.mode)

bad = []
for rec in man["files"]:
    p = Path(rec["path"])
    if not p.exists():
        bad.append(("missing", rec["path"]))
        continue
    h = hashlib.sha256()
    with p.open("rb") as f:
        while True:
            b = f.read(1024 * 1024)
            if not b:
                break
            h.update(b)
    got = h.hexdigest()
    if got != rec["sha256"]:
        bad.append(("sha", rec["path"], rec["sha256"], got))
    if rec["bytes"] != p.stat().st_size:
        bad.append(("size", rec["path"], rec["bytes"], p.stat().st_size))

print("nfiles", len(man["files"]), "bad", len(bad))
for row in bad:
    print("BAD", row)

html = root / "src/estienne-john1.html"
b = html.read_bytes()
print("html_bytes", len(b))
print("html_sha256", hashlib.sha256(b).hexdigest())

pngs = list((root / "revival/sources/originals/icdar2023_dataset/images").rglob("*.png"))
pages = list((root / "revival/sources/originals/bibles-online-1550-pages").glob("p*.jpg"))
print("pngs_on_disk", len(pngs), "pd_pages_on_disk", len(pages))
