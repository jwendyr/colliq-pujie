"""Proof page: Colliq Pujié vs v11b rasters vs Noto. Shape-test with uharfbuzz."""
from __future__ import annotations
import os
import json, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
import uharfbuzz as hb
import freetype
from fontTools.ttLib import TTFont

sys.path.insert(0, os.path.join(os.environ.get("BOOK_ILAGALIGO", "/tmp/bou-game/book-ilagaligo"), "scripts"))
import font_specimen as fs

ROOT = Path(__file__).resolve().parent.parent
TTF = ROOT / "fonts/ColliqPujie-Regular.ttf"
NOTO = Path(os.environ.get("BOOK_ILAGALIGO", "/tmp/bou-game/book-ilagaligo")) / "public/fonts/NotoSansBuginese-Regular.ttf"
SHOTS = Path(os.environ.get("PROOF_COPY_DIR", str(ROOT / "proofs")))
PROOFS = ROOT / "proofs"
LATIN = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
LATINB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

PAPER = (250, 246, 236)
INK = (28, 22, 18)
MUTED = (110, 100, 90)
OURS = (255, 244, 214)
V11 = (236, 248, 236)
NOTO_BG = (236, 242, 250)
RED = (180, 40, 30)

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
BASE_KEYS = list(fs.LAT_ORDER) + ["pallawa"]
MARK_KEYS = ["i", "u", "eacute", "o", "e"]
MARKCH = {"i": chr(0x1A17), "u": chr(0x1A18), "eacute": chr(0x1A19), "o": chr(0x1A1A), "e": chr(0x1A1B)}

T = fs.T
# load typo from font
tt = TTFont(str(TTF))
UPM = tt["head"].unitsPerEm
XHEIGHT = tt["OS/2"].sxHeight
ASCENT = tt["hhea"].ascent
DESCENT = abs(tt["hhea"].descent)
U = XHEIGHT / T


def F(n, bold=False):
    return ImageFont.truetype(LATINB if bold else LATIN, n)


class HBFace:
    def __init__(self, path):
        data = Path(path).read_bytes()
        self.face = hb.Face(data)
        self.font = hb.Font(self.face)
        self.font.scale = (UPM, UPM)
        self.tt = TTFont(str(path))
        self.order = self.tt.getGlyphOrder()
        self.ft = freetype.Face(str(path))
        self.upm = self.tt["head"].unitsPerEm
        self.ascent = self.tt["hhea"].ascent
        self.descent = abs(self.tt["hhea"].descent)

    def shape(self, text):
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.font, buf)
        out = []
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            gid = info.codepoint
            name = self.order[gid] if gid < len(self.order) else f"gid{gid}"
            out.append({
                "gid": gid, "name": name,
                "x_advance": pos.x_advance, "y_advance": pos.y_advance,
                "x_offset": pos.x_offset, "y_offset": pos.y_offset,
            })
        return out

    def render_glyph(self, gid, scale):
        """Return (img L, left, top) at given px-per-em scale (1 em = scale px)."""
        px = max(1, int(round(scale)))
        self.ft.set_char_size(px * 64)
        self.ft.load_glyph(gid, freetype.FT_LOAD_RENDER | freetype.FT_LOAD_TARGET_NORMAL)
        g = self.ft.glyph
        bmp = g.bitmap
        w, h = bmp.width, bmp.rows
        if w == 0 or h == 0:
            return Image.new("L", (1, 1), 255), 0, 0
        buf = bytes(bmp.buffer)
        if bmp.pitch == w:
            arr = np.frombuffer(buf, dtype=np.uint8).reshape(h, w)
        else:
            arr = np.frombuffer(buf, dtype=np.uint8).reshape(h, bmp.pitch)[:, :w]
        # FT coverage is ink=255 on black=0? actually gray, 255=ink
        img = Image.fromarray(arr, "L")
        return img, g.bitmap_left, g.bitmap_top

    def render_text(self, text, scale, pad=8):
        sh = self.shape(text)
        # canvas in px
        width_u = sum(g["x_advance"] for g in sh)
        W = int(np.ceil(width_u * scale / self.upm)) + pad * 2 + 4
        H = int(np.ceil((self.ascent + self.descent) * scale / self.upm)) + pad * 2
        baseline = pad + int(np.ceil(self.ascent * scale / self.upm))
        canvas = Image.new("L", (max(W, 8), max(H, 8)), 0)  # 0 = no ink, we'll invert later
        x_u = 0
        for g in sh:
            img, left, top = self.render_glyph(g["gid"], scale)
            x = pad + int(round((x_u + g["x_offset"]) * scale / self.upm)) + left
            y = baseline - top - int(round(g["y_offset"] * scale / self.upm))
            # paste max ink
            if img.size[0] and img.size[1]:
                box = (x, y, x + img.width, y + img.height)
                # clip
                cx0, cy0 = max(0, box[0]), max(0, box[1])
                cx1, cy1 = min(canvas.width, box[2]), min(canvas.height, box[3])
                if cx1 > cx0 and cy1 > cy0:
                    src = img.crop((cx0 - box[0], cy0 - box[1], cx1 - box[0], cy1 - box[1]))
                    dst = canvas.crop((cx0, cy0, cx1, cy1))
                    arr = np.maximum(np.array(dst), np.array(src))
                    canvas.paste(Image.fromarray(arr), (cx0, cy0))
            x_u += g["x_advance"]
        return canvas, sh, baseline


