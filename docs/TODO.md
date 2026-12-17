# Grecs du Roi — resume checklist

Source of truth for the *method*: `docs/implementation-plan.md` (2026-12-04, t_9b49d908).
Charter (gates): `docs/rebuild-charter.md`.
**Live card sequence since Phase 2 closed:** `docs/continuation-plan-2026-12-09.md` (t_abc05fea, 2026-12-09) — Phase 3 masters cards P3a–P6b.
Do not treat this file as permission to costume Gazis or to deploy.

## Settled

- [x] Root causes of the failed iterations (audit `docs/estienne-john1-revision-audit.md`)
- [x] Live site rolled back to v1-published (tag `ROLLBACK-to-v1`; HTML 15185 B `f28fc2ad5967c910`; cursive woff2 38172 B `4369ee291de96580`)
- [x] Rebuild charter (likeness can fail the build; freeze masters; one letter/commit; flagship is a folio)
- [x] Builder on main no longer emits lab chrome by default (`9821a74`; `--lab` exits 1)
- [x] **Thesis:** agent-commissioned **exemplar-averaged revival** (Option B). Option C forbidden. Human type-designer RFQ only if `masters-v0` + overlay still FAIL.
- [x] New family name `GrecsDuRoi` — not a Gazis fork
- [x] Live flagship frozen until overlay PASS

## Phase 1 — sources + license kill-switch

- [x] Re-check GFS / Matthiopoulos for an OFL Grecs du roi file (2026-12-04: none; 16th-c catalog is Complutum only)
- [x] No OFL file → no lab overlay; `revival/license-spike.md` ends `VERDICT: DRAW` (t_bf1d5269)
- [x] DRAW pack: Zenodo 7876098 (2045 line crops / 57 pages, CC-BY-4.0) + bibles-online 1550 folio PDF (512 pp, PD) + 24 page renders
- [x] `revival/sources/MANIFEST.json` with sha256 + license per file (originals gitignored; no git-lfs)
- [x] Do not touch flagship HTML / do not deploy

## Phase 2 — John 1 inventory + exemplars

- [x] `revival/inventory/john1.json` (schema in the plan)
- [x] ≥5 exemplar crops per base letter
- [x] Every ink shape on `src/estienne-scan.jpg` has a slot

## Phase 3 — frozen masters

- [x] Empty UFO `revival/ufo/GrecsDuRoi.ufo` (new family) — t_52781ca4; metrics frozen in `revival/ufo/METRICS.md`
- [x] Pilot master `alpha` drawn from 8 exemplars (vote-trace) — t_52781ca4; `qa-evidence/revival/alpha/` IoU vs exemplars 0.61–0.76 vs 0.50 exemplar-vs-exemplar ceiling
- [x] One letter per commit on a feature branch (P3b: frequency order, harness `tools/revival_specimen.py`)
- [x] Crop vs 1550 scan after each frequent letter; revert on regression
- [x] Tag `masters-v0` (P3c t_cb9df86b: 55/55 John 1 letters in `src/fonts/grecs-du-roi.otf`)
- [x] Flagship HTML blob still `170db827` — `tools/revival_acceptance.py` gate green

## Phase 4 — marks / polytonic

- [ ] GPOS anchors (`top`, `bottom`, `iota_sub`)
- [ ] Nomina = letters + U+0304 (no PUA)
- [ ] Builder NFC nomina test still green

## Phase 5 — John 1 ligatures

- [ ] Fused forms from exemplars, not overlap-glue of Gazis
- [ ] `liga`/`clig`/`dlig` only (no `rlig`)
- [ ] HarfBuzz on/off; copy-paste still plain Greek
- [ ] Coverage % recorded, **not** a ship gate

## Phase 6 — overlay PASS then live swap

- [ ] CSS measure so render_lines ≈ scan_lines (21, not 34)
- [ ] `python3 tools/halfline_check.py` → PASS (`worst_px` ≤ half-line)
- [ ] Five letter crops vs scan in `qa-evidence/revival/`
- [ ] Flagship `@font-face` → `grecs-du-roi.woff2` + cache-bust
- [ ] Charter checklist all green
- [ ] Authenticated 200 on `greek.craven.fr` with matching sha256
- [ ] Commit names the revert command

## Never

- [ ] Merge overlay-FAIL HTML
- [ ] Run `deploy/deploy.sh` from a font-WIP HEAD
- [ ] Stage unrelated `qa-evidence/overlay-halfline.json` / `sigma-t_dce75f19/`
- [ ] Resume `cursive_masters.py` / `ligature_engine.py` costumes
