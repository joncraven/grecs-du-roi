# Grecs du Roi — Implementation Plan (web polytonic)

> **For Hermes:** Execute via kanban children in `/Volumes/RAID10/Projects/grecs-du-roi`, not this file's sibling latin-audiobooks worktree. Do not run `deploy/deploy.sh`. Do not edit `src/estienne-john1.html` or the live v1 cursive woff2 until the likeness gate PASSES.

**Goal:** Ship an OFL webfont of Claude Garamond's *Grecs du roi* (Estienne 1550 *gros-parangon*) that renders ordinary Unicode polytonic Greek on the web and **looks like the metal**, starting with the John 1 folio at `https://greek.craven.fr/estienne-john1.html`.

**Architecture:** A **new** family `GrecsDuRoi`, drawn from many 1550 impressions of the same punches (exemplar-averaged revival), not a costume on GFS Gazis. Ligatures are OpenType GSUB on frozen masters. The DOM stays ordinary NFC polytonic (no PUA). The live v1-published folio stays up until overlay PASSES.

**Tech stack:** Python 3, FontTools / ufoLib2, FontForge or cubic UFO masters, feaLib GSUB/GPOS, WOFF2, Playwright overlay (`tools/halfline_check.py`), HarfBuzz as shaping oracle.

**Task:** t_9b49d908 · **Date:** 2026-12-04 · **Virtue:** *metis* — see the true shape (one punch, many impressions) and go home; do not wait on Calypso and do not eat the live folio with another Gazis pass.

---

## 1. The decision (settled — do not reopen)

Jon (2026-12-04): *if Option A, the agents are the commission; scan-tracing or another method is fine so long as the result is Grecs du roi typesetting on the web for polytonic Greek.*

| Option | Verdict | Why |
|---|---|---|
| **C — stylize GFS Gazis** | **Forbidden** | Measured 2026-11-06 and again in the revision audit: Didone outlines + overlap-fused GSUB cannot look like 1550 metal. Coverage 97.3% ≠ likeness. Overlay still FAIL (~26 px vs 15.66 px half-line). Charter P7. |
| **A — pay a human type designer** | Not required | Jon commissioned the agents. Keep a designer RFQ in reserve only if the revival stalls after frozen masters + overlay still FAIL. |
| **B-naive — potrace the 812×1276 Commons JPEG** | Rejected as primary | That file is a 354 KB display crop (`src/estienne-scan.jpg`, 72 dpi metadata). Auto-trace of one inky impression = crunchy, inconsistent ductus (phase2 §6 already predicted this). |
| **B-exemplar — this plan** | **Chosen** | Invert how Garamond worked: many impressions of one punch → one digital outline. High-dpi pages + line crops exist (ICDAR 2023 Estienne-1550 set, 57 pages / 2045 lines). Draw canonical cubics from the cleanest / averaged exemplars. |

**Family name:** `GrecsDuRoi` (Reserved Font Name for OFL). Files: `src/fonts/grecs-du-roi.otf` + `.woff2`. **Do not** keep deriving `grecs-roi-greek-cursive.woff2` (Gazis OFL costume). Leave that file at the v1-published blob until swap day.

**Live flagship freeze:** `src/estienne-john1.html` blob `170db827` / 15185 B / sha256 `f28fc2ad5967c910`. Cursive woff2 38172 B / sha256 `4369ee291de96580`. Tag `ROLLBACK-to-v1`. `deploy.sh` reads HEAD — never run it from a font card.

---

## 2. Why every later Gazis revision got worse (root causes, already audited)

Full write-up: `docs/estienne-john1-revision-audit.md` + `docs/rebuild-charter.md`.

1. **Wrong thesis.** Option C cannot close the likeness gap. Ligature count was the wrong mountain.
2. **Wrong gates.** Fusion on/off, word-coverage, NFC, OFL — all real, none of them “looks like Estienne”. The only likeness gate (overlay) FAILed at first measure and was left FAIL.
3. **Unbounded glyph hunting** with no frozen masters (12-commit evenings, π three ways, blotchy nib).
4. **Flagship URL used as a lab** (15 KB folio → 51 KB scan-pane).
5. **Tooling bugs** painted wrong letters (fake-bold, NFC nomina, stigma-for-στ). Necessary fixes; not the failure mode.

Rebuild principles that remain binding: likeness can fail the build; freeze masters before joins; one letter per commit; revert beats iterate; compare to the 1550 scan not to yesterday; flagship stays a folio; honest labels; verify delivered bytes.

---

## 3. Constraints (unchanged)