def tint(gray_ink, paper, ink=INK):
    """gray_ink: L image, 255=ink, 0=empty."""
    a = np.asarray(gray_ink, dtype=np.float32) / 255.0
    out = np.empty(a.shape + (3,), np.uint8)
    for k in range(3):
        out[..., k] = np.clip(ink[k] * a + paper[k] * (1 - a), 0, 255).astype(np.uint8)
    return Image.fromarray(out)


def rgba_to_ink(rgba):
    a = rgba[:, :, 3].astype(np.float32) / 255.0
    # darken: ink amount
    rgb = rgba[:, :, :3].astype(np.float32)
    darkness = 1.0 - rgb.mean(axis=2) / 255.0
    ink = np.clip(a * np.maximum(darkness, 0.15) * 255 * (a > 0.08), 0, 255).astype(np.uint8)
    return Image.fromarray(ink, "L")


def load_glyphs():
    picks = fs.load_picks()
    bases, marks = {}, {}
    for ch, latin in fs.NAMES.items():
        f = picks.get(latin)
        if f:
            bases[latin] = fs.glyph_from_file(f, latin=latin, as_base=True)
    if all(k in bases for k in ("ra", "ba", "pa", "ta", "sa")):
        bases.update(fs.construct_missing(bases))
    for key in ("i", "u", "eacute", "e"):
        f = picks.get(f"{key}-mark")
        if f:
            marks[key] = fs.mark_glyph(f, key)
    if picks.get("o-mark"):
        g = fs.glyph_from_file(picks["o-mark"], latin=None, as_base=False)
        marks["o"] = fs.scale_mark_height(g, fs.OFF["o"]["h"] * fs.T)
    if marks.get("eacute"):
        marks["eacute"] = fs.scale_mark_height(marks["eacute"], fs.OFF["eacute"]["h"] * fs.T)
    if marks.get("e"):
        marks["e"] = fs.scale_mark_height(marks["e"], fs.OFF["e"]["h"] * fs.T)
    for gid, srel in fs.BASE_SCALE.items():
        if gid in bases:
            bases[gid] = fs.scale_glyph(bases[gid], srel)
    return bases, marks


def paste_rgba_on(canvas, g, x, y):
    """Paste glyph rgba onto RGB canvas at pixel (x,y) of the rgba's top-left."""
    im = g.rgba
    px, py = int(round(x)), int(round(y))
    h, w = im.shape[:2]
    x0, y0 = max(0, px), max(0, py)
    x1, y1 = min(canvas.width, px + w), min(canvas.height, py + h)
    if x1 <= x0 or y1 <= y0:
        return
    sx0, sy0 = x0 - px, y0 - py
    arr = np.array(canvas.crop((x0, y0, x1, y1)))
    sl = im[sy0:sy0 + (y1 - y0), sx0:sx0 + (x1 - x0)]
    a = sl[:, :, 3:4].astype(np.float32) / 255.0
    rgb = sl[:, :, :3].astype(np.float32)
    dest = arr.astype(np.float32)
    out = rgb * a + dest * (1 - a)
    canvas.paste(Image.fromarray(out.astype(np.uint8)), (x0, y0))


