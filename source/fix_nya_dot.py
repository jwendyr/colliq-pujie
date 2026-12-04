#!/usr/bin/env python3
"""Surgically remove the stray i-dot baked into Colliq Pujié U+1A0E (nya).

Cause: the v11b source pick is nya+i (nya__1A0E-1A17__50_19_002.png). The font
build used keep_all_crop, so the i mark was traced as contour 2 of uni1A0E
(y 516..701), sitting 142 units above the body (yMax 374). GPOS top anchor
was measured from that leftover mark (y=774).

This script edits only uni1A0E in an existing TTF/OTF:
  - drops the isolated contour whose entire y-range sits above the body
  - keeps hmtx (advance 999, lsb 48) and every other glyph
  - lowers the GPOS top mark anchor by the same gap that used to sit above
    the stray ink (774 - 701 = 73 → new top y = 374 + 73 = 447)
  - bumps the name table / head revision to 1.001
  - writes TTF, OTF and WOFF2
"""
from __future__ import annotations

import shutil
import sys
from array import array
from pathlib import Path

sys.path.insert(0, "/workspace/fontlibs")

from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
from fontTools.ttLib.woff2 import compress as woff2_compress

NEW_VERSION = "1.001"
NEW_VERSION_DOT = 1.001
GLYPH = "uni1A0E"
GAP_ABOVE_STRAY = None  # computed from current font: top_anchor_y - stray_ymax


def contour_ranges_ttf(g):
    ends = list(g.endPtsOfContours)
    pts = list(g.coordinates)
    start = 0
    out = []
    for i, end in enumerate(ends):
        cpts = pts[start : end + 1]
        xs = [p[0] for p in cpts]
        ys = [p[1] for p in cpts]
        out.append(
            {
                "i": i,
                "start": start,
                "end": end,
                "xmin": min(xs),
                "xmax": max(xs),
                "ymin": min(ys),
                "ymax": max(ys),
                "n": len(cpts),
            }
        )
        start = end + 1
    return out


def drop_stray_ttf(g, glyf_table):
    ranges = contour_ranges_ttf(g)
    # body = largest contour by bounding-box area
    body = max(ranges, key=lambda c: (c["xmax"] - c["xmin"]) * (c["ymax"] - c["ymin"]))
    drop = [c for c in ranges if c["ymin"] > body["ymax"] + 40]
    if not drop:
        raise SystemExit(f"TTF {GLYPH}: no stray-above contour found")
    keep_idx = {c["i"] for c in ranges if c not in drop}
    coords = list(g.coordinates)
    flags = list(g.flags)
    new_coords, new_flags, new_ends = [], [], []
    start = 0
    dropped = []
    for c in ranges:
        if c["i"] in keep_idx:
            new_coords.extend(coords[c["start"] : c["end"] + 1])
            new_flags.extend(flags[c["start"] : c["end"] + 1])
            new_ends.append(len(new_coords) - 1)
        else:
            dropped.append(c)
        start = c["end"] + 1
    g.coordinates = GlyphCoordinates(new_coords)
    # flags may be an array of flags; keep same type if possible
    try:
        g.flags = array("B", new_flags)
    except Exception:
        g.flags = new_flags
    g.endPtsOfContours = new_ends
    g.numberOfContours = len(new_ends)
    # Keep the existing empty ttProgram.Program(); do not replace it with a list.
    g.recalcBounds(glyf_table)
    return body, dropped, ranges


def split_recording(recording):
    contours, cur = [], []
    for op, args in recording:
        if op == "moveTo" and cur:
            contours.append(cur)
            cur = []
        cur.append((op, args))
    if cur:
        contours.append(cur)
    return contours


def contour_ys(c):
    ys, xs = [], []
    for op, args in c:
        for pt in args:
            if isinstance(pt, (tuple, list)) and len(pt) >= 2:
                xs.append(pt[0])
                ys.append(pt[1])
    return min(xs), max(xs), min(ys), max(ys)


