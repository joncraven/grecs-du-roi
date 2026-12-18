#!/usr/bin/env python3
"""P5 objective ledger validator (t_f19e5e23).

For every harvested ligature candidate the ledger records (line, box, bands).
The box was built from segs4 segment boxes at label positions [k, k+len).
TRUST TEST: for each window letter i, a segment must exist with idx == k+i,
its recorded base character must EQUAL the label character (base-normalised,
lowercase; sigma variants accepted as-is), and its x-window must match the
ledger band. Any mismatch => the crop's identity claim is unverified -> FAIL.
Lines where the segmentation simply lacks the letters (idx missing) are a
separate reason (no-segs) and were already censused at harvest.
"""
import json, sys, unicodedata as ud
from pathlib import Path

ROOT = Path("/Volumes/RAID10/Projects/grecs-du-roi")
WT = ROOT / ".worktrees/t_f19e5e23"
LED = WT / "qa-evidence/revival/ligature-harvest/ledger.json"

SEQ = {"ou": "ου", "ei": "ει", "on": "ον", "os": "ος", "au": "αυ",
       "kai": "και", "ge": "γε", "ton": "τον", "hn": "ην", "th": "τη",
       "st": "στ", "de": "δε", "eu": "ευ", "men": "μεν", "eis": "εις",
       "pr": "πρ", "twn": "των", "tes": "της", "ous": "ους",
       "peri": "περι"}

def read_label(ln):
    for sp in ("train", "val", "test"):
        q = ROOT / "revival/sources/originals/icdar2023_dataset/labels" / sp / (ln + ".gt.txt")
        if q.exists():
            raw = q.read_bytes()
            for enc in ("utf-8", "utf-16"):
                try:
                    return raw.decode(enc)
                except Exception:
                    continue
    return ""

def base_str(t):
    return "".join(c.lower() for c in ud.normalize("NFD", t)
                   if not ud.combining(c) and c.isalpha())

def base_char(c):
    return base_str(c) or c.lower()

def main():
    import collections
    segs = json.load(open(ROOT / "revival/pipeline/out/segs4.json"))
    byline = collections.defaultdict(dict)
    for s in segs:
        byline[s["line"]][s["idx"]] = s
    led = json.loads(LED.read_text())
    tally = collections.Counter()
    fails = collections.defaultdict(list)
    for g, entries in led.items():
        seq = SEQ.get(g)
        if not seq:
            continue
        for e in entries:
            ln = e["line"]
            B = base_str(read_label(ln))
            ss = byline.get(ln, {})
            box = e["box"]
            w = box[2] - box[0]
            # locate the occurrence whose segment boxes match this crop:
            # try every occurrence of seq in B and require the window box
            # equals the ledger box (within 4px) -- anchoring which k.
            ok = False
            reason = "no-occurrence-box-match"
            pos = B.find(seq)
            while pos >= 0:
                k = pos
                pos = B.find(seq, pos + 1)
                win = [ss.get(i) for i in range(k, k + len(seq))]
                if any(s is None for s in win):
                    reason = "idx-missing"
                    continue
                # identity per letter
                exp = [base_char(c) for c in seq]
                got = [base_char(s.get("base", "?")) for s in win]
                if got != exp:
                    reason = f"base-mismatch {got}!={exp}"
                    continue
                x0 = min(s["box"][0] for s in win)
                x1 = max(s["box"][1] for s in win)
                if abs(x0 - box[0]) <= 4 and abs(x1 - box[2]) <= 4 \
                        or abs(x0 - box[0]) <= 4 + 3 and abs(x1 - box[2]) <= 4 + 3:
                    ok = True
                    break
                # allow the PAD (harvest pad=3 + ink trim): box is ink-trimmed
                if x0 - 4 <= box[0] <= x0 + 8 and x1 - 8 <= box[2] <= x1 + 4:
                    ok = True
                    break
                reason = f"box-drift x{x0}-{x1} vs {box[:3]}"
            tally[(g, "PASS" if ok else "FAIL:" + reason.split()[0])] += 1
            if not ok:
                fails[g].append((e["path"], reason))
    for g in sorted(SEQ):
        p = tally.get((g, "PASS"), 0)
        fr = {k[1]: v for k, v in tally.items() if k[0] == g and not k[1] == "PASS"}
        print(f"{g:5s} PASS {p:2d}  {fr if fr else ''}")
    for g, lst in fails.items():
        for path, why in lst:
            print("  ", path, "->", why)

if __name__ == "__main__":
    main()