def compose_raster(base, marks, zoom):
    """Render a composed syllable from v11b rasters at `zoom`, baseline at a consistent row.
    Returns RGB image and baseline y."""
    parts, left, right = fs.compose(base, marks)
    # parts: (glyph, x, y) in base-core-left coords? x,y are positions of glyph top-left
    # relative to base core left / ... read compose again
    # parts.append((g, x - gx0 - bx0, y_top - gy0))  -- x is relative to bx0
    xs, ys, xe, ye = [], [], [], []
    placed = []
    for g, dx, dy in parts:
        # dx, dy are top-left of g.rgba relative to (base.core[0], 0?) 
        # looking at compose: x,y are in "base-core-left coordinates" and y is absolute spec y?
        placed.append((g, dx, dy))
        xs.append(dx)
        ys.append(dy)
        xe.append(dx + g.rgba.shape[1])
        ye.append(dy + g.rgba.shape[0])
    # We need a baseline. Specimen baseline is at spec y = T/2.
    # For the base glyph, y_top is top of crop relative to line centre.
    # If dy for the base is... let's compute from first part which should include the base.
    # Easier: rebuild using paste() approach from specimen.
    # I'll just use a canvas in spec space then zoom.
    minx, miny = min(xs), min(ys)
    # include baseline T/2 and some padding
    pad = 8
    # dy is already in spec pixels (core-relative y). What's 0?
    # From compose:
    #   i: y_bottom = by0 - gap*T; parts.append((g, x-gx0-bx0, y_bottom - gy1))
    #   so the second coord is the top of the mark in "spec y" (line-centre relative), minus... 
    #   y_bottom - gy1: gy1 is core y of mark (line-centre relative of mark's bottom? core is (x0,y0,x1,y1) with y relative to line centre)
    #   For a mark, y_top is set so the mark is centered or as stored.
    #   y_bottom - gy1 = top of rgba in line-centre coordinates? 
    #   g.y_top is top of crop relative to line centre. gy0 = ys.min()+y_top ≈ y_top if cropped tight.
    #   So dy is approximately the top of the glyph in line-centre coordinates.
    # Baseline in line-centre coords is T/2.
    W = int(np.ceil((max(xe) - minx) * zoom)) + pad * 2
    # vertical: from miny to max(ye, T/2 + something)
    top = min(miny, -T) - 8
    bot = max(max(ye), T) + 8
    H = int(np.ceil((bot - top) * zoom)) + pad * 2
    canvas = Image.new("RGB", (max(W, 8), max(H, 8)), PAPER)
    for g, dx, dy in placed:
        paste_rgba_on(canvas, _scale_rgba_glyph(g, zoom),
                      pad + (dx - minx) * zoom,
                      pad + (dy - top) * zoom)
    baseline = pad + (T / 2 - top) * zoom
    return canvas, baseline


def _scale_rgba_glyph(g, zoom):
    if zoom == 1:
        return g
    h, w = g.rgba.shape[:2]
    im = Image.fromarray(g.rgba)
    im = im.resize((max(1, int(round(w * zoom))), max(1, int(round(h * zoom)))), Image.Resampling.NEAREST)
    class G:
        pass
    ng = G()
    ng.rgba = np.array(im)
    ng.y_top = g.y_top * zoom
    return ng


