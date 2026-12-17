import json
from pathlib import Path
ROOT = Path('/Volumes/RAID10/Projects/grecs-du-roi/.worktrees/t_79c78fd6')
import sys
sys.path.insert(0, str(ROOT/'tools'))
from repo_paths import ROOT as R  # noqa
inv = json.loads((ROOT/'revival/inventory/john1.json').read_text())
slots = inv['slots']
ko = ['Alpha','Beta','Delta','Iota','Omicron','Omega','Phi','Tau','Chi','Gamma','Epsilon','Eta','Theta','Kappa','Lambda','Mu','Nu','Pi','Upsilon']
print("=== inventory slots for KO BODY CAPITALS (gname, no cap-/titling) ===")
for s in slots:
    g = s['gname']
    if g in ko and not g.startswith('cap-') and 'titling' not in g:
        ex = s.get('exemplars', [])
        print(f"{g:10s} uni={s.get('unicode')!r:8} n={len(ex)} ex={ex[0] if ex else None}")
