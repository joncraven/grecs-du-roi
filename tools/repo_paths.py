"""Canonical repo root for QA/build tools.

Never hardcode /Volumes/RAID10/jon/Projects/grecs-du-roi (stale; does not
exist on this Mac) or /Volumes/RAID10/Projects/grecs-du-roi (breaks git
worktrees). Resolve from this file so the same tools work on main and on
.worktrees/<task-id>.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
PAGE = SRC / "estienne-john1.html"
EVIDENCE = ROOT / "qa-evidence"
CURSIVE_WOFF2 = SRC / "fonts" / "grecs-roi-greek-cursive.woff2"
