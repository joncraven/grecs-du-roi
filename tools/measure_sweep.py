#!/usr/bin/env python3
"""P6a measure sweep (t_59485887).

Loads src/estienne-john1-lab.html in Chromium (1 CSS px == 1 scan px) and
sweeps the URL-param CSS knobs (?fs ?w ?lh ?init) to find the layout that
breaks the John 1 lab text into the SAME number of visual body lines as the
scan segmentation ground truth, at the scan's measured pitch.

Line detection is the exact DOM pass tools/halfline_check.py uses (Range
client rects of .vtext). Scan ground truth is recomputed here from
qa-evidence/estienne-scan.jpg by the corrected segmentation (see
tools/halfline_check.py scan_lines(); do not tune to the legacy 21).

Writes the winning grid row + the scan ground truth to a JSON report.

Usage: python3 tools/measure_sweep.py [--out qa-evidence/revival/measure/sweep.json]
"""
import argparse
import glob
import json
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from playwright.sync_api import sync_playwright

base = str(Path(__file__).resolve().parent.parent)
cache = os.path.expanduser("~/Library/Caches/ms-playwright")
chromium = sorted(glob.glob(cache + "/chromium-*/chrome-mac-arm64/*.app/Contents/MacOS/Google Chrome for Testing")) \
    or sorted(glob.glob("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"))

JS_LINES = """() => {
  // global visual-line extraction: merge client rects of ALL text nodes by
  // top (continuous flow => verse boundaries cross line boundaries).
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
    if (!cur) lines.push({top: c.top, bottom: c.bottom, left: c.left, right: c.right});
    else { cur.left = Math.min(cur.left, c.left); cur.right = Math.max(cur.right, c.right); }
  }
  return lines;
}"""


def scan_truth(path=base + "/qa-evidence/estienne-scan.jpg"):
    """Same corrected 'peaks' segmentation as tools/halfline_check.py."""
    im = Image.open(path).convert("L")
    a = np.array(im).astype(float); H, W = a.shape
    bg = np.array(im.filter(ImageFilter.GaussianBlur(25))).astype(float)
    ink = (bg - a) > 16
    x0, x1 = 53, 564  # measured main column x59..558 plus 6px slop
    prof = ink[:, x0:x1].sum(axis=1) / (x1 - x0)
    body0, body1 = 320, 1240
    seg = prof[body0:body1]
    b = seg - seg.mean()
    ac = np.correlate(b, b, "full")[len(b) - 1:]
    ac /= ac[0]
    loc = [(lag, ac[lag]) for lag in range(15, 60) if ac[lag] > ac[lag - 1] and ac[lag] >= ac[lag + 1]]
    pitch = float(max(loc, key=lambda t: t[1])[0])
    thr = np.percentile(seg, 35)
    w = int(pitch // 3)
    peaks = []
    for i in range(w + 2, len(seg) - w - 2):
        if seg[i] >= thr and seg[i] == max(seg[i - w:i + w + 1]):
            if not peaks or i - peaks[-1] >= pitch * 0.75:
                peaks.append(i)
            elif seg[i] > seg[peaks[-1]]:
                peaks[-1] = i
    ys = [float(p + body0) for p in peaks]
    return ys, float(np.median(np.diff(ys)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=base + "/qa-evidence/revival/measure/sweep.json")
    args = ap.parse_args()

    ys, pitch = scan_truth()
    target_lines = len(ys)
    print(f"scan ground truth: {target_lines} body lines, pitch {pitch:.1f}px")

    results = []
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=chromium[-1])
        pg = b.new_page(viewport={"width": 812, "height": 1276})
        for fs in [26.0, 27.0, 28.0, 28.5, 29.0, 30.0, 31.0]:
            for init in ["3.4", "4.6"]:
                lh = pitch / fs
                url = (f"file://{base}/src/estienne-john1-lab.html"
                       f"?fs={fs}&w=499&lh={round(lh, 4)}&init={init}")
                pg.goto(url)
                pg.wait_for_timeout(350)
                lines = pg.evaluate(JS_LINES)
                tops = sorted(l["top"] for l in lines)
                rendered_pitch = ((tops[-1] - tops[0]) / (len(tops) - 1)) if len(tops) > 1 else 0
                # line-fill score: how fully each line spans the measure.
                # A folio's justified body fills ~98% of the measure on all but
                # each paragraph/last line; count lines reaching >=90% of width.
                full = sum(1 for l in lines if (l["right"] - l["left"]) >= 0.9 * 499)
                results.append({"fs": fs, "init": init, "lh": round(lh, 4),
                                "lines": len(lines),
                                "full_lines": full,
                                "render_pitch": round(rendered_pitch, 2)})
                print(f"  fs={fs:5} init={init:4} lh={round(lh,4)} -> lines={len(lines):3} "
                      f"full={full:3} pitch={rendered_pitch:6.2f}")
        b.close()

    hits = [r for r in results if r["lines"] == target_lines]
    win = max(hits, key=lambda r: r["full_lines"]) if hits else None
    report = {"scan_lines": target_lines, "scan_pitch": pitch,
              "scan_first_y": ys[0], "scan_last_y": ys[-1],
              "grid": results, "winner": win}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    json.dump(report, open(args.out, "w"), indent=1)
    print("winner:", json.dumps(win))
    print("wrote", args.out)


if __name__ == "__main__":
    main()
