#!/usr/bin/env python3
"""Trace the approved v11b Lontara glyph set and build Colliq Pujié (OFL 1.1).

Outlines follow the approved rasters (no redesign). Marks get GPOS mark-to-base
anchors matching the v11b typographic placement. U+1A19 (é) and U+1A1A (o) are
spacing letters; HarfBuzz's bugi shaper reorders é before the base.
"""
from __future__ import annotations

import json, math, os, shutil, sys
from pathlib import Path

import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent  # repo root (fonts/, build/, OFL.txt)
REPO = Path(os.environ.get("BOOK_ILAGALIGO", "/tmp/bou-game/book-ilagaligo"))  # checkout of jwendyr/book-ilagaligo (scripts/font_specimen.py)
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, "/workspace/fontlibs")

from potrace import Bitmap
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import RecordingPen, RecordingPointPen
from fontTools.pens.pointPen import SegmentToPointPen
from fontTools.pens.areaPen import AreaPen
from fontTools.pens.reverseContourPen import ReverseContourPen
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.woff2 import compress as woff2_compress
import font_specimen as fs

UPM = 1000
T = fs.T  # 36 px x-height in the specimen
XHEIGHT = 390  # font units. 0.75x of the first 520 build: real-text width/char ~0.46em
                # (Sureq 0.45, Noto 0.48) and x-height near Noto at the same CSS font-size.
U = XHEIGHT / T  # units per specimen pixel
UPSAMPLE = 12
LSB_BASE = 0.10 * T * U  # side bearing for bases / pallawa
RSB_BASE = 0.10 * T * U
GAP = fs.OFF
FAMILY = "Colliq Pujie"
FAMILY_DISPLAY = "Colliq Pujié"
STYLE = "Regular"
PS = "ColliqPujie-Regular"
VERSION = "1.002"
VERSION_DOT = 1.002

UNI = {
    "ka": 0x1A00, "ga": 0x1A01, "nga": 0x1A02, "ngka": 0x1A03,
    "pa": 0x1A04, "ba": 0x1A05, "ma": 0x1A06, "mpa": 0x1A07,
    "ta": 0x1A08, "da": 0x1A09, "na": 0x1A0A, "nra": 0x1A0B,
    "ca": 0x1A0C, "ja": 0x1A0D, "nya": 0x1A0E, "nyca": 0x1A0F,
    "ya": 0x1A10, "ra": 0x1A11, "la": 0x1A12, "wa": 0x1A13,
    "sa": 0x1A14, "a": 0x1A15, "ha": 0x1A16,
    "i": 0x1A17, "u": 0x1A18, "eacute": 0x1A19, "o": 0x1A1A, "e": 0x1A1B,
    "pallawa": 0x1A1E,
}
BASE_KEYS = list(fs.LAT_ORDER)
MARK_KEYS = ["i", "u", "eacute", "o", "e"]
SPACING_MARKS = {"eacute", "o"}  # not GPOS marks; HB reorders é
ZERO_MARKS = {"i", "u", "e"}

COPYRIGHT = (
    'Copyright (c) 2026 Johannes Wendy Rostandy / Peterpan Corp, '
    'with Reserved Font Name "Colliq Pujie". '
    "Modeled on the hand of Retna Kencana Colliq Pujié Arung Pancana Toa "
    "in Leiden University Libraries manuscript NBG-Boeg 188."
)
LICENSE = (
    "This Font Software is licensed under the SIL Open Font License, Version 1.1. "
    "This license is available with a FAQ at: https://openfontlicense.org"
)
DESCRIPTION = (
    "A Buginese (Lontara) typeface traced from Wendy Rostandy's approved handwritten "
    "picks of the I La Galigo manuscript hand. Modeled on the hand of Retna Kencana "
    "Colliq Pujié Arung Pancana Toa (NBG-Boeg 188, Leiden University Libraries). "
    "Original digitization by Peterpan Corp for ilagaligo.com."
)


