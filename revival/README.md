# GrecsDuRoi revival

Exemplar-averaged revival of Claude Garamond’s *Grecs du roi* (Estienne 1550 *gros-parangon*). Family name `GrecsDuRoi`. Option C (GFS Gazis costume) is closed.

## Phase 1 — DRAW (done)

- Kill-switch: **no OFL Grecs du roi file** at GFS / Matthiopoulos. See `license-spike.md`.
- Overlay target remains `src/estienne-scan.jpg` (812×1276, PD).
- Sources: `sources/MANIFEST.json`. Large binaries gitignored under `sources/originals/`.

## Phase 2 — inventory + exemplars (this card)

- `inventory/john1.json` — every distinct ink shape on folio 161 (John 1 / PDF p195).
- `exemplars/<gname>/*.png` — high-dpi crops from ICDAR line images and the 1550 PDF. **Not** from the 812 px overlay JPEG.
- Capitals live in `exemplars/cap-Alpha/` etc. APFS is case-insensitive, so `alpha/` and `Alpha/` cannot coexist.
- Rebuild: `python3 revival/inventory/build_john1.py` (also recrops). JSON-only: scan the exemplar dirs into the schema in `build_john1.build_inventory`.

## Do not

- Edit `src/estienne-john1.html` or run `deploy/deploy.sh`.
- Stage `qa-evidence/overlay-halfline.json` or `qa-evidence/sigma-t_dce75f19/`.
- Draw UFO outlines (Phase 3).

## Next

Phase 3: empty UFO `GrecsDuRoi`, one letter per commit, freeze `masters-v0`.
