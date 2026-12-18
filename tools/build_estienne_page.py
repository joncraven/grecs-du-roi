#!/usr/bin/env python3
"""Build src/estienne-john1.html — the Estienne 1550 folio-161 *reading* page.

Flagship only. This builder must never emit the Phase 2.4 laboratory page
(scan-pane, review-marks, data-wkey word spans, estienne-compare.html).
Those belong in git history (37752e5) or a separate lab route, not on
https://greek.craven.fr/estienne-john1.html (Rebuild Charter L4 / P6).

Text base: corpus/john1_estienne1550.json — scan-collated wording of the
folio (1:1–1:19 up to 'ὅτε'). Surviving L5 fixes that the v1-published
HTML lost in the wholesale rollback, and that the charter says must live
on any rebuild: font-weight 400 (a76c94c), contiguous ΕΥΑΓΓΕΛΙΟΝ
(a76c94c), decomposed nomina Υ+U+0304 (fb0a4e4). No new lab chrome.

Same-Unicode invariant: ordinary polytonic Greek in the DOM. Nomina are
visual spans holding capital letters + U+0304, never PUA.
Rebuild: python3 tools/build_estienne_page.py
Refuses --lab. Abort if the generated HTML contains lab tokens or exceeds
the flagship byte budget.
"""
import json, re, sys, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WH = json.loads((ROOT / "corpus" / "john1_wh.json").read_text(encoding="utf-8"))
SCAN = json.loads((ROOT / "corpus" / "john1_estienne1550.json").read_text(encoding="utf-8"))
OUT = ROOT / "src" / "estienne-john1.html"

# Nomina sacra verified on this folio (corpus.nomina_sacra.attested_forms):
# Υ-final overlined contractions at 1:6/1:13/1:17. Keys are the scan-form
# words they replace; display keeps the letters + U+0304 (paste-safe).
NOMINA = {
    "Θεοῦ":     ("Θ\u03A5", "theo-abbr"),
    "Χριστοῦ":  ("Χ\u03A5", "christou-abbr"),
    "Ἰησοῦ":    ("\u0399\u03A5", "iesou-abbr"),
}

# Right-margin parallel references, transcribed from the scan (corpus
# .marginalia). key = verse whose first line the reference sits beside
# (y-alignment measured against the 300-dpi body-line segmentation).
MARGINALIA = {m["align_verse"]: m for m in SCAN["marginalia"]}
# lines sharing a verse anchor stack under that verse in scan order
MARG_BY_VERSE = {}
for m in SCAN["marginalia"]:
    MARG_BY_VERSE.setdefault(m["align_verse"], []).append(m)

