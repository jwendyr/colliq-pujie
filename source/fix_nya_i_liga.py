#!/usr/bin/env python3
"""Colliq Pujié 1.002: nya + i ligates to the 1.000 nya glyph (baked-in i-dot).

1.001 removed the leftover i-dot that had been traced into uni1A0E, so
nya + U+1A17 started using the generic heavy uni1A17 mark. Wendy wants
nya+i to look like the old nya (thin baked-in dot, no separate mark).
Plain nya and nya with other vowels stay on the 1.001 dot-free glyph.

This script starts from the 1.001 TTF/OTF, copies uni1A0E from the 1.000
fonts as the unencoded ligature uni1A0E.i, adds a GSUB ccmp ligature
(uni1A0E + uni1A17 -> uni1A0E.i), and gives the ligature the 1.000 top
mark anchor (above the baked-in dot) plus the unchanged bottom anchor.
"""
from __future__ import annotations

import shutil
import sys
from copy import deepcopy
from pathlib import Path

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables
from fontTools.ttLib.woff2 import compress as woff2_compress

NEW_VERSION = "1.002"
NEW_VERSION_DOT = 1.002
LIGA = "uni1A0E.i"
NYA = "uni1A0E"
I_MARK = "uni1A17"

FEA = """
languagesystem DFLT dflt;
languagesystem bugi dflt;

feature ccmp {
  sub uni1A0E uni1A17 by uni1A0E.i;
} ccmp;
"""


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
        top = tt["CFF "].cff.topDictIndex[0]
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


def _append_glyph_name(tt, name):
    order = list(tt.getGlyphOrder())
    if name not in order:
        order.append(name)
        tt.setGlyphOrder(order)
    glyf = tt.get("glyf")
    if glyf is not None and hasattr(glyf, "glyphOrder"):
        if name not in glyf.glyphOrder:
            glyf.glyphOrder.append(name)
    if "maxp" in tt:
        tt["maxp"].numGlyphs = len(order)


def add_liga_glyph_ttf(dst, src):
    dst["glyf"][LIGA] = deepcopy(src["glyf"][NYA])
    dst["hmtx"][LIGA] = src["hmtx"][NYA]
    _append_glyph_name(dst, LIGA)


def add_liga_glyph_otf(dst, src):
    src_top = src["CFF "].cff.topDictIndex[0]
    dst_top = dst["CFF "].cff.topDictIndex[0]
    src_cs = src_top.CharStrings[NYA]
    src_cs.decompile()
    # No local/global subrs in this family, so a deep copy of the T2
    # charstring is a faithful outline of 1.000 nya.
    # CharStrings is indexed: append to the index, then map the name.
    cs = dst_top.CharStrings
    cs.charStringsIndex.append(deepcopy(src_cs))
    cs.charStrings[LIGA] = len(cs.charStringsIndex) - 1
    if LIGA not in dst_top.charset:
        dst_top.charset.append(LIGA)
    dst["hmtx"][LIGA] = src["hmtx"][NYA]
    _append_glyph_name(dst, LIGA)


def nya_anchors(font_1000, font_1001):
    """Top anchor from 1.000 nya (above the baked-in dot); bottom from 1.001."""

    def anchors_of(font, name):
        st = font["GPOS"].table.LookupList.Lookup[0].SubTable[0]
        gi = list(st.BaseCoverage.glyphs).index(name)
        rec = st.BaseArray.BaseRecord[gi]
        return rec.BaseAnchor

    a0 = anchors_of(font_1000, NYA)
    a1 = anchors_of(font_1001, NYA)
    top = (a0[0].XCoordinate, a0[0].YCoordinate)  # (499, 774)
    bot = (a1[1].XCoordinate, a1[1].YCoordinate)  # (684, -185)
    return top, bot


