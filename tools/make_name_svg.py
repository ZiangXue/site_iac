#!/usr/bin/env python3
"""
Generate resources/sites/personal/name.svg: the word set in Helvetica,
converted to outlines (no font needed in the browser), laid out as one
continuous strip and wrapped by a fixed column width, Wim Crouwel style:
a letter cut by the right edge of one row continues at the left edge of
the next row.

Also writes the row geometry into index.html (between the
`name-svg:begin` / `name-svg:end` markers) so the links can share the
name's row grid.

Usage (needs fontTools: `pip install fonttools`):

    python3 tools/make_name_svg.py --tight --rows 1      # one line, letters touching
    python3 tools/make_name_svg.py --tight --rows 4 --lead 0.12 --tail 0.12 --gap 0   # 4 stacked rows, all touching
    python3 tools/make_name_svg.py                       # wrapped, 3 rows
    python3 tools/make_name_svg.py --lead 0.45 --tail 0.15
    python3 tools/make_name_svg.py --font /System/Library/Fonts/HelveticaNeue.ttc --index 1
"""

import argparse
import math
import re
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTCollection, TTFont

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "resources" / "sites" / "personal"


def load_font(path, index):
    if str(path).lower().endswith((".ttc", ".otc")):
        return TTCollection(path).fonts[index]
    return TTFont(path)


