# GrecsDuRoi — frozen em metrics (P3a, t_52781ca4, 2026-12-09)

These values are **frozen**. P3b/P3c/P4/P5 draw from them and MUST NOT
re-derive. Machine-readable twin: `METRICS.json` (next to this file); the UFO
carries them in `fontinfo.plist` + `lib.plist` (`com.grecsduroi.*`).
Re-derivation script (re-validation only): `tools/revival_metrics.py`.

## Derivation

**Corpus.** The ICDAR 2023 Estienne-1550 line-crop set
(`revival/sources/originals/icdar2023_dataset/`, sha in `sources/MANIFEST.json`)
— the same high-dpi scans the exemplar PNGs were cropped from, so all
measurements below and every exemplar crop share **one pixel scale**. 37
pages / 2045 line images scanned; lines kept only in the dominant
gros-parangon body cluster (measured x-height 35–46 px; the entire John 1
text body is this one size).

Per line image (threshold `ink = im<128`, 8-connected components, area ≥ 25,
width < 35 % of line — drops rules/ornament, inside 2–98 % x):

- **baseline** = smoothed mode of component bottoms (feet), searched in the
  40–92 % crop-height band;
- **x-height** = median span of components standing on that baseline whose
  span is within ±25 % of the rough median (excludes caps, ascenders, and
  floating diacritic debris);
- **ascender** = p50 (and p90 = "zone" cap) of foot-standing component
  heights in (1.2, 3.0)× x-height — the δ/λ/φ/β tall-minuscule zone;
- **descender** = p50 typical / p90 deepest below-baseline depth of
  components crossing the baseline (ρ/ζ/π/φ/υ tails);
- **mark zone** = floating components entirely above the x-height line
  (breathings/accents): p50 bottom-above-baseline, p90 top-above-baseline —
  the P4 GPOS `top` anchor ceiling;
- **word-space** = p50 horizontal gap between adjacent x-height letters
  inside words — the sidebearing source (plan §4 step 4: metrics from
  exemplar medians, not Gazis).

**Body/em.** The gros-parangon was cast with normal line-fitting (folio set
without added leading), so **1 em (body) = 1 line pitch**. Pitch measured on
consecutive line crops of the same page: `pitch = (cropHeight−baseline_L) +
baseline_{L+1}`; per-page medians over the size cluster. Median corpus pitch
= **147 ICDAR px**, corpus median x-height = **42 px** →
`x-height/body = 0.286` — consistent with Renaissance gros-parangon faces
(≈ 0.28–0.30 x-height/body, vs 0.45 for the rejected Gazis costume).

**Cross-scale sanity.** The same folio from the bibles-online PDF
(`1550_Stephanus_Greek_NT.pdf`, rendered 4× = 288 dpi) gives John 1 body
pitch ≈ 125–130 px; its dithered ink under-reads letter spans (apparent
x-height ≈ 26 px, ratio 0.20 — thin-stroke breakage, not geometry), which is
exactly why the corpus geometry is measured on the ICDAR rasters instead. The
inked text column (ICDAR p90 ≈ 2349 px vs PDF@4x ≈ 2700 px) puts the two
rasters at ~1.15× of each other, and 147/1.15 ≈ 128 matches the PDF pitch.
Every ratio used below is measured **within** one scale, so the mapping is
scale-invariant.

**Mapping.** `unitsPerEm = 1000` at 1 em = 1 body = 147 ICDAR px ⇒
`upm = px × 1000/147`.

## Frozen values (unitsPerEm 1000)

| metric | upm | source (ratio → px @ ICDAR scale) |
|---|---|---|
| unitsPerEm | 1000 | 1 em = 1 body = line pitch 147 px |
| xHeight | 286 | corpus median 42 px (0.2857 em) |
| ascender (minuscule, `com.grecsduroi.ascenderMinuscule`) | 432 | p50 tall-foot 1.512× xh |
| ascender zone p90 (`ascenderZoneP90`) | 565 | p90 1.976× xh (tallest δ/λ class) |
| descender typical (`descenderTypical`) | 85 | p50 0.297× xh (ρ/υ) |
| descender deep p90 (`descenderDeepP90`) | 211 | p90 0.738× xh (π/φ/ζ) |
| mark bottom (`markBottom`) | 446 | p50 1.561× xh — P4 `top` anchor floor |
| mark top p90 (`markTopP90`) | 687 | p90 2.405× xh — P4 stack ceiling |
| sidebearing median (`sidebearingMedian`) | 41 per side | word-space p50 0.2857× xh ÷ 2 |
| winAscent / hheaAscender | 900 | ≥ markTopP90 + headroom |
| winDescent / hheaDescender | −250 | ≥ descenderDeepP90 + tailroom |
| typoLineGap / hheaLineGap | 0 | CSS controls page layout (P6a owns measure/pitch) |

## Rules for later cards

- **Draw at this em.** Outline bbox of minuscule masters between
  −211 (deep p90) and +565 (zone p90) unless the exemplars prove deeper
  (record any exception in the letter's `qa-evidence/revival/<gname>/`).
- **Advance widths**: glyph ink width + 2 × sidebearing from the exemplar
  median scaled to the same x-height (specimen harness does the alignment);
  deviations must be justified by the overlay tile, not taste.
- **Do not** import Gazis/GFS vertical metrics. **Do not** re-measure the
  corpus; if a P6a overlay forces a global rescale, that is a charter
  escalation (the scan, not yesterday's render, is the reference).