def xor_overlap(a_ink: Image.Image, b_ink: Image.Image, ax, ay, bx, by):
    """Return (diff_count, union_count, overlay RGB) aligning a at (ax,ay) and b at (bx,by)."""
    # build common canvas
    aw, ah = a_ink.size
    bw, bh = b_ink.size
    x0 = min(ax, bx)
    y0 = min(ay, by)
    x1 = max(ax + aw, bx + bw)
    y1 = max(ay + ah, by + bh)
    W, H = int(x1 - x0) + 2, int(y1 - y0) + 2
    A = np.zeros((H, W), np.uint8)
    B = np.zeros((H, W), np.uint8)
    aa = np.array(a_ink)
    bb = np.array(b_ink)
    A[ay - y0:ay - y0 + ah, ax - x0:ax - x0 + aw] = aa
    B[by - y0:by - y0 + bh, bx - x0:bx - x0 + bw] = bb
    maskA = A > 40
    maskB = B > 40
    xor = np.logical_xor(maskA, maskB)
    union = np.logical_or(maskA, maskB)
    rgb = np.full((H, W, 3), 255, np.uint8)
    rgb[maskA & maskB] = (40, 40, 40)
    rgb[maskA & ~maskB] = (30, 90, 200)   # raster only = blue
    rgb[~maskA & maskB] = (200, 40, 40)   # font only = red
    return int(xor.sum()), int(union.sum()), Image.fromarray(rgb)


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    PROOFS.mkdir(parents=True, exist_ok=True)
    bases, marks = load_glyphs()
    ours = HBFace(TTF)
    noto = HBFace(NOTO)

    # ---- shape report ----
    lines_text = [
        ("ka+i", "ᨀᨗ"),
        ("ka+u", "ᨀᨘ"),
        ("ka+é", "ᨀᨙ"),
        ("ka+o", "ᨀᨚ"),
        ("ka+pepet", "ᨀᨛ"),
        ("ga+i", "ᨁᨗ"),
        ("nga+i", "ᨂᨗ"),
        ("ngka+i", "ᨃᨗ"),
        ("pa+u", "ᨄᨘ"),
        ("nra+u", "ᨋᨘ"),
        ("nyca+é", "ᨏᨙ"),
        ("ha+o", "ᨖᨚ"),
        ("mpa+é", "ᨇᨙ"),
        ("i alone", "ᨗ"),
        ("é alone", "ᨙ"),
        ("pallawa", "᨞"),
        ("real perétiwi", "ᨄᨙᨑᨙᨈᨗᨓᨗ"),
        ("real pulawengé", "ᨄᨘᨒᨓᨛᨂᨙ"),
        ("real tomarajaé", "ᨈᨚᨆᨑᨍᨕᨙ"),
        ("real sawérigad", "ᨔᨓᨙᨑᨗᨁᨉ"),
        ("real makurainé", "ᨆᨀᨘᨑᨕᨗᨊᨙ"),
        ("ka é ka", "ᨀᨙᨀ"),
    ]
    report = []
    report.append("Colliq Pujié shape tests (uharfbuzz, guessed script=bugi)")
    report.append(f"font {TTF}  upm={UPM} xHeight={XHEIGHT} ascent={ASCENT} descent=-{DESCENT}")
    limits = []
    for label, text in lines_text:
        sh = ours.shape(text)
        bits = "  ".join(f"{g['name']}:adv={g['x_advance']},dx={g['x_offset']},dy={g['y_offset']}" for g in sh)
        report.append(f"{label:18s} {text} -> {bits}")
        names = [g["name"] for g in sh]
        # checks
        if label == "ka+é":
            if names != ["uni1A19", "uni1A00"]:
                limits.append(f"ka+é expected [é, ka] got {names}")
        if label == "ka+i":
            if names != ["uni1A00", "uni1A17"]:
                limits.append(f"ka+i order {names}")
            if sh[1]["y_offset"] <= 0:
                limits.append("ka+i mark not above")
        if label == "ka+u":
            if sh[1]["y_offset"] >= 0:
                limits.append("ka+u mark not below")
        if label == "ka+o":
            if names != ["uni1A00", "uni1A1A"]:
                limits.append(f"ka+o order {names}")
    report.append("")
    report.append("Limits / notes:")
    report.append("- é (U+1A19) and o (U+1A1A) are spacing letters; HarfBuzz bugi shaper reorders é before the base. No GSUB in this font.")
    report.append("- i/u/pepet are GPOS marks (GDEF mark class). Combined-mark stacks (i+pepet) have no mkmk; rare in Buginese.")
    report.append("- Isolated marks get a dotted-circle (U+25CC) from the shaper.")
    report.append("- Letters with tall hooks (ga, pa, nga, nra) carry i/pepet at the hook tip, matching the v11b specimen core+gap rule.")
    _ka = TTFont(str(TTF))["hmtx"]["uni1A00"][0] / UPM
    report.append(f"- This hand is wide per letter (ka advance {_ka:.2f} em vs Noto ka ~0.68 em); the font is scaled so"
                  " real Lontara text runs ~0.46 em per character (LaGaligo Sureq 0.45, Noto 0.48) at the same CSS size.")
    report.append("- Contours: PostScript winding in the OTF (outers CCW, counters CW), reversed in the TTF;"
                  " nesting depth is measured by containment, so the sa/ha counters stay open under nonzero fill.")
    if limits:
        report.append("FAILED CHECKS:")
        report += [f"  * {x}" for x in limits]
    else:
        report.append("All automatic shape checks passed.")
    (PROOFS / "shape-report.txt").write_text("\n".join(report) + "\n")
    print("\n".join(report))

    # ---- glyph comparison sheet (v11b vs font) ----
    ZOOM = 4  # 1 specimen px = 4 proof px; x-height = 36*4 = 144
    scale = ZOOM * UPM / U   # px per em so that XHEIGHT maps to T*ZOOM px
    # T*ZOOM = 144; XHEIGHT/UPM * scale = 144 => scale = 144 * UPM / XHEIGHT = ZOOM * UPM / U
    # U = XHEIGHT/T, so UPM/U = UPM * T / XHEIGHT, *ZOOM = ZOOM * UPM * T / XHEIGHT
    # wait I want XHEIGHT * (scale/UPM) = T*ZOOM  => scale = T*ZOOM * UPM / XHEIGHT = ZOOM * UPM / U
    # U = XHEIGHT/T so UPM/U = UPM*T/XHEIGHT, *ZOOM = ZOOM*UPM*T/XHEIGHT. Yes.

    keys = BASE_KEYS + MARK_KEYS
    cols = 5
    cell_w, cell_h = 420, 420
    rows = (len(keys) + cols - 1) // cols
    W = 40 + cols * cell_w
    H = 140 + rows * cell_h
    sheet = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(sheet)
    d.text((24, 16), "Colliq Pujié  ·  glyph traces vs approved v11b rasters", font=F(28, True), fill=INK)
    d.text((24, 52), "Left / green: v11b raster (nearest ×4).  Right / cream: TTF via FreeType.  Overlay: black=both, blue=raster only, red=font only.",
           font=F(16), fill=MUTED)
    d.text((24, 74), f"x-height matched ({T} px × {ZOOM} = {int(T*ZOOM)} px).  Family Colliq Pujié  ·  OFL 1.1",
           font=F(16), fill=MUTED)

    xor_stats = {}
    for i, key in enumerate(keys):
        r, c = divmod(i, cols)
        x0 = 20 + c * cell_w
        y0 = 110 + r * cell_h
        # get raster
        g = bases.get(key) or marks.get(key)
        ink = rgba_to_ink(g.rgba)
        ink_z = ink.resize((ink.width * ZOOM, ink.height * ZOOM), Image.Resampling.NEAREST)
        # baseline in raster: row (T/2 - y_top) * ZOOM from top of ink image? ink is cropped to rgba, y=0 is top of crop.
        # font y=0 corresponds to specimen y = T/2, which is row (T/2 - y_top) in the rgba.
        rast_base = (T / 2 - g.y_top) * ZOOM
        # render font glyph (single cmap char)
        ch = chr(UNI[key])
        # for marks, shape may insert dotted circle — render the glyph id directly
        name = "pallawa" if key == "pallawa" else f"uni{UNI[key]:04X}"
        gid = ours.order.index(name)
        fimg, left, top = ours.render_glyph(gid, scale)
        # fimg is ink=255
        # glyph origin in font img: the bitmap's origin is at ( -left, top ) relative to top-left of bitmap,
        # and the origin (pen) is at baseline, x=0.
        # So baseline is such that top of bitmap is at baseline - top.
        # Place both so their baselines coincide, and raster left ink aligns with font left bearing?
        # Raster: left of rgba is x=0 of crop; ink starts at ink_stats x0, font LSB is ~52.
        # Font bitmap left is LSB in px = left (already in px).
        # Align baselines and the font origin x.
        # For raster, font origin x corresponds to crop x = x0_ink - LSB/U * ? 
        # font x = (x_crop - x0)*U + LSB; origin font x=0 is at crop x = x0 - LSB/U
        x0ink, y0ink, x1ink, y1ink = (lambda a: (int(np.where(a)[1].min()), int(np.where(a)[0].min()),
                                                   int(np.where(a)[1].max())+1, int(np.where(a)[0].max())+1))(np.array(ink) > 40)
        # font origin in raster-zoom coords:
        # crop x of origin = x0ink - LSB_BASE/U ; LSB_BASE=52 for bases. Easier: use font bounds.
        # Place font so its bitmap_left / baseline match a shared origin.
        # Place raster so font-x=0 is at origin_x, baseline at origin_y.
        origin_x = 16
        origin_y = 70 + int(rast_base) if key in BASE_KEYS else 200
        # For marks, y_top is not "crop relative to line centre" in the same way for font
        # because we reorigin marks. Don't try to share baseline with y_top for marks the same way —
        # just put raster and font side by side, plus a small overlay using tight bbox alignment (top-left of ink).

        d.rectangle((x0, y0, x0 + cell_w - 10, y0 + cell_h - 10), outline=(210, 200, 180))
        d.text((x0 + 8, y0 + 4), f"{key}  U+{UNI[key]:04X}", font=F(14, True), fill=INK)

        # left: raster
        rt = tint(ink_z, V11)
        # right: font
        ft = tint(fimg, OURS)
        # scale layout
        max_h = 200
        # paste raster
        rx, ry = x0 + 8, y0 + 28
        sheet.paste(rt, (rx, ry))
        fx, fy = x0 + 8 + rt.width + 8, y0 + 28
        # align font vertically to raster baseline for bases
        if key in BASE_KEYS or key == "pallawa":
            fy = ry + int(round(rast_base)) - top
        sheet.paste(ft, (fx, fy))

        # overlay under them, aligned by ink bbox (translation only)
        # align font ink to raster ink by matching baseline + left ink edge
        if key in BASE_KEYS or key == "pallawa":
            # raster ink top-left in overlay coords
            rax, ray = 0, 0
            # font bitmap position relative to raster top-left so baselines match
            # and font origin x corresponds to raster origin
            # font x=0 in raster-zoom px: 
            #   crop_x_origin = x0ink - (LSB / U) ; LSB = tt hmtx lsb
            lsb = ours.tt["hmtx"][name][1]
            # font x = (x_crop - x0ink)*U + lsb  => x_crop of font origin = x0ink - lsb/U
            origin_crop_x = x0ink - (lsb / U)
            f_ox = int(round(-origin_crop_x * ZOOM)) + left  # bitmap left relative to raster left
            f_oy = int(round(rast_base)) - top
            xor_n, uni_n, ov = xor_overlap(ink_z, fimg, 0, 0, f_ox, f_oy)
        else:
            # marks: align by tight ink bounding boxes (top-center)
            ra = np.array(ink_z) > 40
            fa = np.array(fimg) > 40
            rys, rxs = np.where(ra)
            fys, fxs = np.where(fa)
            # match bottom-center for i/e (sit above origin) and top-center for u
            if key == "u":
                rcx, rcy = 0.5 * (rxs.min() + rxs.max()), rys.min()
                fcx, fcy = 0.5 * (fxs.min() + fxs.max()), fys.min()
            else:
                rcx, rcy = 0.5 * (rxs.min() + rxs.max()), rys.max()
                fcx, fcy = 0.5 * (fxs.min() + fxs.max()), fys.max()
            f_ox = int(round(rcx - fcx))
            f_oy = int(round(rcy - fcy))
            xor_n, uni_n, ov = xor_overlap(ink_z, fimg, 0, 0, f_ox, f_oy)
        pct = 100.0 * xor_n / max(uni_n, 1)
        xor_stats[key] = (xor_n, uni_n, pct)
        # shrink overlay to fit remaining space
        oy = y0 + 28 + max(rt.height, 80) + 6
        room = (y0 + cell_h - 28) - oy
        ov2 = ov
        if ov.height > room and room > 20:
            s = room / ov.height
            ov2 = ov.resize((max(1, int(ov.width * s)), max(1, int(ov.height * s))), Image.Resampling.NEAREST)
        sheet.paste(ov2, (x0 + 8, oy))
        d.text((x0 + 8, y0 + cell_h - 26), f"xor {pct:.1f}%  ({xor_n}/{uni_n})", font=F(12),
               fill=RED if pct > 12 else MUTED)

    out1 = SHOTS / "font-proof-glyphs-v11b.png"
    sheet.save(out1)
    print("saved", out1, sheet.size)
    for k, (a, b, p) in xor_stats.items():
        print(f"  xor {k:8s} {p:5.1f}%  {a}/{b}")

    # ---- close-ups: ngka, pallawa, ga, da, nyca, ha, marks ----
    close_keys = ["ngka", "pallawa", "ga", "da", "nyca", "ha", "mpa", "nra", "i", "u", "eacute", "o", "e"]
    Z2 = 8
    scale2 = Z2 * UPM / U
    cc_w, cc_h = 520, 560
    cols2 = 5
    rows2 = (len(close_keys) + cols2 - 1) // cols2
    C = Image.new("RGB", (30 + cols2 * cc_w, 80 + rows2 * cc_h), PAPER)
    dc = ImageDraw.Draw(C)
    dc.text((20, 16), "Colliq Pujié close-ups  ·  v11b raster (left) vs TTF (right)  ·  ×8 nearest", font=F(24, True), fill=INK)
    for i, key in enumerate(close_keys):
        r, c = divmod(i, cols2)
        x0 = 16 + c * cc_w
        y0 = 64 + r * cc_h
        g = bases.get(key) or marks.get(key)
        ink = rgba_to_ink(g.rgba)
        ink_z = ink.resize((ink.width * Z2, ink.height * Z2), Image.Resampling.NEAREST)
        name = "pallawa" if key == "pallawa" else f"uni{UNI[key]:04X}"
        gid = ours.order.index(name)
        fimg, left, top = ours.render_glyph(gid, scale2)
        dc.rectangle((x0, y0, x0 + cc_w - 12, y0 + cc_h - 12), outline=(210, 200, 180))
        dc.text((x0 + 8, y0 + 6), key, font=F(18, True), fill=INK)
        rt = tint(ink_z, V11)
        ft = tint(fimg, OURS)
        # fit
        maxw = (cc_w - 24) // 2 - 8
        def fit(im, mw, mh):
            s = min(mw / im.width, mh / im.height, 1.0)
            if s < 1:
                return im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.Resampling.BILINEAR)
            return im
        rt2 = fit(rt, maxw, cc_h - 80)
        ft2 = fit(ft, maxw, cc_h - 80)
        C.paste(rt2, (x0 + 8, y0 + 36))
        C.paste(ft2, (x0 + 8 + maxw + 8, y0 + 36))
    out2 = SHOTS / "font-proof-closeups-v11b.png"
    C.save(out2)
    print("saved", out2, C.size)

    # ---- composed syllables + real lines vs Noto ----
    syllables = [
        ("ka+i", "ka", [("i", marks["i"])], "ᨀᨗ"),
        ("ka+u", "ka", [("u", marks["u"])], "ᨀᨘ"),
        ("ka+é", "ka", [("eacute", marks["eacute"])], "ᨀᨙ"),
        ("ka+o", "ka", [("o", marks["o"])], "ᨀᨚ"),
        ("ka+e", "ka", [("e", marks["e"])], "ᨀᨛ"),
        ("ga+i", "ga", [("i", marks["i"])], "ᨁᨗ"),
        ("ngka+i", "ngka", [("i", marks["i"])], "ᨃᨗ"),
        ("nra+u", "nra", [("u", marks["u"])], "ᨋᨘ"),
        ("nyca+é", "nyca", [("eacute", marks["eacute"])], "ᨏᨙ"),
        ("ha+o", "ha", [("o", marks["o"])], "ᨖᨚ"),
        ("mpa+é", "mpa", [("eacute", marks["eacute"])], "ᨇᨙ"),
        ("pa+u", "pa", [("u", marks["u"])], "ᨄᨘ"),
    ]
    Zs = 3
    scale_s = Zs * UPM / U
    # also a Noto scale that matches x-height: Noto sxHeight=536
    noto_x = noto.tt["OS/2"].sxHeight or 536
    scale_n = (T * Zs) * noto.upm / noto_x

    SW, row_h = 1800, 260
    n_rows = len(syllables) + 8
    S = Image.new("RGB", (SW, 120 + n_rows * row_h + 400), PAPER)
    ds = ImageDraw.Draw(S)
    y = 16
    ds.text((24, y), "Colliq Pujié  ·  composed syllables vs v11b specimen  ·  and real lines vs Noto", font=F(26, True), fill=INK)
    y += 36
    ds.text((24, y), "Green = v11b compose(). Cream = Colliq Pujié TTF + HarfBuzz. Blue = Noto Sans Buginese + HarfBuzz.  x-heights matched.", font=F(16), fill=MUTED)
    y += 40

    def band(label, img, x, y0, bg, edge=None):
        t = img if img.mode == "RGB" else tint(img, bg)
        ds.rectangle((x - 4, y0 - 4, x + t.width + 4, y0 + t.height + 4), fill=bg, outline=edge)
        S.paste(t, (x, y0))
        ds.text((x, y0 + t.height + 6), label, font=F(12), fill=MUTED)
        return t.height

    for label, bkey, mk, text in syllables:
        ds.text((24, y), label, font=F(18, True), fill=INK)
        rast, rbase = compose_raster(bases[bkey], mk, Zs)
        ft_img, sh, fbase = ours.render_text(text, scale_s, pad=10)
        nt_img, nsh, nbase = noto.render_text(text, scale_n, pad=10)
        # align by baseline
        h1 = band("v11b", rast, 200, y, V11, (140, 180, 140))
        h2 = band("Colliq Pujié", tint(ft_img, OURS), 200 + rast.width + 30, y, OURS, (214, 168, 70))
        h3 = band("Noto", tint(nt_img, NOTO_BG), 200 + rast.width + 30 + ft_img.width + 30, y, NOTO_BG, (160, 180, 210))
        y += max(h1, h2, h3, 80) + 36

    y += 10
    ds.line((24, y, SW - 24, y), fill=(200, 190, 170))
    y += 12
    ds.text((24, y), "Real I La Galigo words  (Colliq Pujié cream  ·  Noto blue)", font=F(20, True), fill=INK)
    y += 36
    real = [
        ("perétiwi", "ᨄᨙᨑᨙᨈᨗᨓᨗ"),
        ("pulawengé", "ᨄᨘᨒᨓᨛᨂᨙ"),
        ("tomarajaé", "ᨈᨚᨆᨑᨍᨕᨙ"),
        ("sawérigad", "ᨔᨓᨙᨑᨗᨁᨉ"),
        ("makurainé", "ᨆᨀᨘᨑᨕᨗᨊᨙ"),
        ("alphabet + pallawa", "ᨀᨁᨂᨃᨄᨅᨆᨇᨈᨉᨊᨋᨌᨍᨎᨏᨐᨑᨒᨓᨔᨕᨖ᨞"),
    ]
    scale_line = 2.2 * UPM / U
    scale_line_n = (T * 2.2) * noto.upm / noto_x
    for label, text in real:
        ds.text((24, y), label, font=F(16, True), fill=INK)
        ft_img, sh, fbase = ours.render_text(text, scale_line, pad=8)
        nt_img, nsh, nbase = noto.render_text(text, scale_line_n, pad=8)
        h2 = band("Colliq Pujié", tint(ft_img, OURS), 220, y, OURS, (214, 168, 70))
        h3 = band("Noto", tint(nt_img, NOTO_BG), 220, y + h2 + 22, NOTO_BG, (160, 180, 210))
        y += h2 + h3 + 50

    # crop to used height
    S = S.crop((0, 0, SW, min(S.height, y + 30)))
    out3 = SHOTS / "font-proof-testpage.png"
    S.save(out3)
    print("saved", out3, S.size)
    # also copy into proofs/
    for src in (out1, out2, out3):
        dest = PROOFS / src.name
        Image.open(src).save(dest)
        print("copied", dest)

    (PROOFS / "xor-stats.json").write_text(json.dumps(
        {k: {"xor": a, "union": b, "pct": round(p, 2)} for k, (a, b, p) in xor_stats.items()},
        indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
