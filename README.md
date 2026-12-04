# Colliq Pujié

A Lontara (Unicode Buginese) handwriting font traced from the hand in Colliq Pujié’s I La Galigo manuscript,
**NBG-Boeg 188** (Leiden University Libraries, scans under Public Domain Mark 1.0).

- Family **Colliq Pujie** (display name *Colliq Pujié*), PostScript `ColliqPujie-Regular`, version 1.002
- License: **SIL Open Font License 1.1** (`OFL.txt`), Reserved Font Name “Colliq Pujie”
- Copyright 2026 Johannes Wendy Rostandy / Peterpan Corp
- Default Lontara typeface on [ilagaligo.com](https://ilagaligo.com/) (since site v95, 2026-12-01)

![specimen](ColliqPujie-specimen.png)

## Files

| File | Use |
|---|---|
| `fonts/ColliqPujie-Regular.ttf` | TrueType outlines (desktop, apps) |
| `fonts/ColliqPujie-Regular.otf` | CFF outlines, same glyphs, metrics and GPOS |
| `fonts/ColliqPujie-Regular.woff2` | web font; byte-identical to the file served by ilagaligo.com |
| `ColliqPujie-specimen.png` | specimen (rendered in Chrome from the OTF) |
| `proofs/` | glyph sheet, close-ups, test page, hole check, HarfBuzz shape report |
| `source/` | build, hole verification, proof and specimen scripts |

## Coverage

U+1A00–U+1A1B (23 consonants, vowel signs i, u, é, o, pepet), U+1A1E pallawa, U+25CC dotted circle, space: 32 encoded glyphs, plus the unencoded ligature `uni1A0E.i` (nya + i).
U+1A1F (end of section) is not drawn yet; on the web, give a fallback such as Noto Sans Buginese:

```css
@font-face {
  font-family: "Colliq Pujie";
  src: url("ColliqPujie-Regular.woff2") format("woff2");
  unicode-range: U+1A00-1A1E, U+25CC;
}
.lontara { font-family: "Colliq Pujie", "Noto Sans Buginese", sans-serif; }
```

## Shaping notes (HarfBuzz / USE, script `bugi`)

- i (U+1A17), u (U+1A18) and pepet (U+1A1B) are zero-width marks placed with GPOS `mark` (mark-to-base);
  each base has its own top/bottom anchor taken from the manuscript strokes. Tall hooks (ga, pa, nga, nra) carry
  the upper mark at the hook tip.
- nya + i (U+1A0E U+1A17) is a GSUB `ccmp` ligature to `uni1A0E.i`, the 1.000 nya glyph with its baked-in i-dot.
  No separate i mark is emitted. Plain nya and nya with any other vowel stay on the 1.001 dot-free glyph.
- é (U+1A19) and o (U+1A1A) are spacing vowel signs. The shaper moves é in front of its consonant; o follows it.
- There is no `mkmk`: stacking two marks on one base is not handled specially (rare in Lontara).
- A mark with no base gets the dotted circle (U+25CC) from the shaper.
- The hand is wide per letter (ka is 1.38 em) but the letters are short and flat, so running text averages about
  0.46 em per character, close to LaGaligo Sureq (0.45) and Noto Sans Buginese (0.48) at the same size.
  Line height 1.85 or more keeps the tall hooks and the u marks of adjacent lines apart.

## How it was made

1. The glyphs are the approved **v11b** specimen set from `scripts/font_specimen.py` in the I La Galigo site
   repository (commit 52521df), cut from the NBG-Boeg 188 scans. ngka is the v11b left-joined 4° wedge.
2. Each glyph raster is upsampled 12× (cubic) and thresholded at 50 % alpha, so stroke weight matches the
   manuscript (earlier builds traced at a lower alpha and came out 8–36 % too heavy, which closed the counters).
   Pinholes smaller than about 0.4 % of the ink area are filled; dust under 4 px is dropped.
3. Outlines are traced with potrace. Contour nesting depth is measured by containment, so outer contours and
   counters (holes) get opposite winding: OTF outers counter-clockwise and counters clockwise; TTF reversed, as
   each format expects. Under the nonzero fill rule the counters of sa (1) and ha (2) stay open.
4. x-height 390 units (UPM 1000), ascent 1610, descent −980. GPOS anchors come from each glyph’s ink core.

## Verification (2026-12-01)

- `source/verify_holes.py`: hole count of every glyph in the source raster vs the FreeType render of the TTF and
  OTF: **0 mismatches** (sa 1/1, ha 2/2); contour signs as above (`proofs/hole-check.json`).
- OpenType Sanitizer (OTS): TTF, OTF, WOFF2 all pass.
- HarfBuzz matrix, all 23 consonants × the 5 vowel signs (115 cases) in both TTF and OTF: **0 failures**.
  i/u/pepet are zero-width and attached; é is reordered before the base; o spaces after it. Marks clear
  the base ink by 72–104 units above and 44–66 units below (`proofs/mark-matrix.txt`).
- `source/proof_page.py`: 21 named HarfBuzz cases (hooks, ngka, nyca, isolated marks, real words); all pass
  (`proofs/shape-report.txt`).
- Chrome 156: ka+i and ka+u ink extents match HarfBuzz for the TTF, the OTF and the live WOFF2.

## Build

```
pip install --target /workspace/fontlibs fonttools uharfbuzz freetype-py potracer opencv-python-headless numpy pillow opentype-sanitizer
export BOOK_ILAGALIGO=/path/to/book-ilagaligo   # checkout of the site repo (specimen glyph sources)
PYTHONPATH=/workspace/fontlibs python3 source/build_font.py
PYTHONPATH=/workspace/fontlibs python3 source/verify_holes.py fonts/ColliqPujie-Regular.ttf fonts/ColliqPujie-Regular.otf proofs/hole-check.json
PYTHONPATH=/workspace/fontlibs python3 source/proof_page.py
python3 source/specimen.py source/specimen-colliq.json ColliqPujie-specimen.png   # needs playwright + chromium
```

## Changelog

- **1.002** (2026-12-04): *nya* + *i* (ᨎᨗ) ligates to the 1.000 *nya* glyph, which already carries the thin baked-in i-dot, and emits no separate i mark. 1.001 had removed that leftover contour from the base and then placed the generic heavy U+1A17 mark on *nya*, which looked too thick. Plain *nya* and *nya* with u / é / o / pepet stay on the 1.001 dot-free glyph. The i mark on every other consonant is unchanged (it was already the same in 1.000 and 1.001). Future rebuilds produce `uni1A0E.i` from the unstripped *nya* raster and add the `ccmp` ligature in `source/build_font.py`. The surgical patch used for 1.002 is `source/fix_nya_i_liga.py`.
- **1.001** (2026-12-03): Removed a leftover *i* dot that had been traced into *nya* (U+1A0E). The v11b source pick is a nya+i crop (`nya__1A0E-1A17__50_19_002.png`); `keep_all_crop` kept the mark, so 1.000 drew it as a third contour above the body and placed the GPOS top anchor off that ink. Only that contour and the *nya* top anchor (774 → 447) changed; advance, sidebearings, and every other glyph are unchanged. Future rebuilds strip the leftover mark in `source/build_font.py` before tracing. The surgical patch used for 1.001 is `source/fix_nya_dot.py`.

## About the name and the claim

Retna Kencana Colliq Pujié Arung Pancana Toa compiled NBG-Boeg 188 (UNESCO Memory of the World says it “has been
written by Colliq Pujié”; Leiden’s 2017 announcement says it was transcribed “by order of Colliq Pujié”).
Accurate wording: *the first Lontara font we can find that is traced from the hand in Colliq Pujié’s I La Galigo
manuscript, NBG-Boeg 188*. It is not the first Lontara font, and not the first handwritten-style one.
