"""Render a release specimen PNG for a font (Chrome shaping via Playwright). usage: specimen.py spec.json out.png"""
import sys, json, html, asyncio, pathlib
from playwright.async_api import async_playwright
spec = json.load(open(sys.argv[1], encoding='utf-8')); out = sys.argv[2]
import base64
font = 'data:font/otf;base64,' + base64.b64encode(pathlib.Path(spec['font']).read_bytes()).decode()
rows = ''.join(
    f'<section><h2>{html.escape(r["label"])}</h2><div class="s" style="font-size:{r["size"]}px">{html.escape(r["text"])}</div>'
    + (f'<p class="lat">{html.escape(r["latin"])}</p>' if r.get('latin') else '') + '</section>' for r in spec['rows'])
page = f"""<!doctype html><meta charset=utf-8><style>
@font-face {{ font-family: SpecFont; src: url("{font}"); }}
body {{ margin:0; padding:56px 64px; width:1472px; background:#f6efe0; color:#1c140c; font-family: "Source Serif 4", Georgia, serif; }}
h1 {{ font-size:46px; margin:0 0 6px; }} .meta {{ font:16px/1.5 system-ui, sans-serif; color:#5c4a38; margin:0 0 28px; }}
section {{ border-top:1px solid #d8c8a8; padding:16px 0 10px; }}
h2 {{ font:600 13px system-ui, sans-serif; letter-spacing:.12em; text-transform:uppercase; color:#8a6a45; margin:0 0 6px; }}
.s {{ font-family: SpecFont, sans-serif; line-height:{spec.get('lh',1.9)}; word-spacing:.12em; overflow-wrap:anywhere; }}
.lat {{ font:italic 15px Georgia, serif; color:#5c4a38; margin:2px 0 0; }}
footer {{ border-top:1px solid #d8c8a8; padding-top:14px; font:13px system-ui, sans-serif; color:#5c4a38; }}
</style><h1>{html.escape(spec['title'])}</h1><p class=meta>{html.escape(spec['meta'])}</p>{rows}<footer>{html.escape(spec['footer'])}</footer>"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={'width': 1600, 'height': 900})
        await pg.set_content(page)
        st = await pg.evaluate("async (t) => { const r = await document.fonts.load('40px SpecFont', t); await document.fonts.ready; return r.map(f => f.status); }", spec['rows'][0]['text'])
        print('faces', st)
        await pg.wait_for_timeout(500)
        ok = await pg.evaluate("document.fonts.check('40px SpecFont', " + json.dumps(spec['rows'][0]['text'][:2]) + ")")
        await pg.screenshot(path=out, full_page=True); await b.close(); print('saved', out, 'font loaded:', ok)
asyncio.run(main())