def load_v11b_glyphs():
    """Same loading path as font_specimen.main() for the approved v11b set."""
    picks = fs.load_picks()
    bases, marks = {}, {}
    for ch, latin in fs.NAMES.items():
        f = picks.get(latin)
        if f:
            bases[latin] = fs.glyph_from_file(f, latin=latin, as_base=True)
    missing = [k for k in ("ngka", "mpa", "nra", "nyca", "ha") if k not in bases]
    if missing and all(k in bases for k in ("ra", "ba", "pa", "ta", "sa")):
        bases.update(fs.construct_missing(bases))
    for key in ("i", "u", "eacute", "e"):
        f = picks.get(f"{key}-mark")
        if f:
            marks[key] = fs.mark_glyph(f, key)
    if picks.get("o-mark"):
        g = fs.glyph_from_file(picks["o-mark"], latin=None, as_base=False)
        marks["o"] = fs.scale_mark_height(g, fs.OFF["o"]["h"] * T)
    if marks.get("eacute") and fs.OFF["eacute"].get("h"):
        marks["eacute"] = fs.scale_mark_height(marks["eacute"], fs.OFF["eacute"]["h"] * T)
    if marks.get("e") and fs.OFF["e"].get("h"):
        marks["e"] = fs.scale_mark_height(marks["e"], fs.OFF["e"]["h"] * T)
    for gid, srel in fs.BASE_SCALE.items():
        if gid in bases:
            bases[gid] = fs.scale_glyph(bases[gid], srel)
    return bases, marks


def _xy(p):
    return float(p.x), float(p.y)


def ink_mask(rgba, upsample=UPSAMPLE):
    """Upsampled ink silhouette at 50% alpha (true stroke weight, open counters).

    The old alpha>40 threshold turned the faint antialiased halo into solid ink, so every
    glyph came out ~10-30% bolder than the approved raster and the counters of sa/ha and the
    narrow ngka wedge shrank or closed at text sizes. A cubic-upsampled alpha thresholded at
    50% matches the raster's ink coverage (~1.01x).
    """
    a = rgba[:, :, 3].astype(np.float32)
    big = cv2.resize(a, (a.shape[1] * upsample, a.shape[0] * upsample), interpolation=cv2.INTER_CUBIC)
    m = (big > 127.5).astype(np.uint8)
    cover = float(a.sum() / 255.0)
    # Fill only sub-speck pinholes (stray light pixels inside a stroke), never real counters.
    min_hole = max(14.0, 0.004 * cover) * upsample * upsample
    pad = np.pad(m, 1)
    n, lab, st, _ = cv2.connectedComponentsWithStats((1 - pad).astype(np.uint8), 4)
    for i in range(1, n):
        x, y, w, h, area = st[i]
        if x == 0 and y == 0:
            continue  # outside paper
        if area < min_hole:
            pad[lab == i] = 1
    # Drop dust specks (same 1-3 px rule as drop_dust).
    n, lab, st, _ = cv2.connectedComponentsWithStats(pad, 8)
    for i in range(1, n):
        if st[i, 4] < 4 * upsample * upsample:
            pad[lab == i] = 0
    return pad[1:-1, 1:-1]


def trace_ink(rgba, upsample=UPSAMPLE):
    """Return potrace curves in *original glyph-pixel* coordinates (y down)."""
    m = ink_mask(rgba, upsample)
    if m.sum() < 1:
        return []
    bit = (m == 0)  # paper=True; potracer's Bitmap inverts so ink is traced
    path = Bitmap(bit).trace(turdsize=0, alphamax=1.0, opttolerance=0.2, opticurve=True)
    curves = []
    for c in path:
        def sc(pt):
            x, y = _xy(pt) if not isinstance(pt, tuple) else pt
            return (x / upsample, y / upsample)
        start = sc(c.start_point)
        segs = []
        for s in c:
            if s.is_corner:
                segs.append(("corner", sc(s.c), sc(s.end_point)))
            else:
                segs.append(("curve", sc(s.c1), sc(s.c2), sc(s.end_point)))
        curves.append((start, segs))
    return curves


def _poly(start, segs, n=8):
    """Dense polygon of a curve in raster space, for containment tests."""
    pts = [start]
    cur = start
    for seg in segs:
        if seg[0] == "corner":
            pts += [seg[1], seg[2]]
            cur = seg[2]
        else:
            p0, p1, p2, p3 = cur, seg[1], seg[2], seg[3]
            for k in range(1, n + 1):
                t = k / n
                mt = 1 - t
                pts.append((mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t ** 3 * p3[0],
                            mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t ** 3 * p3[1]))
            cur = p3
    return np.array(pts, np.float32)


