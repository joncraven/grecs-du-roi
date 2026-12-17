import json
from pathlib import Path
ROOT = Path('/Volumes/RAID10/Projects/grecs-du-roi/.worktrees/t_79c78fd6')
inv = json.loads((ROOT/'revival/inventory/john1.json').read_text())
ko_caps = ['Gamma','Epsilon','Eta','Theta','Kappa','Lambda','Mu','Nu','Pi','Upsilon']
print('=== inventory slots matching KO (cap or titling) ===')
for s in inv['slots']:
    g = s['gname']
    if any(k in g for k in ko_caps) and ('cap-' in g or 'titling' in g):
        ex = s.get('exemplars', [])
        print(f"{g:18s} uni={s.get('unicode')!r:6} n_exemplars={len(ex)} provenance={s.get('provenance','')[:90]}")
        for p in ex:
            ok = Path(ROOT/p).is_file()
            print(f'      {"OK " if ok else "MISS"} {p}')
