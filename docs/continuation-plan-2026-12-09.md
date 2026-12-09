# Grecs du Roi — Continuation Plan (post-Phase 2), 2026-12-09

**Task:** t_abc05fea · **Supersedes nothing** — method stays `docs/implementation-plan.md` (t_9b49d908), gates stay `docs/rebuild-charter.md`. This file records what Phase 2 (`t_58b9e9d5`, approved r6 on grecs-du-roi `main` `94faca0`) actually delivered, what the live page still lacks, and the launched card sequence that closes the gap.

**Flagship:** https://greek.craven.fr/estienne-john1.html — verified 2026-12-09: HTTP 200, 15185 B, sha256 `f28fc2ad5967c910…` = v1-published Gazis-cursive composite (frozen rollback build). This is the "still far from grecs du roi" the user sees.

## 1. What Phase 2 delivered (verified)

- `revival/inventory/john1.json` on `main` `94faca0`: 102 slots — 55 letters, 21 ligatures, 12 punct, 8 marks, 3 nomina, 3 ornaments; 460 exemplar refs; every letter slot ≥5 vision-QC'd isolated high-dpi punches (after 4 review rounds; delta rebuilt as Latin-d class with rho negative control, gamma rebuilt from approved template hits).
- `revival/inventory/_exemplar_ledger.t_58b9e9d5.json`: per-crop source line/word/method for the reworked dirs.
- Letter frequency for ordering (from `count_on_page`): omicron 151, alpha 123, epsilon 113, nu 107, iota 86, tau 86, upsilon 60, sigma.final 57, eta 49, rho 43, kappa 42, omega 37, sigma 33, mu 30, pi 29, gamma 26, lambda 26, theta 20, delta 17 — the first 19 letters cover 1225/1272 letter occurrences on the folio.

## 2. Remaining gaps vs the grecs du roi target

| # | Gap | Evidence | Closed by |
|---|---|---|---|
| G1 | **No GrecsDuRoi font exists.** `revival/ufo/` absent, `src/fonts/grecs-du-roi.{otf,woff2}` absent; the live page still renders the Gazis cursive costume `grecs-roi-greek-cursive.woff2`. | live page grep 2026-12-09; repo tree | Phase 3 cards below |
| G2 | **Likeness gate FAIL**: `qa-evidence/overlay-halfline.json` worst 26.28 px vs half-line 15.66 px; render_lines 36 vs scan_lines 21 — wrong outlines AND wrong measure/line pitch. | overlay JSON (still unstaged per charter) | Phase 6 cards |
| G3 | 0 of 55 letter masters drawn; no `masters-v0` tag; no per-letter crop-vs-scan evidence chain. | `git tag`, `qa-evidence/revival/` | Phase 3 cards |
| G4 | No GPOS mark anchors → polytonic stacks undefined; nomina (ΘῩ etc.) not yet letters+U+0304 in a real face. | no UFO at all | Phase 4 card |
| G5 | No ligature GSUB (`liga`/`clig`/`dlig`) from frozen masters; 21 folio ligature slots inventoried but undrawn. | inventory + no features/ dir | Phase 5 card |
| G6 | No WOFF2 subset, no flagship `@font-face` swap, no cache-bust, no authenticated sha256 deploy record. | live page fonts list | Phase 6 card |

Not gaps (deliberate): live HTML frozen at `170db827` until overlay PASS; Option C closed; no deploy from font-WIP HEADs.

## 3. Launched card sequence (this run)

All cards carry the standing invariants: flagship `src/estienne-john1.html` blob `170db827` / sha256 `f28fc2ad…` untouched until 6b; never `deploy/deploy.sh` except 6b; do not stage dirty `qa-evidence/overlay-halfline.json` or `qa-evidence/sigma-t_dce75f19/`; work on branch `feat/grecs-du-roi-masters`; one letter (or one mark class) per commit; revert on regression; compare only against the 1550 scan.

1. **P3a — Phase 3 bootstrap: UFO + specimen harness + pilot alpha** (no parent; in flight now).
   `pip install --user ufoLib2` (absent on macpro; fontTools/feaLib/cv2/hb-shape present). Create empty `revival/ufo/GrecsDuRoi.ufo` (new family, upM/em + metrics from exemplar medians, not Gazis). Build `tools/revival_specimen.py`: render a glyph from the UFO side-by-side with its exemplars at matched baseline/x-height, archive under `qa-evidence/revival/`. Draw the pilot glyph `alpha` (123 occurrences, 8 approved exemplars) from exemplar tracing → first one-letter commit + first crop-vs-exemplar evidence. Proves the whole loop end-to-end before mass drawing.
2. **P3b — Top-20 minuscule masters, frequency order** (parent P3a). Letters omicron, epsilon, nu, iota, tau, upsilon, sigma.final, eta, rho, kappa, omega, sigma, mu, pi, gamma, lambda, theta, delta (+beta, xi): one letter per commit, crop-vs-scan evidence per frequent letter, revert on regression. No ligatures, no flagship HTML.
3. **P3c — Remaining letter masters + `masters-v0` tag** (parent P3b). Capitals/titling + all residual letter slots until every John 1 `letter` slot has a frozen outline; verify `fonttools ttx -l` lists them; tag `masters-v0`. If the eventual overlay still FAILs at this tag → charter escalation is a human-designer RFQ, NOT a Gazis costume.
4. **P4 — GPOS polytonic marks + nomina** (parent P3c). Anchors `top`/`bottom`/`iota_sub`, precomposed + combining stacks, nomina = letters + U+0304, builder NFC invariant tests green.
5. **P5 — John 1 ligatures from frozen masters** (parent P4). Draw the 21 inventoried ligature slots (frequency-ranked; incl. ge), feaLib `liga`/`clig`/`dlig` under `grek`+`DFLT`, no `rlig`; HarfBuzz on/off dumps; coverage recorded, never a ship gate.
6. **P6a — Measure & line-pitch study (runs parallel with P4/P5)** (parent P3c). Lab page (not flagship): column width/leading/font-size so a preliminary `grecs-du-roi.woff2` build lays out at scan_lines = 21, not 36; `tools/halfline_check.py` run against it; feeds 6b.
7. **P6b — Overlay PASS + flagship swap + authenticated deploy** (parents P4, P5, P6a). Subset ≤200 KB total transfer, five 21px crops (π, σ/ς, γε, nomina, endmark) into `qa-evidence/revival/`, `tools/halfline_check.py` PASS written on purpose, flagship `@font-face` → `grecs-du-roi.woff2` + cache-bust, charter checklist, authenticated 200 + sha256 verification on `greek.craven.fr`, commit names the one-command revert.

## 4. Execution notes learned in Phase 2 (binding for these cards)

- Vision QC at low res misnames isolated punches (δ/ρ/ι/γ/λ class); identity gates must be **objective geometry + anchor SAME/DIFF against confirmed exemplars**, never free naming or GT-decode alone. Same discipline applies to outline-vs-exemplar review: overlay evidence, not vibes.
- Reviewers (grok) reject "mechanical gate green but wrong pixels" — every exemplar/master claim needs an independent read against ground truth in the handoff.
- `gamma/` sits at exactly 5 exemplars and `mu/` at 5 — thinnest material for master drawing; P3b should expect more re-harvest from the ICDAR corpus (scripts preserved under `/Volumes/RAID10/jon/scratch/grecs-exemplar-preview/`).
- Workers crash/reclaim frequently across machines; keep commits small and self-contained so a reclamation loses at most one letter.

**Resume surface:** this file + `docs/TODO.md`.
