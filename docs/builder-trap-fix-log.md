# Builder trap-fix landing log (t_a648ae4a)

Landed the **tools-only** half of `v2-rebuild` on `main`; flagship HTML untouched.

- Source: `wt/t_d21f4f1f` commits `d5cf0d2` (builder neutralized) and
  `fbd7639` (QA repo-relative paths + `qa_reading_invariants.py`). The
  `src/estienne-john1.html` hunk of `d5cf0d2` was deliberately NOT taken —
  live folio stays v1-published (blob `170db827`, 15185 B, sha256
  `f28fc2ad5967c910…`, tag `ROLLBACK-to-v1`).
- `tools/build_estienne_page.py` now emits the reading page only: refuses
  `--lab` (exit 1), aborts a write if lab tokens (`data-wkey`, `scan-pane`,
  `review-marks`, `estienne-compare`) appear or output exceeds 20 KB.
- All `tools/qa_*.py` / overlay scripts resolve the repo root via
  `tools/repo_paths.py` (`Path(__file__).parent.parent`) instead of the
  stale hardcoded `/Volumes/RAID10/jon/Projects/grecs-du-roi`.
- Not merged: tag `v2-rebuild` wholesale (HTML change blocked by likeness
  FAIL 26.28 px vs 15.66 px). No deploy from this landing.
- Revert: `git revert` this commit; the builder's prior lab-emitting form is
  in history (`37752e5` lineage).