def greek_numeral(n: int) -> str:
    units = ["", "α", "β", "γ", "δ", "ε", "ϛ", "ζ", "η", "θ"]
    tens = ["", "ι", "κ", "λ", "μ", "ν", "ξ", "ο", "π", "ϙ"]
    s = tens[n // 10] + units[n % 10]
    return s + "´"

def nom_render(word: str, caps: str) -> str:
    # Each cap letter gets a U+0304 combining macron.  The caps are already
    # base letters (no diacritics), so the result is naturally decomposed:
    # e.g. "ΘΥ" → Θ+U+0304+Υ+U+0304.  We must NOT NFC-normalize the output
    # (see write step) or the browser will render the precomposed
    # upsilon-with-macron (U+1FE9) as an iota.
    disp = "".join(ch + "\u0304" for ch in caps)
    return (f'<span class="nom" data-full="{word}">{disp}</span>')

def render_verse(n: int, text: str) -> str:
    esc = text
    for word, (caps, cls) in NOMINA.items():
        esc = re.sub(rf'(?<![\u0370-\u1FFF])' + re.escape(word) + r'(?![\u0370-\u1FFF])',
                     nom_render(word, caps), esc)
    vn = greek_numeral(n)
    first = n == 1
    body = esc
    if first:
        # drop-cap Ε lives inside the text flow: copy yields "Ἐν ἀρχῇ…" whole
        assert body.startswith("Ἐν ἀρχῇ"), body[:12]
        body = ('<span class="initial" aria-hidden="false">Ε</span>'
                '<span class="initial-rest">ν ἀρχῇ</span>' + body[len("Ἐν ἀρχῇ"):])
    marg_html = ""
    for m in MARG_BY_VERSE.get(n, []):
        conf = m["confidence"]
        marg_html += (f'<aside class="marginal" data-conf="{conf}"'
                      f' title="{m["raw"]} — confidence {conf}">{m["raw"]}</aside>')
    tail = ""
    if n == 19:  # page break: folio 161 stops at 'ὅτε'
        attested, rest = text.split(" ὅτε", 1)
        body = (f'<span title="attested to here on fol. 161">{attested} ὅτε</span>'
                f'<span class="pagebreak-tail" title="continues on fol. 162; supplied from WH">'
                + rest + "</span>")
    return (f'<div class="verse" data-verse="{n}">'
            f'<span class="vnum" aria-hidden="true">{vn}</span>'
            f'{marg_html}<span class="vtext">{body}</span></div>')

def verse_text(n: int) -> str:
    v = SCAN["verses"].get(str(n))
    if v:
        return v["scan"]
    return WH[str(n)]  # only ever reached for verses past the page extent (none here)

verses_html = "\n".join(
    render_verse(n, verse_text(n))
    for n in sorted(int(k) for k in WH) if n <= 19)

# Headpiece: stylised Renaissance scrollwork band (drawn SVG, PD)
HEADPIECE = """
<svg class="headpiece" viewBox="0 0 820 74" role="img" aria-label="woodcut headpiece">
 <g fill="none" stroke="#2a2115" stroke-width="2.4" stroke-linecap="round">
  <path d="M12 37 H808"/>
  <path d="M410 37 c-18-26-52-30-70-8 -14 17 2 38 22 32 14-4 15-22 2-25"/>
  <path d="M410 37 c18-26 52-30 70-8 14 17-2 38-22 32-14-4-15-22-2-25"/>
  <path d="M300 37 c-26-22-58-16-62 4 -4 18 20 28 33 15 9-9 2-22-10-19"/>
  <path d="M520 37 c26-22 58-16 62 4 4 18-20 28-33 15-9-9-2-22-10-19"/>
  <path d="M190 37 c-22 0-38-14-52-10 -14 4-10 24 6 24 12 0 16-14 4-16"/>
  <path d="M630 37 c22 0 38-14 52-10 14 4 10 24-6 24-12 0-16-14-4-16"/>
  <path d="M96 37 c-16 0-26-8-36-6 M724 37 c16 0 26-8 36-6"/>
  <circle cx="410" cy="30" r="4" fill="#2a2115"/>
  <path d="M410 12 c-6 8 6 12 0 20 M404 18 c4 2 8 2 12 0"/>
 </g>
</svg>"""

HTML = f"""<!DOCTYPE html>
<html lang="grc">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ΤΟ ΚΑΤΑ ΙΩΑΝΝΗΝ ΑΓΙΟΝ ΕΥΑΓΓΕΛΙΟΝ — Estienne 1550, fol. 161</title>
<!-- Recreation of https://upload.wikimedia.org/wikipedia/commons/5/58/Gospel_Estienne_1550.jpg
     (Public domain). Phase 2.4 v2 — Grecs du Roi project, t_8e2d4b30.
     Text: scan-collated Estienne 1550 wording (corpus/john1_estienne1550.json,
      PD); tail of 1:19 from Westcott-Hort. Marginalia + l.i. endmark are the
      scan's own apparatus. All text is live, selectable polytonic Greek
      Unicode (NFD-encoded — canonically equivalent to NFC; copy → normal
      polytonic Greek). Rebuilt by
     tools/build_estienne_page.py — do not hand-edit. -->
<style>
@font-face {{
  /* P6b flagship swap (t_a0cc572f): GrecsDuRoi revival face (exemplar-averaged
     from 1550 metal impressions, OFL, revival/ufo + P4 marks + P5 ligatures).
     Subset = John 1 cmap + ligature lookups. Cache-bust token ?v=REVIVAL_CACHEBUST
     is paired to this file's content sha256 and changes whenever the woff2
     bytes change. Cardo Polytonic stays as fallback for cps the subset lacks. */
  font-family: "GrecsDuRoi";
  src: url("fonts/grecs-du-roi.woff2?v=REVIVAL_CACHEBUST") format("woff2");
  /* Deliberately NO unicode-range: the revival cmap is decomposed-only
     (P4 design), and Chromium does not canonical-decompose composed
     polytonic cps through a limited unicode-range — the whole text must
     be handed to the face, which shapes it via built-in NFD mapping +
     GPOS mark/liga (lab-verified, docs/measure-study.md). Cardo
     Polytonic in the stack catches the cps the subset truly lacks. */
  font-display: block;
}}
@font-face {{
  font-family: "GrecsRoi Greek Cursive";
  src: url("fonts/grecs-roi-greek-cursive.woff2") format("woff2");
  unicode-range: U+0370-03FF, U+1F00-1FFF, U+03F2, U+02BC;
  font-display: block;
}}
@font-face {{
  font-family: "GrecsRoi Greek";
  src: url("fonts/grecs-roi-greek.woff2") format("woff2");
  unicode-range: U+0370-03FF, U+1F00-1FFF;
  font-display: block;
}}
@font-face {{
  font-family: "GFS Didot";
  src: url("fonts/gfs-didot.woff2") format("woff2");
  font-display: block;
}}
@font-face {{
  font-family: "Cardo Polytonic";
  src: url("fonts/cardo-polytonic.woff2") format("woff2");
  unicode-range: U+0020-03FF, U+1F00-1FFF, U+2000-2206, U+2126;
  font-display: block;
}}
:root {{
  --parchment: #efe5c8; --parchment-deep: #e3d3ac;
  --ink: #2a2115; --ink-soft: #453a27; --rubric: #7c2d1c; --rule: #b99f6c;
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0; background: #d3bd8c;
  /* P6b swap: GrecsDuRoi revival is the flagship reading face. The Gazis
     cursive/Greek faces stay ONLY in the specimen page (index.html) — in
     this stack they would steal the composed polytonic cps the revival
     cmap deliberately does not carry (P4 decomposed-only design).
     Fallback order after the revival: Cardo Polytonic (polytonic cps the
     subset lacks, e.g. U+03DB verse numerals), then system serifs. */
  font-family: "GrecsDuRoi", "Cardo Polytonic", "GFS Didot", Cardo, Georgia, "Times New Roman", serif;
  color: var(--ink);
  font-feature-settings: "liga" 1, "clig" 1, "rlig" 1, "dlig" 1, "hlig" 1,
                         "calt" 1, "locl" 1;
  font-variant-ligatures: contextual discretionary;
}}
/* Phase 2.5 reading-site toggle: "modern polytonic (Cardo)" swaps ONLY the
   font-family on the identical NFC text nodes — no text substitution. */
body.mode-modern .folio {{
  font-family: "Cardo Polytonic", "GFS Didot", Cardo, Georgia, "Times New Roman", serif;
  font-feature-settings: "liga" 0, "clig" 0, "rlig" 0, "dlig" 0, "hlig" 0,
                         "calt" 0, "locl" 0;
  font-variant-ligatures: none;
}}
body.mode-modern {{ background: #cbb684; }}
.folio {{
  max-width: 820px; margin: 2rem auto; padding: 2.6rem 2.2rem 3rem;
  background:
    radial-gradient(ellipse at 50% 8%, rgba(255,255,255,.28), transparent 60%),
    radial-gradient(ellipse at 50% 100%, rgba(122,94,46,.18), transparent 55%),
    var(--parchment);
  box-shadow: 0 4px 24px rgba(42,33,21,.35);
  position: relative;
}}
.folio-no {{ position: absolute; top: 1rem; right: 1.4rem; font-size: .95rem; color: var(--ink-soft); }}
.headpiece {{ width: 100%; height: auto; display: block; margin-bottom: .9rem; }}
.title {{
  /* weight 400: the shipped GrecsRoi faces are single-weight (OS/2 400) —
     700 here made Chromium SYNTHESISE a fake bold, giving the capitals a
     generic fallback look instead of the real GrecsRoi letterforms
     (t_76ac62df; scan's title capitals stay honest at regular weight). */
  text-align: center; font-weight: 400; letter-spacing: .06em;
  line-height: 1.45; font-size: 1.5rem; margin: 0 0 1.1rem; color: var(--ink);
}}
.textblock {{
  /* P6b (t_a0cc572f, docs/measure-study.md): the folio body is CONTINUOUS
     prose — verses never start a new line (scan-verified: v2 begins
     mid-line "…Ο ΛΟΓΟΣ. ΟΥΤΟΣ"). Per-verse grid items forced 34 rendered
     lines vs the scan's 27, so the grid collapses to one inline text
     flow; .vnum/.marginal leave the flow (position:absolute) but stay
     in the DOM beside their verse. The measure:font-size and initial
     ratios of the P6a lab win (measure 499 px / fs 30 px / pitch 30 px,
     sweep re-run post-P5: fs 30, lh 1.0) are baked in as CONTAINER cqw
     units so the ratios — and the 27-line count — hold at any viewport.
     100/16.633 = 6.0121cqw; initial box 34x84 / 499 = 6.814 x 16.834cqw. */
  position: relative; container-type: inline-size;
  margin: 0 7rem 0 2.8rem;
  line-height: 1.0; text-align: justify; hyphens: none;
}}
.verse {{ display: inline; font-size: 6.0121cqw; }}
.vnum {{
  position: absolute; left: -2.6rem; width: 2rem;
  text-align: right; font-size: .62em; color: var(--rubric);
  padding-top: .35em; user-select: none;
}}
.vtext {{ display: inline; }}
.marginal {{
  position: absolute; right: -6.4rem; width: 5.4rem;
  text-align: left; font-size: .58em; line-height: 1.5; color: var(--ink-soft);
  user-select: none;
}}
.marginal[data-conf="low"] {{ font-style: italic; text-decoration: underline dotted; }}
.pagebreak-tail {{ color: var(--ink-soft); }}
.initial {{
  /* P6b: floated to match the scan initial box (lab recipe: 34 x 84 px
     inside a 499 px measure at fs 30 = 3.4em of body size). The Gazis-era
     font-weight:700 on a single-weight face triggered Chromium fake-bold
     (a76c94c) — GrecsDuRoi is weight 400, keep it 400. */
  float: left; font-size: 3.4em; line-height: 0;
  padding: 0; margin: 0 1px 0 0;
  color: var(--rubric);
}}
.nom {{ text-transform: uppercase; letter-spacing: .02em; }}
.endmark {{ text-align: right; font-size: .8em; margin-top: 1.1rem; color: var(--ink-soft);
            padding-right: 6.4rem; }}
.toolbar {{
  max-width: 820px; margin: 0 auto; padding: .4rem 2.2rem;
  font-family: Georgia, serif; font-size: .8rem; color: #453a27;
  display: flex; gap: 1rem; align-items: center;
}}
.toolbar a {{ color: #5c1f12; }}
.page-kind {{ font-weight: 600; letter-spacing: .02em; }}
.honesty {{ color: #6a5a40; }}
@media print {{ .toolbar {{ display: none; }} .folio {{ box-shadow: none; margin: 0; }} }}
</style>
</head>
<body>
<div class="toolbar">
  <strong class="page-kind">Reading page</strong>
  <span class="face-toggle" role="radiogroup" aria-label="Typeface">
    <label><input type="radio" name="face" value="roi" checked> GrecsDuRoi revival</label>
    <label><input type="radio" name="face" value="modern"> modern polytonic (Cardo)</label>
  </span>
  <label><input type="checkbox" id="nomTgl" checked> nomina sacra (ΘΥ̅)</label>
  <span class="honesty">project typeface, not a 1550 metal facsimile · ±½-line likeness gate PASS</span>
  <span>text: Estienne 1550 scan-collated (PD) · <a href="index.html">ligature specimen</a> ·
        <a href="../qa-evidence/estienne-scan.jpg">source scan (PD)</a></span>
</div>
<main class="folio" id="folio">
  <div class="folio-no" aria-hidden="true">161</div>
  {HEADPIECE}
  <h1 class="title" lang="grc">ΤΟ ΚΑΤΑ ΙΩΑΝΝΗΝ ΑΓΙΟΝ<br>ΕΥΑΓΓΕΛΙΟΝ.</h1>
  <section class="textblock" id="textblock" spellcheck="false">
{verses_html}
  </section>
  <div class="endmark" aria-hidden="true" title="end-of-page mark attested below the last line (right side)">l. i.</div>
</main>
<script>
/* Nomina-sacra toggle: swaps ΘΥ̅ ⇄ full scan word. Both forms are real Unicode. */
const tgl = document.getElementById('nomTgl');
function applyNom() {{
  document.querySelectorAll('.nom').forEach(s => {{
    const full = s.dataset.full;
    if (tgl.checked) {{
      if (s.textContent !== s._abbr) {{ s._abbr = s._abbr || s.textContent; }}
      s.textContent = s._abbr;
    }} else {{
      s.textContent = full;
    }}
  }});
}}
tgl.addEventListener('change', applyNom);
document.querySelectorAll('.nom').forEach(s => s._abbr = s.textContent);

/* Phase 2.5 face toggle: grecs du roi ⇄ modern polytonic (Cardo).
   Same Unicode text in both modes — only the CSS font stack changes. */
const faceRadios = document.querySelectorAll('input[name="face"]');
function applyFace() {{
  const v = document.querySelector('input[name="face"]:checked').value;
  document.body.classList.toggle('mode-modern', v === 'modern');
  try {{ localStorage.setItem('gdr-face', v); }} catch (e) {{}}
}}
faceRadios.forEach(r => r.addEventListener('change', applyFace));
try {{
  const saved = localStorage.getItem('gdr-face');
  if (saved === 'modern') {{
    document.querySelector('input[name="face"][value="modern"]').checked = true;
    applyFace();
  }}
}} catch (e) {{}}
</script>
</body>
</html>
"""
# NOTE: No NFC normalization here.  The nomina-sacra spans use decomposed
# forms (base letter + U+0304 combining macron) because some fonts render the
# precomposed Greek capital-with-macron codepoints (U+1FE0–U+1FEF) as the
# wrong letter shape.  NFC would collapse e.g. Υ+U+0304 → U+1FE9 (Ῡ), which
# many fonts display as an iota.  The HTML is generated by us; we write the
# exact code points we intend.

# NOTE: the shipped TEXT is NFD (P6b, t_a0cc572f). Why not NFC: the revival
# cmap is letters + combining marks (P4 design), and only Chromium
# canonical-decomposes composed polytonic cps during cmap lookup — Firefox
# and WebKit map the composed codepoint directly, miss the cmap and fall back
# face-per-glyph (measured 2026-12-18: ligature width probes fired in
# Chromium only while the page carried NFC). Shipping NFD makes all three
# engines shape the SAME glyphs through the revival. Copy-paste stays
# ordinary polytonic Greek: NFD is canonically equivalent to NFC and every
# QA copy gate compares NFC-normalized (check_page_text.py).
# The nomina-sacra spans stay decomposed by design (base letter + U+0304):
# NFC would collapse Υ+U+0304 → U+1FE9 (Ῡ), which many fonts display as an
# iota (L5 trap fb0a4e4). NFD-encoding is idempotent for those spans.
LAB_TOKENS = ("data-wkey", "scan-pane", "review-marks", "estienne-compare")
FLAGSHIP_MAX_BYTES = 24_000  # v1-published was 15_185 B; P6b added @font-face + measure CSS comments; 51 KB lab page is the trap


def cache_bust_token() -> str:
    """Pair the font URL's ?v= token to the shipped woff2's content sha256.

    The P5.8 lesson: a rebuilt font with a stable URL served stale cached
    bytes. Token = first 12 hex of the file's sha256 — changes iff bytes
    change, stable across rebuilds of identical bytes."""
    import hashlib
    woff2 = ROOT / "src" / "fonts" / "grecs-du-roi.woff2"
    if not woff2.is_file():
        raise SystemExit("flagship build refused: src/fonts/grecs-du-roi.woff2 "
                         "missing — build the revival subset before the page "
                         "(the @font-face URL must point at real shipped bytes)")
    return hashlib.sha256(woff2.read_bytes()).hexdigest()[:12]


HTML = HTML.replace("REVIVAL_CACHEBUST", cache_bust_token())


def assert_reading_page(html: str) -> None:
    for tok in LAB_TOKENS:
        if tok in html:
            raise SystemExit(
                f"refusing to write flagship: lab token {tok!r} present "
                "(Rebuild Charter L4 — lab chrome is not the reading page)"
            )
    n = len(html.encode("utf-8"))
    if n > FLAGSHIP_MAX_BYTES:
        raise SystemExit(
            f"refusing to write flagship: {n} B exceeds {FLAGSHIP_MAX_BYTES} B budget"
        )


if "--lab" in sys.argv:
    raise SystemExit(
        "refusing --lab: this builder emits the reading page only. "
        "Lab chrome (scan-pane / review-marks / data-wkey) is in git history "
        "at 37752e5, not on src/estienne-john1.html."
    )

assert_reading_page(HTML)
# Ship NFD text so Chromium+Firefox+WebKit all shape through the revival's
# letters+marks cmap (only Chromium decomposes composed cps itself). NFD is
# canonically equivalent — copy-paste stays ordinary polytonic Greek; QA
# gates compare NFC. See the NOTE above LAB_TOKENS.
HTML = re.sub(r">([^<>]+)</",
              lambda m: ">" + unicodedata.normalize("NFD", m.group(1)) + "</",
              HTML)
assert_reading_page(HTML)
OUT.write_text(HTML, encoding="utf-8")
print(f"wrote {OUT} ({OUT.stat().st_size} bytes) [reading page]")