def drop_stray_cff(tt):
    gs = tt.getGlyphSet()
    rec = RecordingPen()
    gs[GLYPH].draw(rec)
    contours = split_recording(rec.value)
    stats = [(i, *contour_ys(c)) for i, c in enumerate(contours)]
    body = max(stats, key=lambda s: (s[2] - s[1]) * (s[4] - s[3]))
    dropped, kept = [], []
    for i, c in enumerate(contours):
        xmin, xmax, ymin, ymax = contour_ys(c)
        if ymin > body[4] + 40:
            dropped.append((i, xmin, xmax, ymin, ymax))
        else:
            kept.append(c)
    if not dropped:
        raise SystemExit(f"OTF {GLYPH}: no stray-above contour found")
    adv, lsb = tt["hmtx"][GLYPH]
    cff = tt["CFF "].cff
    top = cff.topDictIndex[0]
    old_cs = top.CharStrings[GLYPH]
    pen = T2CharStringPen(adv, None)
    for c in kept:
        for op, args in c:
            getattr(pen, op)(*args)
    cs = pen.getCharString(private=getattr(old_cs, "private", None),
                           globalSubrs=getattr(old_cs, "globalSubrs", None))
    top.CharStrings[GLYPH] = cs
    # FontBBox is font-wide; leave it (other glyphs are taller than the old nya)
    return body, dropped, stats


def gpos_top_bottom(tt, name):
    gpos = tt["GPOS"].table
    st = gpos.LookupList.Lookup[0].SubTable[0]
    names = st.BaseCoverage.glyphs
    i = names.index(name)
    rec = st.BaseArray.BaseRecord[i]
    top, bot = rec.BaseAnchor[0], rec.BaseAnchor[1]
    return (top, bot)


def set_gpos_top_y(tt, name, new_y):
    top, bot = gpos_top_bottom(tt, name)
    top.YCoordinate = int(new_y)


def bump_version(tt):
    name = tt["name"]
    def set_both(nid, val):
        name.setName(val, nid, 3, 1, 0x409)
        try:
            name.setName(val, nid, 1, 0, 0)
        except Exception:
            pass
    set_both(3, f"{NEW_VERSION};Ppan;ColliqPujie-Regular")
    set_both(5, f"Version {NEW_VERSION}")
    tt["head"].fontRevision = NEW_VERSION_DOT
    if "CFF " in tt:
        cff = tt["CFF "].cff
        # version field if present
        top = cff.topDictIndex[0]
        if hasattr(top, "version"):
            try:
                top.version = NEW_VERSION
            except Exception:
                pass


def recalc_head_bounds_ttf(tt):
    glyf = tt["glyf"]
    xmin, ymin, xmax, ymax = 10**9, 10**9, -10**9, -10**9
    for n in tt.getGlyphOrder():
        g = glyf[n]
        if getattr(g, "numberOfContours", 0) > 0:
            xmin = min(xmin, g.xMin)
            ymin = min(ymin, g.yMin)
            xmax = max(xmax, g.xMax)
            ymax = max(ymax, g.yMax)
    tt["head"].xMin, tt["head"].yMin = xmin, ymin
    tt["head"].xMax, tt["head"].yMax = xmax, ymax


def verify_other_glyphs_unchanged(before, after, fmt):
    """fmt is 'ttf' or 'otf'."""
    diffs = []
    for n in before.getGlyphOrder():
        if n == GLYPH:
            continue
        if before["hmtx"][n] != after["hmtx"][n]:
            diffs.append(f"{n} hmtx {before['hmtx'][n]} -> {after['hmtx'][n]}")
        if fmt == "ttf":
            gb, ga = before["glyf"][n], after["glyf"][n]
            bc = list(getattr(gb, "coordinates", []) or [])
            ac = list(getattr(ga, "coordinates", []) or [])
            if bc != ac or getattr(gb, "numberOfContours", 0) != getattr(ga, "numberOfContours", 0):
                diffs.append(f"{n} outline changed")
        else:
            rec_b, rec_a = RecordingPen(), RecordingPen()
            before.getGlyphSet()[n].draw(rec_b)
            after.getGlyphSet()[n].draw(rec_a)
            if rec_b.value != rec_a.value:
                diffs.append(f"{n} CFF outline changed")
    # GPOS for other bases
    stb = before["GPOS"].table.LookupList.Lookup[0].SubTable[0]
    sta = after["GPOS"].table.LookupList.Lookup[0].SubTable[0]
    for gn, rb, ra in zip(stb.BaseCoverage.glyphs, stb.BaseArray.BaseRecord, sta.BaseArray.BaseRecord):
        if gn == GLYPH:
            continue
        for a1, a2 in zip(rb.BaseAnchor, ra.BaseAnchor):
            if (a1.XCoordinate, a1.YCoordinate) != (a2.XCoordinate, a2.YCoordinate):
                diffs.append(f"{gn} GPOS {a1.XCoordinate,a1.YCoordinate} -> {a2.XCoordinate,a2.YCoordinate}")
    return diffs