def add_gpos_base(tt, top, bot):
    st = tt["GPOS"].table.LookupList.Lookup[0].SubTable[0]
    glyphs = list(st.BaseCoverage.glyphs)
    if LIGA in glyphs:
        return
    glyphs.append(LIGA)
    # Coverage must be sorted by glyph ID (fontTools warns otherwise).
    order = tt.getGlyphOrder()
    gid = {n: i for i, n in enumerate(order)}
    glyphs.sort(key=lambda n: gid[n])

    def make_anchor(x, y):
        a = otTables.Anchor()
        a.Format = 1
        a.XCoordinate = int(x)
        a.YCoordinate = int(y)
        return a

    rec = otTables.BaseRecord()
    rec.BaseAnchor = [make_anchor(*top), make_anchor(*bot)]

    # Rebuild coverage + array in the new glyph order
    old = {g: st.BaseArray.BaseRecord[i] for i, g in enumerate(st.BaseCoverage.glyphs)}
    old[LIGA] = rec
    cov = otTables.Coverage()
    cov.glyphs = glyphs
    st.BaseCoverage = cov
    arr = otTables.BaseArray()
    arr.BaseRecord = [old[g] for g in glyphs]
    arr.BaseCount = len(glyphs)
    st.BaseArray = arr


def add_gdef(tt):
    gdef = tt["GDEF"].table
    # Class 2 = ligature. HarfBuzz still applies mark-to-base because
    # the glyph is in BaseCoverage.
    gdef.GlyphClassDef.classDefs[LIGA] = 2


def add_gsub(tt):
    """Compile only the ccmp ligature.

    feaLib replaces layout tables when it compiles a feature file, so we
    keep the existing GPOS and GDEF (already patched) and put them back.
    """
    gpos = tt["GPOS"] if "GPOS" in tt else None
    gdef = tt["GDEF"] if "GDEF" in tt else None
    if "GSUB" in tt:
        del tt["GSUB"]
    addOpenTypeFeaturesFromString(tt, FEA)
    if gpos is not None:
        tt["GPOS"] = gpos
    if gdef is not None:
        tt["GDEF"] = gdef


def patch_clean(dst_path, src_path, is_otf=False):
    dst = TTFont(str(dst_path))
    src = TTFont(str(src_path))
    if is_otf:
        add_liga_glyph_otf(dst, src)
    else:
        add_liga_glyph_ttf(dst, src)
    top, bot = nya_anchors(src, dst)
    add_gpos_base(dst, top, bot)
    add_gdef(dst)
    add_gsub(dst)
    bump_version(dst)
    if not is_otf:
        recalc_head_bounds_ttf(dst)
    src.close()
    return dst, top, bot


def main():
    src_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "/workspace/font-releases/stage/ColliqPujie-1.000")
    in_dir = Path(sys.argv[2] if len(sys.argv) > 2 else "/workspace/colliq-pujie/fonts")
    out_dir = Path(sys.argv[3] if len(sys.argv) > 3 else "/workspace/ilagaligo-colliq-fix/fonts-1.002")
    out_dir.mkdir(parents=True, exist_ok=True)

    ttf_in = in_dir / "ColliqPujie-Regular.ttf"
    otf_in = in_dir / "ColliqPujie-Regular.otf"
    ttf_src = src_dir / "ColliqPujie-Regular.ttf"
    otf_src = src_dir / "ColliqPujie-Regular.otf"

    # Work on copies so a failed run cannot dirty the 1.001 originals
    ttf_out = out_dir / "ColliqPujie-Regular.ttf"
    otf_out = out_dir / "ColliqPujie-Regular.otf"
    woff_out = out_dir / "ColliqPujie-Regular.woff2"
    shutil.copy2(ttf_in, ttf_out)
    shutil.copy2(otf_in, otf_out)

    tt, top, bot = patch_clean(ttf_out, ttf_src, is_otf=False)
    print(f"TTF ligature {LIGA}: hmtx={tt['hmtx'][LIGA]} "
          f"contours={tt['glyf'][LIGA].numberOfContours} "
          f"bounds=({tt['glyf'][LIGA].xMin},{tt['glyf'][LIGA].yMin},"
          f"{tt['glyf'][LIGA].xMax},{tt['glyf'][LIGA].yMax})")
    print(f"  GPOS top {top} bottom {bot}")
    tt.save(str(ttf_out))
    tt.close()
    woff2_compress(str(ttf_out), str(woff_out))

    ot, top2, bot2 = patch_clean(otf_out, otf_src, is_otf=True)
    print(f"OTF ligature {LIGA}: hmtx={ot['hmtx'][LIGA]} GPOS top {top2} bottom {bot2}")
    ot.save(str(otf_out))
    ot.close()

    print(f"Wrote {ttf_out} {ttf_out.stat().st_size}")
    print(f"Wrote {otf_out} {otf_out.stat().st_size}")
    print(f"Wrote {woff_out} {woff_out.stat().st_size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
