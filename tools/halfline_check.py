"""±½-line overlay check for t_8e2d4b30.

Method (programmatic equivalent of the estienne-compare.html visual test):
1. Load estienne-john1.html, capture every body-text visual line rect (DOM
   Range client rects) in CSS px, plus the folio box.
2. Segment the scan's body lines by ink profile (scan px).
3. Fit a linear map render-CSS-px -> scan-px anchored on the scan sheet height
   the overlay harness uses (render scaled to scan width), then compute the
   vertical residual of each render line vs the nearest scan line and vs the
   scan's line-index interpolation; report worst |residual| against ½ of the
   scan's mean line pitch.

P6a (t_59485887) additions, defaults preserve the original flagship run:
  --page PATH   render another page (e.g. src/estienne-john1-lab.html)
  --out PATH    write the JSON report somewhere other than the tracked file
  --legacy-seg  keep the original (over-merged) scan segmentation

P6b (t_a0cc572f) touched the defaults ON PURPOSE (as P6a's docstring
announced): the flagship is now continuous prose (scan-faithful), so the
correct flagship extraction is --continuous + --seg peaks (the corrected
27-line ground truth). --legacy-seg and --verse (per-verse rect merge, the
pre-P6b flagship mode) keep the historical runs reproducible.
"""
import argparse, glob, os, json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("--page", default=None, help="html to render (default: flagship)")
ap.add_argument("--out", default=None, help="json report path (default: tracked)")
ap.add_argument("--seg", choices=("legacy", "peaks"), default="peaks",
                help="scan segmentation; 'peaks' is the corrected P6a method "
                     "(scan truth = 27 body lines), 'legacy' keeps the "
                     "over-merged 21-line numbers")
ap.add_argument("--continuous", action="store_true", default=True,
                help="extract render lines as continuous prose — the P6b "
                     "flagship layout and the lab page")
ap.add_argument("--verse", action="store_true",
                help="legacy flagship mode: per-verse rect merge (pre-P6b DOM)")
ARGS = ap.parse_args()

base = str(Path(__file__).resolve().parent.parent)
cache = os.path.expanduser("~/Library/Caches/ms-playwright")
chromium = sorted(glob.glob(cache + "/chromium-*/chrome-mac-arm64/*.app/Contents/MacOS/Google Chrome for Testing")) \
    or sorted(glob.glob("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"))

JS = """() => {
  const out = [];
  document.querySelectorAll('#textblock .vtext').forEach(v => {
    const rng = document.createRange(); rng.selectNodeContents(v);
    let cur = null;
    for (const r of rng.getClientRects()) {
      if (!cur || Math.abs(r.top - cur.top) > 4) { cur = {top:r.top, bottom:r.bottom, left:r.left, right:r.right, v: v.parentElement.dataset.verse}; out.push(cur); }
      else { cur.left=Math.min(cur.left,r.left); cur.right=Math.max(cur.right,r.right); }
    }
  });
  const f = document.querySelector('.folio').getBoundingClientRect();
  return {folio:{top:f.top,left:f.top,width:f.width}, lines: out};
}"""

# Continuous-flow variant (P6a lab): the folio body is ONE prose block — verse
# boundaries cross line boundaries — so verse-scoped rect merging (legacy JS
# above) miscounts. Merge client rects of every text node globally by top.
JS_CONTINUOUS = """() => {
  const tb = document.querySelector('#textblock');
  const walker = document.createTreeWalker(tb, NodeFilter.SHOW_TEXT);
  const rects = [];
  let n;
  while ((n = walker.nextNode())) {
    if (!n.textContent.trim()) continue;
    if (n.parentElement.closest('.initial, .vnum, .marginal, .endmark')) continue;
    const r = document.createRange(); r.selectNodeContents(n);
    for (const c of r.getClientRects()) if (c.width > 0) rects.push(c);
  }
  rects.sort((a, b) => a.top - b.top || a.left - b.left);
  const lines = [];
  for (const c of rects) {
    let cur = lines.find(l => Math.abs(l.top - c.top) <= 4);
    if (!cur) lines.push({top: c.top, bottom: c.bottom, left: c.left, right: c.right, v: -1});
    else { cur.left = Math.min(cur.left, c.left); cur.right = Math.max(cur.right, c.right); }
  }
  const f = document.querySelector('.folio').getBoundingClientRect();
  return {folio:{top:f.top,left:f.top,width:f.width}, lines: lines};
}"""

page = ARGS.page or base + "/src/estienne-john1.html"
viewport = {"width": 1000, "height": 900} if ARGS.verse \
    else {"width": 812, "height": 1276}  # continuous: scan sheet scale

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chromium[-1])
    pg = b.new_page(viewport=viewport)
    url = "file://" + (page if page.startswith("/") else base + "/" + page)
    pg.goto(url)
    pg.wait_for_timeout(700)
    data = pg.evaluate(JS if ARGS.verse else JS_CONTINUOUS)
    b.close()

lines = data["lines"]
print("render visual lines:", len(lines))