1. **Same-Unicode.** DOM = ordinary polytonic (Greek Extended). Copy/paste is NFC/NFD Greek, **0 PUA**, no images of text. Ligatures live in GSUB only.
2. **License.** Shipped site glyphs OFL-1.1 or public domain. The 1550 *typeface* is out of copyright; other people's *digital files* are not. Do not embed KS-GrequeX, Jalleau/Imprimerie Nationale, or Douros Anaktoria on greek.craven.fr.
3. **Browsers.** Chromium, Firefox, Safari via `font-feature-settings`. HarfBuzz oracle.
4. **Host.** `greek.craven.fr` is Hetzner private-mode: unauthenticated GET = **401**. Smoke tests must use `~/.secrets/invitedguest`. A 401 is a failure.
5. **Transfer.** Flagship HTML gz + font subset + CSS/JS ≤ 200 KB.

Known digital cuts (license spike must re-verify, then overlay-test only if OFL-compatible):

| Cut | License | Ligatures | Use |
|---|---|---|---|
| Jalleau / Imprimerie Nationale (2004) | Proprietary | yes | research screenshots only |
| Anagrafi KS-GrequeX | Commercial; web-embed fee | 1100+ | not on this site unless Jon later pays |
| Douros Anaktoria | Personal use (2018 clawback); PUA history | yes | not shippable |
| Strockis *Grecs du roi WG* (2001) | “free”, download dead | none | ignore |
| GFS Matthiopoulos promised revival (2017 AEPM) | unknown / not found OFL | planned | **re-check GFS** on day 1; if an OFL file exists and overlay PASSES, ship it and stop drawing |
| GFS Gazis / Didot / Neohellenic | OFL | not Grecs du roi | modern polytonic toggle only (Cardo already fills that slot) |

---

## 4. Method (the digital punch)

Garamond cut **punches**. Each printed letter on every 1550 page is a noisy impression of the same punch (ink spread, paper, wear). Tracing one blot is the wrong inverse problem.

**Pipeline:**

1. Collect **many** high-dpi impressions of each grapheme (and each frequent ligature) from 1550 *gros-parangon* pages.
2. For each slot in the John 1 inventory: cluster, pick 5–15 clean exemplars, deskew, normalise height to the em, optionally average the ink after rigid alignment.
3. Draw **one** canonical cubic outline (UFO glif) that matches the punch, not the paper stain. Human/agent eyes on the overlay of outline vs exemplars.
4. Metrics: set width and sidebearings from the median of the same exemplars, not from Gazis.
5. Marks: separate GPOS anchors (`top`, `bottom`, `iota_sub`) after the letter is frozen. Do not bake polytonic composites until anchors exist.
6. **Tag `masters-v0`** when every letter that appears on John 1 has a frozen outline. Only then ligatures.
7. Ligatures: draw fused forms from the same exemplar set (the metal *has* hundreds of ligatures/abbreviations). Register `liga`/`clig`/`dlig` under `grek`+`DFLT`. Longest-first. **No `rlig`** (WebKit cannot turn it off). Coverage % is reported, never a ship gate.
8. Subset WOFF2 to the John 1 cmap + ligatures. Wire `@font-face` on a **lab** page first. Overlay vs `src/estienne-scan.jpg`. PASS required before touching the flagship HTML.

**What “looks like Grecs du roi” means here (acceptance, not vibes):**

- Overlay `tools/halfline_check.py`: `worst_px` ≤ `half_line_px` (today 15.66 px at the current scan). Verdict PASS in `qa-evidence/overlay-halfline.json`.
- Five letter crops at 21 px vs the scan, archived in `qa-evidence/revival/`: π, σ/ς, γε, nomina (ΘῩ / ΘΣ), endmark. Compared to the **1550 scan**, never to the previous render.
- Shaping: HarfBuzz dump of John 1 with features on/off; copy-paste NFC-diff empty; 0 PUA.
- Honest page chrome: no scan-pane, no `data-wkey`, no review marks on the flagship.

The overlay today FAILs in part because **render_lines=34 vs scan_lines=21** — line-breaking / measure is wrong, not only outlines. The revival card that swaps the font must also match **column measure and line pitch** of the folio (CSS), or overlay cannot pass even with perfect letters.

---

## 5. Sources to acquire (Phase 1)

Keep `src/estienne-scan.jpg` as the **John 1 overlay target** (PD, Bridwell/Commons). It is too small to trace from.

Acquire into `revival/sources/` (git-lfs or gitignored originals + tracked SHA manifest):