def kern_value(font, left, right):
    """Pair kerning from the legacy 'kern' table, if the font has one."""
    if "kern" not in font:
        return 0
    for table in font["kern"].kernTables:
        v = table.kernTable.get((left, right))
        if v is not None:
            return v
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--word", default="ZIANGXUE")
    ap.add_argument("--font", default="/System/Library/Fonts/Helvetica.ttc")
    ap.add_argument("--index", type=int, default=1, help="face in a .ttc (Helvetica.ttc: 1 = Bold)")
    ap.add_argument("--rows", type=int, default=3, help="rows the word wraps into; 1 = a single line cropped to the ink, index.html untouched")
    ap.add_argument("--lead", type=float, default=0.35, help="blank before row 1, fraction of column")
    ap.add_argument("--tail", type=float, default=0.2, help="blank after last row, fraction of column")
    ap.add_argument("--gap", type=float, default=0.05, help="gap between rows, fraction of cap height")
    ap.add_argument("--tracking", type=float, default=-0.04, help="letter spacing, in em")
    ap.add_argument("--no-kern", action="store_true", help="ignore the font's pair kerning")
    ap.add_argument("--tight", action="store_true",
                    help="no space between letters: each outline starts where the previous one ends "
                         "(ignores tracking, kerning and side bearings)")
    ap.add_argument("--fill", default="#f7f7f5")
    ap.add_argument("--out", default=str(SITE / "name.svg"))
    ap.add_argument("--html", default=str(SITE / "index.html"))
    a = ap.parse_args()

    font = load_font(a.font, a.index)
    upm = font["head"].unitsPerEm
    cmap = font.getBestCmap()
    gs = font.getGlyphSet()
    hmtx = font["hmtx"]
    glyf = font["glyf"] if "glyf" in font else None

    names = [cmap[ord(ch)] for ch in a.word]
    track = a.tracking * upm

    # --- one continuous strip, baseline at y=0, ink starting at x=0 ---
    pen = SVGPathPen(gs)
    x = 0.0
    ink_left = ink_right = None
    cap = font["OS/2"].sCapHeight if getattr(font["OS/2"], "sCapHeight", 0) else None
    y_min, y_max = 0, 0

    for i, g in enumerate(names):
        if a.tight:
            # overlap by 0.4% of an em so no anti-aliasing hairline shows at the joins
            x = (ink_right - 0.004 * upm if i else 0) - glyf[g].xMin
        elif i:
            x += track
            if not a.no_kern:
                x += kern_value(font, names[i - 1], g)
        gs[g].draw(TransformPen(pen, (1, 0, 0, 1, x, 0)))
        if glyf is not None:
            gl = glyf[g]
            if gl.numberOfContours:
                xmin, xmax = x + gl.xMin, x + gl.xMax
                ink_left = xmin if ink_left is None else min(ink_left, xmin)
                ink_right = xmax if ink_right is None else max(ink_right, xmax)
                y_min, y_max = min(y_min, gl.yMin), max(y_max, gl.yMax)
        x += hmtx[g][0]

    if ink_left is None:
        ink_left, ink_right = 0, x
    if not cap:
        cap = y_max

    strip_w = ink_right - ink_left

    # --- single line: crop to the ink, nothing to wrap ---
    if a.rows == 1:
        n = lambda v: f"{v:g}"
        Path(a.out).write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'viewBox="{n(ink_left)} {n(-y_max)} {n(strip_w)} {n(y_max - y_min)}" '
            f'role="img" aria-label="{a.word.lower()}">\n'
            f'<path fill="{a.fill}" transform="scale(1 -1)" d="{pen.getCommands()}"/>\n'
            "</svg>\n"
        )
        print(f"wrote {a.out}")
        print(f"  font: {font['name'].getDebugName(4)}   size: {n(strip_w)} x {n(y_max - y_min)}")
        return

    # --- wrap geometry ---
    usable = a.rows - a.lead - a.tail
    if usable <= a.rows - 1 or usable > a.rows:
        raise SystemExit(f"lead + tail must be in [0, 1); got {a.lead + a.tail:.2f}")
    col = strip_w / usable
    x0 = a.lead * col - ink_left
    if a.gap == 0:
        a.gap = -0.005                     # hair of overlap, so no anti-aliasing seam between rows
    pitch = cap * (1 + a.gap)
    over_top = max(0, y_max - cap)         # round letters overshoot cap height
    over_bot = max(0, -y_min)              # ...and the baseline
    height = a.rows * pitch - a.gap * cap + over_bot

    f = lambda v: f"{v:.1f}".rstrip("0").rstrip(".")

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'viewBox="0 0 {f(col)} {f(height)}" role="img" aria-label="{a.word.lower()}">',
        "<defs>",
        f'<path id="strip" d="{pen.getCommands()}"/>',
    ]
    for r in range(a.rows):
        top = r * pitch
        parts.append(
            f'<clipPath id="r{r}"><rect x="0" y="{f(top - over_top)}" '
            f'width="{f(col)}" height="{f(cap + over_top + over_bot)}"/></clipPath>'
        )
    parts.append("</defs>")
    parts.append(f'<g fill="{a.fill}">')
    for r in range(a.rows):
        baseline = r * pitch + cap
        parts.append(
            f'<g clip-path="url(#r{r})"><use href="#strip" xlink:href="#strip" '
            f'transform="translate({f(x0 - r * col)} {f(baseline)}) scale(1 -1)"/></g>'
        )
    parts.append("</g></svg>\n")

    Path(a.out).write_text("\n".join(parts))

    # --- write row geometry into index.html ---
    row_ratio = cap / col
    gap_ratio = a.gap * cap / col
    h_ratio = height / col
    block = (
        "/* name-svg:begin (written by tools/make_name_svg.py) */\n"
        f"      --name-row: {row_ratio:.5f};   /* row height / column width */\n"
        f"      --name-gap: {gap_ratio:.5f};   /* row gap / column width */\n"
        f"      --name-h: {h_ratio:.5f};     /* svg height / column width */\n"
        "      /* name-svg:end */"
    )
    html = Path(a.html)
    if html.exists():
        src = html.read_text()
        new, n = re.subn(r"/\* name-svg:begin.*?name-svg:end \*/", block, src, flags=re.S)
        if n:
            html.write_text(new)
        else:
            print("! markers not found in index.html; add these to :root yourself:\n" + block)

    print(f"wrote {a.out}")
    print(f"  font: {font['name'].getDebugName(4)}   rows: {a.rows}   lead: {a.lead}   tail: {a.tail}")
    print(f"  row/col = {row_ratio:.4f}   height/col = {h_ratio:.4f}")


if __name__ == "__main__":
    main()