def patch_ttf(src: Path, dest: Path):
    before = TTFont(str(src))
    tt = TTFont(str(src))
    adv, lsb = tt["hmtx"][GLYPH]
    g = tt["glyf"][GLYPH]
    body, dropped, ranges = drop_stray_ttf(g, tt["glyf"])
    top, bot = gpos_top_bottom(tt, GLYPH)
    stray_ymax = max(c["ymax"] for c in dropped)
    gap = top.YCoordinate - stray_ymax
    new_top = body["ymax"] + gap
    print(f"TTF {src.name}: dropped {len(dropped)} contour(s) {dropped}")
    print(f"  body y=({body['ymin']}..{body['ymax']}) bounds now ({g.xMin},{g.yMin})-({g.xMax},{g.yMax})")
    print(f"  hmtx kept ({adv}, {lsb}); actual lsb now from xMin={g.xMin} (was 45, sidebearing table unchanged)")
    print(f"  GPOS top {top.XCoordinate},{top.YCoordinate} -> {top.XCoordinate},{new_top} (gap {gap} above new body)")
    print(f"  GPOS bottom kept {bot.XCoordinate},{bot.YCoordinate}")
    set_gpos_top_y(tt, GLYPH, new_top)
    # keep hmtx exactly
    tt["hmtx"][GLYPH] = (adv, lsb)
    bump_version(tt)
    recalc_head_bounds_ttf(tt)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tt.save(str(dest))
    after = TTFont(str(dest))
    diffs = verify_other_glyphs_unchanged(before, after, "ttf")
    if diffs:
        raise SystemExit("TTF other glyphs changed: " + "; ".join(diffs[:20]))
    # nya checks
    g2 = after["glyf"][GLYPH]
    assert g2.numberOfContours == 2, g2.numberOfContours
    assert after["hmtx"][GLYPH] == (adv, lsb)
    t2, b2 = gpos_top_bottom(after, GLYPH)
    assert t2.YCoordinate == int(new_top)
    assert b2.YCoordinate == bot.YCoordinate
    print(f"  saved {dest} ({dest.stat().st_size} bytes); other glyphs unchanged")
    before.close(); tt.close(); after.close()
    return dropped, new_top


def patch_otf(src: Path, dest: Path, expected_top_y):
    before = TTFont(str(src))
    tt = TTFont(str(src))
    adv, lsb = tt["hmtx"][GLYPH]
    body, dropped, stats = drop_stray_cff(tt)
    top, bot = gpos_top_bottom(tt, GLYPH)
    stray_ymax = max(d[4] for d in dropped)
    gap = top.YCoordinate - stray_ymax
    new_top = body[4] + gap
    print(f"OTF {src.name}: dropped {len(dropped)} contour(s) {dropped}")
    print(f"  body {body}; GPOS top {top.YCoordinate} -> {new_top} (gap {gap})")
    # Cubic vs quadratic rounding of the dropped contour can shift the gap by 1 unit.
    # Keep TTF and OTF GPOS identical (same 1.000 anchors, same new top).
    if int(new_top) != int(expected_top_y):
        print(f"  OTF computed top {new_top}; using TTF top {expected_top_y} so GPOS matches")
        new_top = expected_top_y
    set_gpos_top_y(tt, GLYPH, new_top)
    tt["hmtx"][GLYPH] = (adv, lsb)
    bump_version(tt)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tt.save(str(dest))
    after = TTFont(str(dest))
    diffs = verify_other_glyphs_unchanged(before, after, "otf")
    if diffs:
        raise SystemExit("OTF other glyphs changed: " + "; ".join(diffs[:20]))
    rec = RecordingPen()
    after.getGlyphSet()[GLYPH].draw(rec)
    n = len(split_recording(rec.value))
    assert n == 2, n
    assert after["hmtx"][GLYPH] == (adv, lsb)
    print(f"  saved {dest} ({dest.stat().st_size} bytes); other glyphs unchanged")
    before.close(); tt.close(); after.close()
    return dropped, new_top


def main():
    src_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "/workspace/colliq-pujie/fonts")
    out_dir = Path(sys.argv[2] if len(sys.argv) > 2 else "/workspace/ilagaligo-colliq-fix/fonts-1.001")
    ttf_src = src_dir / "ColliqPujie-Regular.ttf"
    otf_src = src_dir / "ColliqPujie-Regular.otf"
    ttf_out = out_dir / "ColliqPujie-Regular.ttf"
    otf_out = out_dir / "ColliqPujie-Regular.otf"
    woff_out = out_dir / "ColliqPujie-Regular.woff2"
    dropped, new_top = patch_ttf(ttf_src, ttf_out)
    patch_otf(otf_src, otf_out, new_top)
    woff2_compress(str(ttf_out), str(woff_out))
    print(f"WOFF2 {woff_out} ({woff_out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
