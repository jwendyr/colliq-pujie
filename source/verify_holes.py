#!/usr/bin/env python3
"""Hole (counter) check: source v11b raster vs FreeType-rendered font glyph (nonzero fill).

For every glyph: count enclosed paper regions (holes) of area >= MIN_FRAC of ink in the
source raster, and in the rendered glyph at a comparable size. Also report contour
directions (signed area) in the TTF and the CFF.
"""
import sys, json
from pathlib import Path
sys.path.insert(0, "/workspace/fontlibs")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import numpy as np, cv2, freetype
from fontTools.ttLib import TTFont
from fontTools.pens.areaPen import AreaPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
import build_font as bf

def holes(mask, min_area):
    m = (mask > 0).astype(np.uint8)
    # pad so outside paper is one region
    m = np.pad(m, 2)
    n, lab, st, _ = cv2.connectedComponentsWithStats((1 - m).astype(np.uint8), 4)
    out = []
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if x == 0 and y == 0:  # outside region touches the pad corner
            continue
        if a >= min_area:
            out.append(int(a))
    return sorted(out, reverse=True)

def render(face, ch, px):
    face.set_pixel_sizes(0, px)
    face.load_char(ch, freetype.FT_LOAD_RENDER | freetype.FT_LOAD_NO_HINTING)
    b = face.glyph.bitmap
    if b.width == 0:
        return np.zeros((1, 1), np.uint8)
    return (np.array(b.buffer, np.uint8).reshape(b.rows, b.pitch)[:, :b.width] > 127).astype(np.uint8)

def contour_areas(font, gname):
    gs = font.getGlyphSet()
    rec = DecomposingRecordingPen(gs)
    gs[gname].draw(rec)
    areas, cur = [], []
    from fontTools.pens.recordingPen import RecordingPen
    pen = None
    for op, args in rec.value:
        if op == "moveTo":
            pen = AreaPen(); pen.moveTo(*args)
        elif op in ("lineTo", "curveTo", "qCurveTo"):
            getattr(pen, op)(*args)
        elif op in ("closePath", "endPath"):
            pen.closePath(); areas.append(round(pen.value)); pen = None
    return areas

def main(ttf_path, otf_path=None, report_path=None):
    bases, marks = bf.load_v11b_glyphs()
    src = {**bases, **{k: v for k, v in marks.items()}}
    face = freetype.Face(str(ttf_path))
    tt = TTFont(str(ttf_path))
    ot = TTFont(str(otf_path)) if otf_path else None
    cmap = tt.getBestCmap()
    rows, bad = [], 0
    for key in bf.BASE_KEYS + (["pallawa"] if "pallawa" in bases else []) + bf.MARK_KEYS:
        g = src[key]
        ink = (g.rgba[:, :, 3] > 40).astype(np.uint8)
        ink_area = int(ink.sum())
        min_area = max(3, int(0.004 * ink_area))
        sh = holes(ink, min_area)
        # render at ~6x the source raster size so tiny counters survive; scale min area by 36
        x0, y0, x1, y1 = bf.ink_stats(g)
        src_h = y1 - y0
        cp = bf.UNI[key]
        gname = cmap.get(cp)
        # pick pixel size so rendered ink height ~= 6 * src_h
        bounds = tt["glyf"][gname].yMax - tt["glyf"][gname].yMin if hasattr(tt["glyf"][gname], "yMax") else 1000
        px = max(24, int(round(6 * src_h * 1000.0 / max(bounds, 1))))
        r = render(face, chr(cp), px)
        rh = holes(r, int(min_area * 36 * 0.5))
        areas_tt = contour_areas(tt, gname)
        areas_ot = contour_areas(ot, ot.getBestCmap()[cp]) if ot else []
        ok = len(sh) == len(rh)
        if not ok:
            bad += 1
        rows.append({"key": key, "src_holes": len(sh), "font_holes": len(rh), "ok": ok,
                     "src_hole_areas": sh[:6], "font_hole_areas": rh[:6],
                     "ttf_contours": len(areas_tt), "ttf_pos": sum(a > 0 for a in areas_tt), "ttf_neg": sum(a < 0 for a in areas_tt),
                     "otf_pos": sum(a > 0 for a in areas_ot), "otf_neg": sum(a < 0 for a in areas_ot), "px": px})
    for r in rows:
        print(f"{r['key']:8s} src_holes={r['src_holes']} font_holes={r['font_holes']} {'OK ' if r['ok'] else 'BAD'} "
              f"ttf +{r['ttf_pos']}/-{r['ttf_neg']} otf +{r['otf_pos']}/-{r['otf_neg']}  src={r['src_hole_areas']} font={r['font_hole_areas']}")
    print("mismatches:", bad)
    if report_path:
        Path(report_path).write_text(json.dumps({"font": str(ttf_path), "mismatches": bad, "glyphs": rows}, indent=2))
    return bad

if __name__ == "__main__":
    ttf = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "fonts" / "ColliqPujie-Regular.ttf")
    otf = sys.argv[2] if len(sys.argv) > 2 else str(ROOT / "fonts" / "ColliqPujie-Regular.otf")
    rep = sys.argv[3] if len(sys.argv) > 3 else None
    raise SystemExit(1 if main(ttf, otf, rep) else 0)