def contour_depths(curves):
    """Nesting depth of every potrace curve (0 = outer, 1 = hole, 2 = island in hole...).

    potracer returns outers and holes as one flat list, so depth is measured by containment
    instead of trusting list structure or the raw direction (the Jangang KIT winding bug).
    """
    polys = [_poly(st, sg) for st, sg in curves]
    depths = []
    for i, P in enumerate(polys):
        # a point just inside P's boundary: centroid of the first few vertices nudged
        probe = tuple(map(float, P[len(P) // 2]))
        d = 0
        for j, Q in enumerate(polys):
            if i == j or len(Q) < 3:
                continue
            # area check: a container must be larger
            if abs(cv2.contourArea(Q)) <= abs(cv2.contourArea(P)):
                continue
            if cv2.pointPolygonTest(Q.reshape(-1, 1, 2), probe, False) > 0:
                d += 1
        depths.append(d)
    return depths


def replay(curves, transform, pen):
    """Replay in font space with PostScript winding: outers CCW, holes CW (nonzero-safe)."""
    depths = contour_depths(curves)
    for (start, segs), depth in zip(curves, depths):
        contour = RecordingPen()
        contour.moveTo(transform(*start))
        for seg in segs:
            if seg[0] == "corner":
                contour.lineTo(transform(*seg[1]))
                contour.lineTo(transform(*seg[2]))
            else:
                contour.curveTo(transform(*seg[1]), transform(*seg[2]), transform(*seg[3]))
        contour.closePath()
        ap = AreaPen()
        contour.replay(ap)
        want_ccw = (depth % 2 == 0)
        if (ap.value > 0) != want_ccw:
            contour.replay(ReverseContourPen(pen))
        else:
            contour.replay(pen)


def recording_and_bounds(curves, transform):
    rec = RecordingPen()
    replay(curves, transform, rec)
    bp = BoundsPen(None)
    rec.replay(bp)
    return rec, bp.bounds


def to_tt_glyph(rec, glyph_set_dummy=None):
    pen = TTGlyphPen(glyphSet=None)
    # TrueType convention is the reverse of PostScript: outers clockwise, holes counter-clockwise.
    cu = Cu2QuPen(pen, max_err=0.8, reverse_direction=True)
    rec.replay(cu)
    return pen.glyph()


def ink_stats(g):
    a = g.rgba[:, :, 3] > 40
    ys, xs = np.where(a)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1



def strip_nya_leftover_i_mark(g, key):
    """Drop leftover i/pepet ink isolated above nya.

    The v11b approved pick is a nya+i crop (nya__1A0E-1A17__50_19_002.png).
    keep_all_crop preserves that i-dot, so 1.000 traced it as a third contour.
    Called before tracing so a future rebuild does not put the dot back, and so
    g.core (GPOS top anchor) is measured from the body, not the leftover mark.
    Vertical placement is unchanged: xf uses y_top, not the ink bbox.

    The unstripped raster is traced separately as the unencoded ligature
    uni1A0E.i (see main): GSUB ccmp maps nya + U+1A17 to that 1.000 form.
    """
    if key != "nya":
        return g
    rgba = g.rgba
    alpha = rgba[:, :, 3]
    n, lab, st, _ = cv2.connectedComponentsWithStats((alpha > 40).astype(np.uint8), 8)
    if n <= 2:
        return g
    comps = []
    for i in range(1, n):
        x, y, w, h, area = map(int, st[i])
        comps.append({"i": i, "x": x, "y": y, "w": w, "h": h, "a": area})
    body = max(comps, key=lambda c: c["a"])
    drop = []
    for c in comps:
        # image y grows downward; a component wholly above the body with a gap
        if c["i"] != body["i"] and c["y"] + c["h"] < body["y"] - 2:
            drop.append(c)
    if not drop:
        return g
    keep_ids = {c["i"] for c in comps if c not in drop}
    mask = np.isin(lab, list(keep_ids))
    mask = cv2.dilate(mask.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    out = rgba.copy()
    out[:, :, 3] = np.where(mask, out[:, :, 3], 0)
    g.rgba = out
    a = out[:, :, 3] > 40
    ys, xs = np.where(a)
    g.core = (
        (int(xs.min()), int(ys.min() + g.y_top), int(xs.max() + 1), int(ys.max() + 1 + g.y_top))
        if len(xs) else g.core
    )
    for c in drop:
        print(f"  stripped leftover mark on {key}: y={c['y']}..{c['y']+c['h']} area={c['a']}")
    return g


def build_glyph(key, g, strip_leftover=True):
    """Return dict with name, uni, advance, lsb, recording pen, bounds, kind."""
    if strip_leftover:
        g = strip_nya_leftover_i_mark(g, key)
    name = "pallawa" if key == "pallawa" else f"uni{UNI[key]:04X}"
    curves = trace_ink(g.rgba)
    if not curves:
        raise RuntimeError(f"no outline for {key}")
    x0, y0, x1, y1 = ink_stats(g)
    cx = 0.5 * (x0 + x1)

    if key in ZERO_MARKS:
        if key == "u":
            # origin at top-center of the mark; ink hangs below (negative y)
            def xf(x, y):
                return ((x - cx) * U, (y0 - y) * U)
        else:
            # i, pepet: origin at bottom-center; ink sits above
            def xf(x, y):
                return ((x - cx) * U, (y1 - y) * U)
        rec, bounds = recording_and_bounds(curves, xf)
        lsb = int(round(bounds[0])) if bounds else 0
        adv = 0
        kind = "mark"
    elif key == "eacute":
        # spacing; ink vertically centered on mid-body + v*T; RSB = gap
        v = GAP["eacute"].get("v", 0.08) * T
        target_cy = (T / 2 - v) * U  # font y of the mark's ink centre
        ink_cy = 0.5 * (y0 + y1)
        rsb = GAP["eacute"]["gap"] * T * U
        lsb_u = 0.06 * T * U
        def xf(x, y):
            return ((x - x0) * U + lsb_u, (ink_cy - y) * U + target_cy)
        rec, bounds = recording_and_bounds(curves, xf)
        adv = int(round((x1 - x0) * U + lsb_u + rsb))
        lsb = int(round(bounds[0])) if bounds else int(round(lsb_u))
        kind = "spacing_vowel"
    elif key == "o":
        v = GAP["o"].get("v", 0.0) * T
        target_cy = (T / 2 - v) * U
        ink_cy = 0.5 * (y0 + y1)
        lsb_u = GAP["o"]["gap"] * T * U
        rsb = 0.06 * T * U
        def xf(x, y):
            return ((x - x0) * U + lsb_u, (ink_cy - y) * U + target_cy)
        rec, bounds = recording_and_bounds(curves, xf)
        adv = int(round((x1 - x0) * U + lsb_u + rsb))
        lsb = int(round(bounds[0])) if bounds else int(round(lsb_u))
        kind = "spacing_vowel"
    else:
        # bases + pallawa: origin at left of ink minus LSB, baseline at spec y=T/2
        def xf(x, y):
            return ((x - x0) * U + LSB_BASE, (T / 2 - (g.y_top + y)) * U)
        rec, bounds = recording_and_bounds(curves, xf)
        adv = int(round((x1 - x0) * U + LSB_BASE + RSB_BASE))
        lsb = int(round(bounds[0])) if bounds else int(round(LSB_BASE))
        kind = "base" if key != "pallawa" else "punct"

    return {
        "key": key, "name": name, "uni": UNI[key], "adv": max(0, adv), "lsb": lsb,
        "rec": rec, "bounds": bounds, "kind": kind, "glyph": g,
        "ink": (x0, y0, x1, y1), "y_top": g.y_top,
    }


def notdef_glyph():
    rec = RecordingPen()
    # simple empty box
    x0, y0, x1, y1, w = 80, -120, 520, 680, 40
    rec.moveTo((x0, y0))
    rec.lineTo((x1, y0))
    rec.lineTo((x1, y1))
    rec.lineTo((x0, y1))
    rec.closePath()
    rec.moveTo((x0 + w, y0 + w))
    rec.lineTo((x0 + w, y1 - w))
    rec.lineTo((x1 - w, y1 - w))
    rec.lineTo((x1 - w, y0 + w))
    rec.closePath()
    return {"key": ".notdef", "name": ".notdef", "uni": None, "adv": 600, "lsb": 80,
            "rec": rec, "bounds": (x0, y0, x1, y1), "kind": "notdef", "glyph": None}


def space_glyph():
    rec = RecordingPen()  # empty
    return {"key": "space", "name": "space", "uni": 0x20, "adv": int(round(0.40 * XHEIGHT)),
            "lsb": 0, "rec": rec, "bounds": None, "kind": "space", "glyph": None}


def dotted_circle():
    rec = RecordingPen()
    cx, cy, R, r, n = 350, 350, 280, 42, 8
    k = 0.5522847498 * r
    for i in range(n):
        ang = math.tau * i / n + math.pi / 2
        x, y = cx + R * math.cos(ang), cy + R * math.sin(ang)
        rec.moveTo((x + r, y))
        rec.curveTo((x + r, y + k), (x + k, y + r), (x, y + r))
        rec.curveTo((x - k, y + r), (x - r, y + k), (x - r, y))
        rec.curveTo((x - r, y - k), (x - k, y - r), (x, y - r))
        rec.curveTo((x + k, y - r), (x + r, y - k), (x + r, y))
        rec.closePath()
    rec, bounds = rec, (cx - R - r, cy - R - r, cx + R + r, cy + R + r)
    # redo bounds
    bp = BoundsPen(None); rec.replay(bp)
    return {"key": "uni25CC", "name": "uni25CC", "uni": 0x25CC, "adv": 700, "lsb": int(bp.bounds[0]),
            "rec": rec, "bounds": bp.bounds, "kind": "base", "glyph": None}


def base_anchors(item):
    """Top and bottom mark anchors in font units, matching v11b OFF placement."""
    g = item["glyph"]
    bx0, by0, bx1, by1 = g.core  # x in crop px; y relative to line centre
    x0, y0, x1, y1 = item["ink"]
    # font x of a crop-x: (x - x0)*U + LSB_BASE
    def fx(x_crop):
        return (x_crop - x0) * U + LSB_BASE
    def fy(spec_y):
        return (T / 2 - spec_y) * U
    top_x = fx(bx0 + GAP["i"]["cx"] * max(bx1 - bx0, 1))
    top_y = fy(by0 - GAP["i"]["gap"] * T)
    bot_x = fx(bx0 + GAP["u"]["cx"] * max(bx1 - bx0, 1))
    bot_y = fy(by1 + GAP["u"]["gap"] * T)
    return (int(round(top_x)), int(round(top_y))), (int(round(bot_x)), int(round(bot_y)))


def _names():
    full_display = FAMILY_DISPLAY
    records = {
        0: COPYRIGHT,
        1: FAMILY,
        2: STYLE,
        3: f"{VERSION};Ppan;{PS}",
        4: full_display,
        5: f"Version {VERSION}",
        6: PS,
        8: "Peterpan Corp",
        9: "Johannes Wendy Rostandy",
        10: DESCRIPTION,
        11: "https://ilagaligo.com",
        13: LICENSE,
        14: "https://openfontlicense.org",
        16: FAMILY,
        17: STYLE,
        18: full_display,
    }
    return records


def setup_names(tt):
    name = newTable("name")
    name.names = []
    for nid, val in _names().items():
        name.setName(val, nid, 3, 1, 0x409)
        try:
            name.setName(val, nid, 1, 0, 0)
        except Exception:
            pass
    tt["name"] = name


def build_fea(items_by_name):
    lines = [
        "languagesystem DFLT dflt;",
        "languagesystem bugi dflt;",
        "",
        "@MC_top = [uni1A17 uni1A1B];",
        "@MC_bottom = [uni1A18];",
        "",
        "markClass uni1A17 <anchor 0 0> @MC_top;",
        "markClass uni1A1B <anchor 0 0> @MC_top;",
        "markClass uni1A18 <anchor 0 0> @MC_bottom;",
        "",
        "feature ccmp {",
        "  sub uni1A0E uni1A17 by uni1A0E.i;",
        "} ccmp;",
        "",
        "feature mark {",
        "  lookupflag 0;",
    ]
    for key in BASE_KEYS + ["uni25CC"]:
        item = items_by_name.get(key if key != "uni25CC" else "uni25CC")
        if not item or item["kind"] not in ("base",) and key != "uni25CC":
            # uni25CC uses kind base
            if not (item and item["name"] == "uni25CC"):
                continue
        if item["glyph"] is None and item["name"] == "uni25CC":
            # mid top/bottom of the circle
            b = item["bounds"]
            cx = int(round(0.5 * (b[0] + b[2])))
            lines.append(
                f"  pos base uni25CC <anchor {cx} {int(b[3]) + 20}> mark @MC_top"
                f" <anchor {cx} {int(b[1]) - 20}> mark @MC_bottom;"
            )
            continue
        top, bot = base_anchors(item)
        lines.append(
            f"  pos base {item['name']}"
            f" <anchor {top[0]} {top[1]}> mark @MC_top"
            f" <anchor {bot[0]} {bot[1]}> mark @MC_bottom;"
        )
    liga = items_by_name.get("uni1A0E.i") or items_by_name.get("nya_i")
    if liga and liga.get("glyph") is not None:
        top, bot = base_anchors(liga)
        lines.append(
            f"  pos base uni1A0E.i"
            f" <anchor {top[0]} {top[1]}> mark @MC_top"
            f" <anchor {bot[0]} {bot[1]}> mark @MC_bottom;"
        )
    lines += ["} mark;", ""]
    return "\n".join(lines)


def finish_metrics(tt, items):
    # union of all bounds, plus room for i/pepet above and u below every base
    ymin, ymax = 0, 0
    for it in items:
        if not it["bounds"]:
            continue
        ymin = min(ymin, it["bounds"][1])
        ymax = max(ymax, it["bounds"][3])
    by_key = {it["key"]: it for it in items}
    i_h = by_key["i"]["bounds"][3] if by_key.get("i") and by_key["i"]["bounds"] else 400
    e_h = by_key["e"]["bounds"][3] if by_key.get("e") and by_key["e"]["bounds"] else 500
    top_mark = max(i_h, e_h)
    u_d = by_key["u"]["bounds"][1] if by_key.get("u") and by_key["u"]["bounds"] else -300
    for it in items:
        if it.get("kind") != "base" or it.get("glyph") is None:
            continue
        top, bot = base_anchors(it)
        ymax = max(ymax, top[1] + top_mark)
        ymin = min(ymin, bot[1] + u_d)
    # generous win metrics so marks on tall hooks (ga/pa/nga/nra) do not clip
    ascent = int(math.ceil(max(ymax + 40, 980)))
    descent = int(math.floor(min(ymin - 40, -350)))
    hhea = tt["hhea"]
    hhea.ascent = ascent
    hhea.descent = descent
    hhea.lineGap = 80
    os2 = tt["OS/2"]
    os2.sTypoAscender = ascent
    os2.sTypoDescender = descent
    os2.sTypoLineGap = 80
    os2.usWinAscent = ascent
    os2.usWinDescent = abs(descent)
    os2.fsSelection = (os2.fsSelection | 0x40) & ~0x20
    os2.achVendID = "Ppan"
    os2.fsType = 0
    os2.sxHeight = int(XHEIGHT)
    os2.sCapHeight = int(XHEIGHT)
    os2.usWeightClass = 400
    os2.sFamilyClass = 0
    advs = [it["adv"] for it in items if it["adv"] > 0]
    os2.xAvgCharWidth = int(sum(advs) / max(len(advs), 1))
    head = tt["head"]
    head.fontRevision = VERSION_DOT
    head.macStyle = 0
    head.flags = head.flags | 0x08
    gasp = newTable("gasp")
    gasp.gaspRange = {0xFFFF: 0x000F}
    tt["gasp"] = gasp
    return ascent, descent


def write_ofl(path: Path):
    text = f"""{COPYRIGHT}

This Font Software is licensed under the SIL Open Font License, Version 1.1.
This license is copied below, and is also available with a FAQ at:
https://openfontlicense.org


-----------------------------------------------------------
SIL OPEN FONT LICENSE Version 1.1 - 26 February 2007
-----------------------------------------------------------

PREAMBLE
The goals of the Open Font License (OFL) are to stimulate worldwide
development of collaborative font projects, to support the font creation
efforts of academic and linguistic communities, and to provide a free and
open framework in which fonts may be shared and improved in partnership
with others.

The OFL allows the licensed fonts to be used, studied, modified and
redistributed freely as long as they are not sold by themselves. The
fonts, including any derivative works, can be bundled, embedded,
redistributed and/or sold with any software provided that any reserved
names are not used by derivative works. The fonts and derivatives,
however, cannot be released under any other type of license. The
requirement for fonts to remain under this license does not apply
to any document created using the fonts or their derivatives.

DEFINITIONS
"Font Software" refers to the set of files released by the Copyright
Holder(s) under this license and clearly marked as such. This may
include source files, build scripts and documentation.

"Reserved Font Name" refers to any names specified as such after the
copyright statement(s).

"Original Version" refers to the collection of Font Software components as
distributed by the Copyright Holder(s).

"Modified Version" refers to any derivative made by adding to, deleting,
or substituting -- in part or in whole -- any of the components of the
Original Version, by changing formats or by porting the Font Software to a
new environment.

"Author" refers to any designer, engineer, programmer, technical
writer or other person who contributed to the Font Software.

PERMISSION & CONDITIONS
Permission is hereby granted, free of charge, to any person obtaining
a copy of the Font Software, to use, study, copy, merge, embed, modify,
redistribute, and sell modified and unmodified copies of the Font
Software, subject to the following conditions:

1) Neither the Font Software nor any of its individual components,
in Original or Modified Versions, may be sold by itself.

2) Original or Modified Versions of the Font Software may be bundled,
redistributed and/or sold with any software, provided that each copy
contains the above copyright notice and this license. These can be
included either as stand-alone text files, human-readable headers or
in the appropriate machine-readable metadata fields within text or
binary files as long as those fields can be easily viewed by the user.

3) No Modified Version of the Font Software may use the Reserved Font
Name(s) unless explicit written permission is granted by the corresponding
Copyright Holder. This restriction only applies to the primary font name as
presented to the users.

4) The name(s) of the Copyright Holder(s) or the Author(s) of the Font
Software shall not be used to promote, endorse or advertise any
Modified Version, except to acknowledge the contribution(s) of the
Copyright Holder(s) and the Author(s) or with their explicit written
permission.

5) The Font Software, modified or unmodified, in part or in whole,
must be distributed entirely under this license, and must not be
distributed under any other license. The requirement for fonts to
remain under this license does not apply to any document created
using the Font Software.

TERMINATION
This license becomes null and void if any of the above conditions are
not met.

DISCLAIMER
THE FONT SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO ANY WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT
OF COPYRIGHT, PATENT, TRADEMARK, OR OTHER RIGHT. IN NO EVENT SHALL THE
COPYRIGHT HOLDER BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY,
INCLUDING ANY GENERAL, SPECIAL, INDIRECT, INCIDENTAL, OR CONSEQUENTIAL
DAMAGES, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
FROM, OUT OF THE USE OR INABILITY TO USE THE FONT SOFTWARE OR FROM
OTHER DEALINGS IN THE FONT SOFTWARE.
"""
    path.write_text(text, encoding="utf-8")


def main():
    (ROOT / "fonts").mkdir(exist_ok=True)
    (ROOT / "build").mkdir(exist_ok=True)
    (ROOT / "proofs").mkdir(exist_ok=True)
    (ROOT / "glyphs").mkdir(exist_ok=True)

    bases, marks = load_v11b_glyphs()
    print("bases", sorted(bases), "marks", sorted(marks))
    items = []
    def clone_spec(g):
        import copy
        g2 = copy.copy(g)
        if hasattr(g, "rgba") and g.rgba is not None:
            g2.rgba = g.rgba.copy()
        return g2

    for key in BASE_KEYS:
        if key not in bases:
            raise SystemExit(f"missing approved base {key}")
        if key == "nya":
            # Unstripped 1.000 nya (baked-in i-dot) as the nya+i ligature.
            liga = build_glyph(key, clone_spec(bases[key]), strip_leftover=False)
            liga["name"] = "uni1A0E.i"
            liga["uni"] = None
            liga["key"] = "nya_i"
            liga["kind"] = "liga"
        items.append(build_glyph(key, bases[key]))
        print("traced", key, "adv", items[-1]["adv"], "bounds", items[-1]["bounds"])
        if key == "nya":
            items.append(liga)
            print("traced nya+i ligature uni1A0E.i", "adv", liga["adv"], "bounds", liga["bounds"])
    if "pallawa" in bases:
        items.append(build_glyph("pallawa", bases["pallawa"]))
        print("traced pallawa", items[-1]["adv"])
    for key in MARK_KEYS:
        if key not in marks:
            raise SystemExit(f"missing approved mark {key}")
        items.append(build_glyph(key, marks[key]))
        print("traced mark", key, "adv", items[-1]["adv"], "bounds", items[-1]["bounds"])

    extras = [notdef_glyph(), space_glyph(), dotted_circle()]
    all_items = extras + items
    items_by_key = {it["key"]: it for it in all_items}
    items_by_name = {it["name"]: it for it in all_items}

    glyph_order = [it["name"] for it in all_items]
    cmap = {it["uni"]: it["name"] for it in all_items if it["uni"] is not None}
    glyf = {it["name"]: to_tt_glyph(it["rec"]) for it in all_items}
    metrics = {it["name"]: (it["adv"], it["lsb"]) for it in all_items}

    fb = FontBuilder(UPM, isTTF=True)
    fb.setupGlyphOrder(glyph_order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(glyf)
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=1100, descent=-400)
    fb.setupNameTable(_names())
    fb.setupOS2(sTypoAscender=1100, sTypoDescender=-400, sTypoLineGap=80,
                usWinAscent=1100, usWinDescent=400, achVendID="Ppan")
    fb.setupPost()
    raw_ttf = ROOT / "build" / "ColliqPujie-raw.ttf"
    fb.save(str(raw_ttf))

    tt = TTFont(str(raw_ttf))
    setup_names(tt)
    ascent, descent = finish_metrics(tt, all_items)
    fea = build_fea(items_by_key)
    (ROOT / "build" / "marks.fea").write_text(fea, encoding="utf-8")
    addOpenTypeFeaturesFromString(tt, fea)
    ttf = ROOT / "fonts" / "ColliqPujie-Regular.ttf"
    woff2 = ROOT / "fonts" / "ColliqPujie-Regular.woff2"
    tt.save(str(ttf))
    tt.close()
    woff2_compress(str(ttf), str(woff2))

    # CFF / OTF from the same cubic recordings
    fb2 = FontBuilder(UPM, isTTF=False)
    fb2.setupGlyphOrder(glyph_order)
    fb2.setupCharacterMap(cmap)
    charstrings = {}
    for it in all_items:
        pen = T2CharStringPen(it["adv"], None)
        it["rec"].replay(pen)
        charstrings[it["name"]] = pen.getCharString()
    fb2.setupCFF(PS, {"FullName": FAMILY_DISPLAY, "FamilyName": FAMILY,
                      "Weight": "Regular", "Copyright": COPYRIGHT}, charstrings, {})
    fb2.setupHorizontalMetrics(metrics)
    fb2.setupHorizontalHeader(ascent=ascent, descent=descent)
    fb2.setupNameTable(_names())
    fb2.setupOS2(sTypoAscender=ascent, sTypoDescender=descent, sTypoLineGap=80,
                 usWinAscent=ascent, usWinDescent=abs(descent), achVendID="Ppan")
    fb2.setupPost()
    raw_otf = ROOT / "build" / "ColliqPujie-raw.otf"
    fb2.save(str(raw_otf))
    otf_path = ROOT / "fonts" / "ColliqPujie-Regular.otf"
    tt2 = TTFont(str(raw_otf))
    setup_names(tt2)
    # copy gasp / typo if present
    if "OS/2" in tt2:
        tt2["OS/2"].fsType = 0
        tt2["OS/2"].achVendID = "Ppan"
    # Same metrics and the same GDEF/GPOS (mark/base) as the TTF; before 2026-12-01 the OTF had no GPOS,
    # so i/u/pepet drew unpositioned in apps that used the OTF.
    finish_metrics(tt2, all_items)
    addOpenTypeFeaturesFromString(tt2, fea)
    tt2.save(str(otf_path))
    tt2.close()

    write_ofl(ROOT / "OFL.txt")
    meta = {
        "family": FAMILY, "display": FAMILY_DISPLAY, "ps": PS, "version": VERSION,
        "glyphs": {it["key"]: {"name": it["name"], "adv": it["adv"], "lsb": it["lsb"],
                               "bounds": None if not it["bounds"] else [round(x, 2) for x in it["bounds"]],
                               "kind": it["kind"]} for it in all_items},
        "ascent": ascent, "descent": descent, "xheight": XHEIGHT, "upm": UPM,
    }
    (ROOT / "build" / "build-report.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print("Saved", ttf, ttf.stat().st_size)
    print("Saved", woff2, woff2.stat().st_size)
    print("Saved", otf_path, otf_path.stat().st_size)
    print("ascent/descent", ascent, descent)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
