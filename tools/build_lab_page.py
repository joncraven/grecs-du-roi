#!/usr/bin/env python3
"""P6a lab route builder (t_59485887).

Generates src/estienne-john1-lab.html — a MEASUREMENT harness, not a reading
page (Rebuild Charter L4: the flagship stays a folio; this is a separate route).

Design:
  * 1 CSS px == 1 scan px: viewport = estienne-scan.jpg sheet (812x1276).
  * DOM extracted 1:1 from the flagship <main> (identical NFC text nodes,
    identical .vtext structure the overlay harness measures), text
    re-normalized to NFD so the revival OTF (letters + combining marks,
    GPOS `mark`) actually shapes instead of falling back per composed cp.
  * Type is the preliminary masters-v0 build src/fonts/grecs-du-roi.otf;
    Cardo Polytonic is the fallback face for the 3 cps revival does not
    carry yet (U+00B4, U+00B7, U+03DB).
  * Layout knobs are URL query params (?fs=&w=&lh=&init=) so
    tools/measure_sweep.py can probe without rebuilding; the sweep's winning
    values are baked in as the defaults below.

Never touches src/estienne-john1.html; refuses to run if the flagship blob
drifts from 170db827.
"""
import hashlib
import re
import sys
import unicodedata
from pathlib import Path

base = Path(__file__).resolve().parent.parent
FLAG = base / "src" / "estienne-john1.html"
OUT = base / "src" / "estienne-john1-lab.html"

# invariants
FLAG_BLOBS = ("170db827",)  # git blob short-sha prefixes allowed


def flagship_sha() -> str:
    import subprocess
    return subprocess.run(["git", "hash-object", str(FLAG)],
                          capture_output=True, text=True,
                          cwd=base).stdout.strip()


FLAG_SHA = flagship_sha()
if not any(FLAG_SHA.startswith(p) for p in FLAG_BLOBS):
    raise SystemExit(f"flagship blob {FLAG_SHA} not in {FLAG_BLOBS} — abort, "
                     "P6a lab builder must run against the frozen v1 flagship")

html = FLAG.read_text(encoding="utf-8")
m = re.search(r"<main class=\"folio\" id=\"folio\">.*?</main>", html, re.S)
if not m:
    raise SystemExit("could not extract <main> from flagship")
MAIN = m.group(0)

# NFD so revival's letters + GPOS combining marks shape (lab-only transform;
# the flagship stays NFC). Chrome maps codepoints through cmap and does not
# canonical-decompose composed polytonic cps itself.
MAIN_NFD = re.sub(
    r">([^<>]+)</",
    lambda mm: ">" + unicodedata.normalize("NFD", mm.group(1)) + "</",
    MAIN,
)

# winning values baked by the sweep (see docs/measure-study.md)
DEFAULTS = {
    "fs": "28.0",       # .vtext font-size, px == scan px (scan cap-height class)
    "w": "499",         # textblock measure, px (scan column x59..558)
    "lh": "1.0714",     # line-height (28.0 * 1.0714 = 30.0 px == scan pitch)
    "init": "3.4",      # floated initial font-size in em of .vtext fs
}

LAB_CSS = """
/* ---- P6a LAB: 1 CSS px == 1 scan px (sheet 812x1276) ---- */
@font-face {
  font-family: "GrecsDuRoi Revival";
  src: url("fonts/grecs-du-roi.otf") format("opentype");
  font-display: block;
}
@font-face {
  font-family: "Cardo Polytonic";
  src: url("fonts/cardo-polytonic.woff2") format("woff2");
  font-display: block;
}
:root { --fs: %(fs)spx; --w: %(w)spx; --lh: %(lh)s; --init: %(init)s; }
html, body { margin: 0; background: #6b6154; }
.lab-banner {
  position: fixed; z-index: 9; top: 0; left: 0; right: 0; padding: .3rem .6rem;
  background: #1b1712; color: #d9c9a3; font: 12px/1.3 ui-monospace, Menlo, monospace;
}
.lab-banner a { color: #9ec7ff; }
.folio {
  width: 812px; height: 1276px;                 /* == scan sheet */
  margin: 0; padding: 0; position: relative; background: transparent;
  box-shadow: none; overflow: hidden;
}
.folio-no, .headpiece, .title { display: none; } /* title/headpiece live at y<300,
   outside the body-line window the harness segments */
#textblock {
  position: absolute;
  left: 59px;                                   /* scan column x0 (measured) */
  top: 326px;                                   /* first body-line band top */
  width: var(--w);
  text-align: justify; hyphens: none; color: #17120b;
  font-family: "GrecsDuRoi Revival", "Cardo Polytonic", Cardo, serif;
  font-size: var(--fs); line-height: var(--lh);
}
/* The folio body is CONTINUOUS prose: verses never start a new line
   (verified against the scan: verse 2 begins mid-line "…Ο ΛΟΓΟΣ. ΟΥΤΟΣ").
   Lab layout therefore flattens the flagship's per-verse grid to inline. */
.verse { display: inline; }
.vtext { display: inline; }
.vnum { display: none; }                        /* margin numbers are outside x0 */
.marginal { display: none; }                    /* marginalia: separate column */
.initial {
  float: left;
  width: 34px; height: 84px;                    /* scan initial box (x59..93, band h~84) */
  font-size: calc(var(--init) * 1em); line-height: 0;
  padding: 0; margin: 0 1px 0 0;
}
.nom { text-decoration: none; }
.endmark { display: none; }                     /* l.i. mark is outside the body block */
""" % DEFAULTS

LAB_JS = """
// P6a lab: URL query overrides so tools/measure_sweep.py can probe CSS knobs
// without rebuilding the page. ?fs=17.2&w=499&lh=1.7427&init=3.4
const q = new URLSearchParams(location.search);
const rs = document.documentElement.style;
for (const [k, v] of q) {
  if (k === 'lh' || k === 'init') rs.setProperty('--' + k, v);
  else if (k === 'fs' || k === 'w') rs.setProperty('--' + k, v + 'px');
}
"""

BANNER = ('<div class="lab-banner">P6a LAB — measure harness, NOT the reading '
          'page (flagship: <a href="estienne-john1.html">estienne-john1.html</a>) · '
          'font: masters-v0 grecs-du-roi.otf · text NFD · 1px = 1 scan px</div>')

LAB = f"""<!doctype html>
<!-- GENERATED by tools/build_lab_page.py — P6a measure lab, do not hand-edit,
     do not deploy (deploy.sh never; charter L4). Flagship blob {FLAG_SHA[:8]}. -->
<html lang="grc">
<head>
<meta charset="utf-8">
<title>grecs du roi — P6a measure lab (John 1)</title>
{"".join("<style>" + LAB_CSS + "</style>")}
</head>
<body>
{BANNER}
{MAIN_NFD}
<script>{LAB_JS}</script>
</body>
</html>
"""

OUT.write_text(LAB, encoding="utf-8")
print(f"wrote {OUT} ({len(LAB.encode('utf-8'))} B) from flagship blob {FLAG_SHA[:8]}")
print(f"defaults: {DEFAULTS}")