| Source | Why | License check |
|---|---|---|
| Wikimedia `Gospel_Estienne_1550.jpg` (already in repo) | overlay target | PD |
| [Zenodo 7876098](https://zenodo.org/records/7876098) ICDAR 2023 Estienne 1550 line-crop set (57 pages, 2045 lines, ~386 MB) | many impressions of the same punches | record the Zenodo license before any derived outline ships; if not PD/CC-BY compatible with OFL *outlines*, use only as on-disk study and trace from PD page scans |
| `https://bibles-online.net/flippingbook/1550/` (the ICDAR acquisition source) | full-page context | PD 1550; site ToS |
| Gallica / BnF / Internet Archive 1550 *Novum Testamentum* (Estienne, Paris) | higher dpi openings of John + other books for rare letters | PD; prefer IIIF max |

Do **not** scrape paywalled ebook shops. Do **not** use Anaktoria/KS-GrequeX outlines as a starting UFO.

---

## 6. Directory contract (new)

```
revival/
  README.md                 # one-page how-to for the next worker
  sources/MANIFEST.json     # url, sha256, license, pages used
  inventory/john1.json      # every letter, mark, ligature, nomen on the folio
  exemplars/<gname>/*.png   # cropped, named, from which page/line
  ufo/GrecsDuRoi.ufo/       # the revival (not a Gazis fork)
  features/grek.fea         # liga/clig/dlig/calt + GPOS
qa-evidence/revival/        # crops, overlay JSON copies, HB dumps
src/fonts/grecs-du-roi.otf  # built; not swapped live until PASS
src/fonts/grecs-du-roi.woff2
docs/TODO.md                # resume checkboxes
docs/implementation-plan.md # this file
```

Gazis pipeline (`tools/cursive_masters.py`, `tools/ligature_engine.py`) stays for history. **Do not** feed it new “scan-form” costumes.

---

## 7. Phased work (kanban children; one concern per card)

### Phase 1 — Source pack + license kill-switch

**Objective:** Enough legal, high-dpi impressions on disk; a written go/no-go on existing OFL revivals.

**Files:** `revival/sources/MANIFEST.json`, optional `revival/license-spike.md`.

**Steps:**

1. Re-check Greek Font Society for an OFL *Grecs du roi* / Matthiopoulos file. If found, subset to John 1, render `estienne-john1.html` against it on a **branch lab page**, run `python3 tools/halfline_check.py`. If PASS, stop the drawing track and ship that face (new `@font-face`, keep Unicode invariant).
2. If not, download Zenodo 7876098 + at least one full-page PD scan set. Record sha256 + license in the manifest.
3. Confirm John 1 overlay target is still `src/estienne-scan.jpg` 812×1276.

**Verify:** `python3 -c "import json; json.load(open('revival/sources/MANIFEST.json'))"` ; at least 20 distinct pages or 200 line crops on disk; license spike concludes DRAW or SHIP-EXISTING.

**Do not:** touch `src/estienne-john1.html`, run `deploy.sh`, stage `qa-evidence/overlay-halfline.json`.

### Phase 2 — John 1 inventory + exemplars

**Depends on:** Phase 1 = DRAW.

**Objective:** A complete slot list for folio 161 and 5–15 exemplar crops per base letter.

**Files:** `revival/inventory/john1.json`, `revival/exemplars/**`.

Inventory schema (do not change):

```json
{
  "page": "estienne-1550-john1",
  "slots": [
    {
      "gname": "pi",
      "unicode": ["π"],
      "role": "letter",
      "count_on_page": 0,
      "exemplars": ["revival/exemplars/pi/001.png"]
    }
  ]
}
```

Roles: `letter` | `mark` | `ligature` | `nomen` | `punct` | `ornament`.

**Verify:** every distinct ink shape on the scan has a slot; every `letter` slot has ≥5 exemplar PNGs; JSON parses.

### Phase 3 — Frozen masters (one letter per commit)

**Depends on:** Phase 2.

**Objective:** UFO outlines for every `letter` on John 1. Tag `masters-v0`.

**Rules (charter, binding):**

- One letter (or one mark class) per git commit on a feature branch.
- After each letter that is frequent on the folio, render a lab HTML and archive a crop vs scan in `qa-evidence/revival/`.
- If the crop is worse than the previous letter's standard, **revert the commit**, do not “one more round”.
- No ligatures, no flagship HTML, no deploy.
- Do not slant Gazis. Empty UFO, new family name.

**Verify:** `fonttools ttx -l src/fonts/grecs-du-roi.otf` lists the inventory letters; `masters-v0` tag exists; `src/estienne-john1.html` blob still `170db827`.

### Phase 4 — Marks and polytonic

**Depends on:** `masters-v0`.

**Objective:** GPOS anchors so precomposed + combining polytonic stacks. Nomina use letters + U+0304, not PUA.

**Verify:** existing builder text-integrity tests; `Υ` + U+0304 does not collapse to U+1FE9 in the HTML builder (already fixed; do not regress).

### Phase 5 — Ligatures from frozen masters (John 1 set only)

**Depends on:** Phase 4.

**Objective:** Draw fused forms that **appear on this folio** (and the four historical heroes γε/μω/οὖν/φησὶ if they appear). Frequency-ranked. feaLib `liga`+`clig`+`dlig`, no `rlig`.

**Verify:** HarfBuzz on/off; copy-paste still plain Greek; coverage.json updated but **not** a ship gate.

### Phase 6 — Measure + overlay PASS, then flagship swap

**Depends on:** Phase 5 + overlay PASS.

**Objective:** CSS column width / line pitch / optical size so render_lines ≈ scan_lines (21, not 34). Then point the flagship `@font-face` at `grecs-du-roi.woff2`. Authenticated deploy.

**Verify:** full charter checklist in `docs/rebuild-charter.md`. Overlay PASS is mandatory. Cache-bust token paired with the new woff2. One-command revert named in the commit.

Until Phase 6 PASSES, greek.craven.fr stays v1-published.

### Phase 7 — Beyond John 1 (later epic)

Extend cmap to a reading-site corpus (Iliad A, a decree, rest of John). Same rules. Not this epic's ship gate.

---

## 8. What not to do (failure modes we already paid for)

- Do not merge `v2-rebuild` HTML while overlay FAILs.
- Do not run `python3 tools/build_estienne_page.py` against the flagship on a tree that still emits lab chrome (tools half landed on main as `9821a74`; `--lab` must exit 1).
- Do not stage dirty `qa-evidence/overlay-halfline.json` or `qa-evidence/sigma-t_dce75f19/`.
- Do not approve crops against previous crops.
- Do not treat 97% fusion coverage as likeness.
- Do not put scan-beside / `data-wkey` back on `/estienne-john1.html`.
- Do not assign two cards to the same GPU, or leave a Grok card Ready overnight.
- Do not work in `/Volumes/RAID10/Projects/latin-audiobooks/.worktrees/t_9b49d908` for this font.

---

## 9. Files likely to change (by phase)

| Phase | Create / modify |
|---|---|
| 1 | `revival/sources/MANIFEST.json`, `revival/license-spike.md` |
| 2 | `revival/inventory/john1.json`, `revival/exemplars/` |
| 3–5 | `revival/ufo/GrecsDuRoi.ufo/`, `revival/features/grek.fea`, `src/fonts/grecs-du-roi.*`, `src/fonts/LICENSES.json` |
| 6 | `src/estienne-john1.html` (font URL + measure only), `qa-evidence/overlay-halfline.json` **on purpose**, `docs/TODO.md` checkboxes |

---

## 10. Tests / validation commands

```bash
cd /Volumes/RAID10/Projects/grecs-du-roi
python3 tools/qa_reading_invariants.py          # flagship still a folio
python3 tools/halfline_check.py                 # likeness; FAIL blocks merge
python3 tools/license_manifest.py --check
# after a font exists:
python3 tools/qa_reader_toggle.py               # Cardo toggle still byte-identical text
```

Authenticated live smoke (Phase 6 only): host `greek.craven.fr`, HTTP 200, sha256 of HTML + woff2.

---

## 11. Risks

| Risk | Mitigation |
|---|---|
| 812 px overlay target cannot show punch-level error | Use it for *layout* overlay; use high-dpi crops for *outline* QA |
| Zenodo license blocks derived OFL | Trace from PD page scans; use ICDAR only as study |
| Agent outlines still not metal | Stop at `masters-v0`, overlay FAIL → escalate to a human type designer RFQ (true Option A), do not resume Gazis |
| Overlay FAIL is line-count (34 vs 21) not letters | Phase 6 measure work; do not keep redrawing π |
| Main is a shared deploy hazard | Feature branches; never `deploy.sh` from a dirty HEAD |

---

## 12. Open questions (do not block Phase 1)

- Exact em size / optical size to match *gros-parangon* at the folio's CSS px.
- Whether woodcut headpiece stays SVG (yes, unless a PD scan tiles cleanly).
- Safari `safaridriver --enable` still a human one-time.

---

**Resume surface:** `docs/TODO.md`.