def scan_segment(path):
    """Scan body-line segmentation.

    legacy: threshold 0.16 run-gap grouping with the first two tall groups
      dropped as 'title' — this OVER-MERGES near the top of the column (the
      big initial + dense type make ink continuous across 2-3 pitches) and
      the two dropped 'title' groups were actually body lines 1-4, so the
      flagship gate has been quoting scan_lines=21 for a 27-line column.
    peaks: autocorrelation pitch + peak-pick at min-distance 0.75*pitch
      (verified 2026-12-17 t_59485887: autocorr lag 30 r=0.88; comb-fit
      phase 16; 27 peaks all carrying text, see docs/measure-study.md).
    """
    im = Image.open(path).convert("L")
    a = np.array(im).astype(float); H, W = a.shape
    bg = np.array(im.filter(ImageFilter.GaussianBlur(25))).astype(float)
    ink = (bg - a) > 16
    # main text column: 11-68% of sheet width (measured earlier in run)
    x0, x1 = int(W * 0.11), int(W * 0.68)
    prof = ink[:, x0:x1].sum(axis=1) / (x1 - x0)
    if ARGS.seg == "legacy":
        groups, cur = [], None
        for y in range(300, H - 30):
            if prof[y] > 0.16:
                if cur is None: cur = [y, y]
                else: cur[1] = y
            elif cur:
                if y - cur[1] > 6:
                    if cur[1] - cur[0] > 8: groups.append(((cur[0]+cur[1])/2, cur[0], cur[1]))
                    cur = None
        # drop the 2 title lines: they are the first two groups with the largest height
        groups_h = [g for g in groups if g[2]-g[1] > 7]
        title = groups_h[:2]
        ys = [g[0] for g in groups_h[2:]]
        pitch = (ys[-1]-ys[0])/(len(ys)-1)
        return ys, pitch, W, H, x0, x1
    x0, x1 = 53, 564  # measured main column x59..558 plus 6px slop
    prof = ink[:, x0:x1].sum(axis=1) / (x1 - x0)
    body0, body1 = 320, 1240
    seg = prof[body0:body1]
    bb = seg - seg.mean()
    ac = np.correlate(bb, bb, "full")[len(bb)-1:]
    ac /= ac[0]
    loc = [(lag, ac[lag]) for lag in range(15, 60)
           if ac[lag] > ac[lag-1] and ac[lag] >= ac[lag+1]]
    pitch = float(max(loc, key=lambda t: t[1])[0])
    thr = np.percentile(seg, 35)
    w = int(pitch // 3)
    peaks = []
    for i in range(w + 2, len(seg) - w - 2):
        if seg[i] >= thr and seg[i] == max(seg[i-w:i+w+1]):
            if not peaks or i - peaks[-1] >= pitch * 0.75:
                peaks.append(i)
            elif seg[i] > seg[peaks[-1]]:
                peaks[-1] = i
    ys = [float(p + body0) for p in peaks]
    pitch = float(np.median(np.diff(ys)))
    # comb refinement: raw ink peaks jitter +-7px around the true line centres
    # (accents/x-height bias) and the peak-pick can skip one line whose ink
    # valley sits between peaks. Fit a global comb phase+k*pitch maximising ink
    # coverage — standard ruling detection, removes the jitter and the skip.
    span0, span1 = min(ys), max(ys)
    n = int(round((span1 - span0) / pitch)) + 1
    best = None
    for phase10 in range(0, int(pitch * 10)):
        ph = phase10 / 10.0
        base_y = span0 - 10 + ((ph - (span0 - 10)) % pitch)
        cys = [base_y + i * pitch for i in range(n)]
        cys = [y for y in cys if body0 <= y < body1]
        if len(cys) != n:
            continue
        score = sum(prof[int(round(y))] for y in cys)
        if best is None or score > best[0]:
            best = (score, cys)
    if best is not None:
        ys = best[1]
    return ys, pitch, W, H, x0, x1


scan_lines, pitch, W, H, x0, x1 = scan_segment(base + "/qa-evidence/estienne-scan.jpg")
print(f"scan sheet {W}x{H}, column x {x0}-{x1}, body lines {len(scan_lines)}, pitch {pitch:.1f} (seg={ARGS.seg})")

# Map render line CENTRES (not box tops) — scan segmentation yields ink-band
# centres, and box tops sit half a leading above them. Anchoring tops to
# centres makes the endpoint fit k<1 and injects an arch artifact.
r_c = [0.5 * (l["top"] + l["bottom"]) for l in lines]
r_top, r_bot = min(r_c), max(r_c)
s_top, s_bot = scan_lines[0], scan_lines[-1]
k = (s_bot - s_top) / (r_bot - r_top)
mapped = [s_top + (c - r_top) * k for c in r_c]
resid = []
for i, m in enumerate(mapped):
    nearest = min(scan_lines, key=lambda s: abs(s-m))
    label = int(lines[i]["v"]) if str(lines[i].get("v", -1)) not in ("-1",) else i + 1
    resid.append((label, m, nearest, m - nearest, abs(m-nearest)))
worst = max(r[4] for r in resid)
print("line  mappedY  nearestScanY  resid  (scan px)")
for v, m, n, d, ad in resid:
    print(f"{v:>4}  {m:7.1f}  {n:7.1f}  {d:+6.1f}")
verdict = "PASS" if worst <= pitch/2 and len(lines) == len(scan_lines) else "FAIL"
print(f"worst |resid| = {worst:.1f} px; 1/2 line = {pitch/2:.1f} px -> "
      + ("PASS" if worst <= pitch/2 else "FAIL")
      + ("" if len(lines) == len(scan_lines) else " (line-count mismatch)"))
out = ARGS.out or base + "/qa-evidence/overlay-halfline.json"
report = {"worst_px": worst, "half_line_px": pitch/2,
          "render_lines": len(lines), "scan_lines": len(scan_lines),
          "verdict": verdict}
if ARGS.page or ARGS.out or ARGS.seg != "legacy" or ARGS.continuous:
    report["page"] = page
    report["seg"] = ARGS.seg
    report["continuous"] = bool(ARGS.continuous)
json.dump(report, open(out, "w"))
print("wrote", out)
