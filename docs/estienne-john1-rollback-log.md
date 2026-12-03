# Rollback log — `estienne-john1.html` → v1-published

**Task:** t_70dcd27f ("Rollback estienne-john1.html to its first published version")
**Rollback date:** 2026-12-03
**Live URL:** `https://greek.craven.fr/estienne-john1.html`
**Repo:** `/Volumes/RAID10/Projects/grecs-du-roi` (branch `main`)

## v1 identifier used

Per `docs/estienne-john1-revision-audit.md` (t_817526ff), the rollback target is
the **v1-published pair** — the first HTTPS ship of the reading page on
`greek.craven.fr` (Phase 2.5: cursive face + Cardo toggle), *before* the
handwritten-ductus / feet / nib / π rewrites and the Phase 2.4 laboratory chrome.

| Asset | v1-published blob | Size | sha256 (first 16) |
|---|---|---|---|
| `src/estienne-john1.html` | `170db827` @ commit `cfe2d4a` (2026-11-10 05:26 +0100) | 15185 B | `f28fc2ad5967…` |
| `src/fonts/grecs-roi-greek-cursive.woff2` | `c448c26f` @ commit `7a6c431` (2026-11-10 00:49 +0100) | 38172 B | `4369ee291de9…` |

## What was reverted

- HTML `50936 B → 15185 B` (dropped the Phase 2.4 scan-beside / word-by-word
  lab chrome, 268 `data-wkey` word spans, review colours, cache-bust tokens,
  and the sigma-shape cache-bust).
- Cursive woff2 `66212 B → 38172 B` (restored the Phase 2.2 overlap-fusion cut,
  165 ligatures / 97.3% coverage — the face that was live at v1-published).

## What was deliberately NOT reverted

Per the audit's "What did not get worse" list, these are retained in the tree
and are not touched by this rollback:

- Scan-collated John 1 wording + honest marginalia / nomina / `l. i.` endmark
  (`dbdc2c8`).
- Contiguous title `ΕΥΑΓΓΕΛΙΟΝ` + real 400 weight (`a76c94c`).
- Decomposed nomina `Υ+U+0304` (`fb0a4e4`).
- Word-initial `γε` rule (`f458f1a`).
- Copy-paste = ordinary polytonic Unicode (constraint 1) — held.

The rollback restores only the two assets that dominate the *look* of the page
(the HTML shape and the cursive webfont). It is **not** a whole-tree checkout of
`c76369f` (which would drop scan-collated wording) and **not** a HEAD-HTML-with
old-font mix (which would 404 / stick on the cache-bust token).

## Verification

- On-disk blobs match the audit's recorded v1-published identifiers exactly
  (`git hash-object` + `sha256` cross-check against the audit table).
- All four `@font-face` fonts referenced by the v1 HTML exist at HEAD
  (`grecs-roi-greek-cursive`, `grecs-roi-greek`, `gfs-didot`,
  `cardo-polytonic`); the linked `../qa-evidence/estienne-scan.jpg` and
  `index.html` also exist, so the rolled-back page has no dangling asset links.
- No other page or shared component was modified (diff limited to the two
  target files).

## Commit / tag

- Commit subject begins `ROLLBACK-to-v1` and is annotated with the tag
  `ROLLBACK-to-v1` for easy lookup later.
