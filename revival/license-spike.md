# License kill-switch — Grecs du roi OFL file (2026-12-04)

Task `t_bf1d5269`. Re-check only; no drawing, no deploy, flagship HTML untouched.

## Question

Is there a shippable **OFL** digital *Grecs du roi* (polytonic, Garamond 1541–50 / Estienne 1550 *gros-parangon*) that we can subset to John 1 on a lab page and overlay-test?

If yes → lab overlay; `VERDICT: SHIP-EXISTING` only if we would actually ship that file.
If no → acquire 1550 sources and `VERDICT: DRAW`.

## GFS / Matthiopoulos (live catalog, this run)

Fetched `https://www.greekfontsociety-gfs.gr/typefaces` and every century/TeX/Math/majuscule child page on 2026-12-04.

| Page | Grecs du roi file? |
|---|---|
| 16th century | **No.** Only **GFS Complutum** (Brocar / Alcalá). |
| 18th century | **No.** GFS Gazis text *mentions* Garamont / Grecs du Roy as the 16th-c ancestor of the *waning* Byzantine-cursive tradition; Gazis itself is an 18th-c German cut. Option C (costume Gazis) remains forbidden. |
| 19th / 20th–21st / TeX / Math / majuscule | **No download** named Grecs du roi / Grecs du Roy / Vergèce / Garamont Greek. “Garamond” appears only as a Latin companion (Heraklit / Palatino). GFS Garaldus is a majuscule, not this face. |

Fontlibrary GFS member list: no Grecs family.
GitHub repo search `grecs du roi font`: the only hit is `joncraven/grecs-du-roi` (this project).

Matthiopoulos, AEPM Chania 2017: *“I have digitally designed the type as part of the on-going research of the Greek Font Society … and it will soon be freely available.”* Nine years later it is still **not** in the GFS public catalog. Not an OFL file we can subset.

GFS Olympian Odes (2004) French volume used **Franck Jalleau / Imprimerie Nationale** *Les Grecs du Roy*, not a GFS OFL cut.

## Other known digital cuts (unchanged)

| Cut | License | Ship on greek.craven.fr? |
|---|---|---|
| Jalleau / Imprimerie Nationale (2004) | Proprietary | No (research screenshots only) |
| Anagrafi KS-GrequeX | Commercial; web-embed fee | No |
| Douros Anaktoria | Personal-use clawback; PUA history | No |
| Strockis *Grecs du roi WG* (2001) | “free”; download dead; no ligatures | Ignore |
| GFS Gazis / Didot / Neohellenic / Complutum | OFL | Not *Grecs du roi* |

No OFL Grecs du roi file exists to subset. **Lab overlay was not run** (nothing to wire on a feature-branch lab page). Overlay on the live Gazis costume remains FAIL and is out of scope.

## Overlay target (confirmed)

`src/estienne-scan.jpg` — 812×1276 RGB JPEG, 353944 B, Commons *File:Gospel_Estienne_1550.jpg*, **public domain** (Bridwell / SMU digitization of Estienne 1550 John 1, folio 161). Same bytes as the Commons original fetched this run (`sha256 8a9ff9871db5ade6…`). Too small to trace from; still the flagship overlay target.

## Sources acquired (DRAW path)

See `revival/sources/MANIFEST.json`. Originals are **gitignored** (no git-lfs on this clone); copies also live under `/Volumes/RAID10/jon/scratch/grecs-du-roi-sources/`.

1. **Zenodo 7876098** `icdar2023_dataset.zip` — 385889757 B, md5 `8b36d55c1024b52ec3ffd64bc77fc4f5`, sha256 `da59c4fe709dea10…`, **CC-BY-4.0**. 57 Estienne 1550 pages → **2045 line crops** on disk. Use as study / many-impressions; if a later card traces from these pixels, keep dataset attribution. Not a substitute for PD full pages.
2. **bibles-online.net** `1550 Stephanus Greek NT.pdf` — 120180123 B, 512 pages, ICDAR’s stated acquisition source (`https://bibles-online.net/flippingbook/1550/`). 1550 printed book is **public domain**. 24 pages rendered at ~2000 px wide under `revival/sources/originals/bibles-online-1550-pages/` (gitignored) plus a tracked sample.
3. Commons John 1 (PD) as above.

On-disk totals: **2045 line crops** and **24 distinct PD full-page renders** (plus the 512-page PDF). Acceptance (≥20 pages **or** ≥200 crops) is met on both counts.

BSB IIIF `bsb11058944` is the same 1550 work but the digital object carries `NoC-NC`. Not downloaded; prefer Commons + bibles-online PD facsimile.

## What this does *not* do

- No UFO, no glyph drawing, no `@font-face` swap, no `deploy.sh`.
- `src/estienne-john1.html` left at blob `170db827` / 15185 B / sha256 `f28fc2ad5967c910…`.

VERDICT: DRAW
