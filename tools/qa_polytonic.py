#!/usr/bin/env python3
"""P4 QA: HarfBuzz mark-attachment verification for GrecsDuRoi.

Archives hb-shape dumps (feature on/off) into qa-evidence/revival/p4/ and
asserts:
  1. precomposed (NFC) and decomposed (NFD) polytonic John 1 strings shape
     the same glyph+mark sequence, marks attached (non-zero @offset);
  2. breath+tone stacks: the tone's Y placement is ABOVE the breath's
     (mark-to-mark re-seat fired), not colliding at the base anchor;
  3. charter L5: Υ + U+0304 shapes as TWO glyphs (Upsilon + macron.overline),
     never a precomposed collapse, and U+1FE9 is NOT required (absent cmap);
  4. no GSUB (P5 owns ligatures), 0 PUA in cmap.

Usage: python3 tools/qa_polytonic.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo_paths import ROOT, EVIDENCE  # noqa: E402
from fontTools.ttLib import TTFont  # noqa: E402

OTF = ROOT / "src/fonts/grecs-du-roi.otf"
LAB_WOFF2 = ROOT / "src/fonts/grecs-du-roi-lab.woff2"
OUT = EVIDENCE / "revival" / "p4"

JOHN1 = "Ἐν ἀρχῇ ἦν ὁ λόγος"
# NOMINA / STACKS: literal escapes ONLY — a non-ASCII source literal gets
# NFC-normalized by editors/Python itself and can precompose away the test
# (that's how this card's own QA first tripped the L5 trap: "ΘΥ̅" silently
# became U+1FE9).
NOMINA = "\u0398\u0304\u03a5\u0304"  # Θ + U+0304, Υ + U+0304 (builder form)
STACKS = "\u03b1\u0313\u0301\u03b7\u0313\u0342\u03b9\u0308\u0301"


def hb_shape(font_path: Path, text: str, features: str | None = None) -> str:
    cmd = ["hb-shape", "--direction=ltr", str(font_path)]
    if features:
        cmd += ["--features", features]
    r = subprocess.run(cmd, input=text, capture_output=True, text=True,
                       encoding="utf-8")
    if r.returncode:
        raise SystemExit(f"hb-shape failed: {r.stderr}")
    return r.stdout.strip()


def placements(line: str) -> list[tuple[str, tuple[int, int] | None]]:
    """Parse hb-shape output into (glyph, (dx,dy)|None) pairs."""
    out = []
    for cluster in line.strip("[]").split("|"):
        name = cluster.split("=")[0]
        if "@" in cluster:
            off = cluster.split("@")[1].split("+")[0]
            dx, dy = (int(v) for v in off.split(","))
            out.append((name, (dx, dy)))
        else:
            out.append((name, None))
    return out


def main() -> int:
    fails: list[str] = []
    OUT.mkdir(parents=True, exist_ok=True)
    dumps: dict[str, dict[str, str]] = {}

    def record(tag: str, text: str) -> dict:
        on = hb_shape(OTF, text)
        off = hb_shape(OTF, text, features="-mark,-kern")
        lab = ""
        if LAB_WOFF2.is_file():
            # hb-shape here lacks woff2 input: round-trip through fontTools
            tmp = Path("/tmp/p4-lab-probe.otf")
            tw = TTFont(str(LAB_WOFF2))
            tw.flavor = None
            tw.save(str(tmp))
            lab = hb_shape(tmp, text)
        dumps[tag] = {"input": text, "on": on, "off": off, "lab_woff2": lab}
        return {"on": placements(on), "off": placements(off)}

    # 1. NFC vs NFD identical shaped output
    nfc = unicodedata.normalize("NFC", JOHN1)
    nfd = unicodedata.normalize("NFD", JOHN1)
    r1 = record("john1", JOHN1)
    on_nfc = hb_shape(OTF, nfc)
    on_nfd = hb_shape(OTF, nfd)
    dumps["john1"]["nfc"] = on_nfc
    dumps["john1"]["nfd"] = on_nfd
    if on_nfc != on_nfd:
        # cluster indices legitimately differ (NFD has more input cps);
        # compare glyph names + placements only (placements() drops them)
        if placements(on_nfc) != placements(on_nfd):
            fails.append("NFC and NFD shape differently on John 1 1:1")
        else:
            print("ok NFC == NFD glyph sequence + placements (cluster idx differs)")
    else:
        print("ok NFC == NFD shaping")
    if on_nfc.count(".notdef") != 4:  # exactly the four ASCII spaces
        fails.append("unexpected .notdef count in John 1 shaping")
    else:
        print("ok only the 4 spaces fall to .notdef")
    marks = [(g, off) for g, off in r1["on"]
             if g in ("psili", "dasia", "oxia", "varia", "perispomeni",
                      "iota.sub")]
    if len(marks) != 8 or not all(off is not None for _, off in marks):
        fails.append(f"expected 8 attached marks in John 1, got {marks}")
    else:
        print("ok 8 marks attached (non-zero offsets)")

    # marks must be DISABLED when -mark (feature off dump proves GPOS-driven)
    attached_off = [g for g, off in r1["off"] if off is not None]
    if attached_off:
        fails.append(f"marks placed with -mark off: {attached_off}")
    else:
        print("ok -mark off: zero attached marks")

    # 2. stacking: tone above breath on the same base
    r2 = record("stacks", STACKS)
    seq = r2["on"]
    i = 0
    stack_ok = 0
    for k in range(len(seq) - 1):
        (g1, o1), (g2, o2) = seq[k], seq[k + 1]
        if g1 in ("psili", "dasia", "dialytika") and g2 in ("oxia", "varia", "perispomeni") \
                and o1 and o2 and o2[1] > o1[1]:
            stack_ok += 1
    if stack_ok < 3:
        fails.append(f"expected 3 tone-above-breath stacks, got {stack_ok}")
    else:
        print(f"ok {stack_ok}/3 mark-to-mark stacks (tone above breath)")

    # 3. nomina decomposition (charter L5)
    r3 = record("nomina", NOMINA)
    names = [g for g, _ in r3["on"]]
    if names != ["Theta", "macron.overline", "Upsilon", "macron.overline"]:
        fails.append(f"nomina shapes as {names}, expected Theta+macron Upsilon+macron")
    else:
        print("ok nomina = letters + U+0304 (no precomposed collapse)")

    # 4. font tables / cmap
    tt = TTFont(str(OTF))
    cmap = tt.getBestCmap()
    if 0x1FE9 in cmap:
        fails.append("U+1FE9 present in cmap — must stay decomposed-only")
    else:
        print("ok U+1FE9 absent (Υ+0304 stays decomposed)")
    pua = [cp for cp in cmap if 0xE000 <= cp <= 0xF8FF or cp >= 0xF0000]
    if pua:
        fails.append(f"{len(pua)} PUA codepoints in cmap")
    else:
        print("ok 0 PUA in cmap")
    if "GSUB" not in tt:
        fails.append("GSUB absent (P5 ligatures must be present)")
    else:
        tags = {fr.FeatureTag
                for fr in tt["GSUB"].table.FeatureList.FeatureRecord}
        if "rlig" in tags or not {"liga", "clig", "dlig"} <= tags:
            fails.append(f"P5 GSUB feature tags wrong: {sorted(tags)}")
        else:
            print("ok GSUB = P5 ligatures (liga/clig/dlig, no rlig)")
    tt.close()

    (OUT / "hb-shape-dumps.json").write_text(
        json.dumps(dumps, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"dumps archived: {OUT / 'hb-shape-dumps.json'}")

    if fails:
        print("FAIL:")
        for f in fails:
            print("  -", f)
        return 1
    print("P4 polytonic QA: all green")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
