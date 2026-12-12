import asyncio, sys
from playwright.async_api import async_playwright
URL = "file:///workspace/work/contextcon/web/index.html"
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(URL); await pg.wait_for_timeout(800)
        await pg.screenshot(path="media/shots/01-overview.png")
        await pg.evaluate("window.scrollTo(0, document.querySelector('#fvr').previousElementSibling.getBoundingClientRect().top + window.scrollY - 64)"); await pg.wait_for_timeout(300)
        await pg.screenshot(path="media/shots/02-first-vs-repeat.png")
        await pg.evaluate("window.scrollTo(0, document.querySelector('#base').previousElementSibling.getBoundingClientRect().top + window.scrollY - 64)"); await pg.wait_for_timeout(300)
        await pg.screenshot(path="media/shots/03-baselines.png")
        await pg.evaluate("document.querySelector('#trace').scrollIntoView()"); await pg.wait_for_timeout(300)
        await pg.screenshot(path="media/shots/04-trace-top.png")
        # open a few trace events
        await pg.evaluate("document.querySelectorAll('#stages .stage')[1].querySelectorAll('details').forEach((d,i)=>{if(i>=5&&i<7)d.open=true}); document.querySelectorAll('#stages .stage')[1].scrollIntoView()")
        await pg.wait_for_timeout(300); await pg.screenshot(path="media/shots/05-trace-solver.png")
        await pg.evaluate("const s=document.querySelectorAll('#stages .stage')[2]; s.querySelectorAll('details')[3].open=true; s.scrollIntoView()")
        await pg.wait_for_timeout(300); await pg.screenshot(path="media/shots/06-trace-curator.png")
        await pg.evaluate("const s=document.querySelectorAll('#stages .stage')[3]; s.querySelectorAll('details')[2].open=true; s.scrollIntoView()")
        await pg.wait_for_timeout(300); await pg.screenshot(path="media/shots/07-trace-reuse.png")
        await pg.evaluate("document.querySelectorAll('#stages .stage')[4].scrollIntoView()")
        await pg.wait_for_timeout(300); await pg.screenshot(path="media/shots/08-replies.png")
        await pg.evaluate("document.querySelector('#tickets').scrollIntoView()"); await pg.wait_for_timeout(300)
        await pg.screenshot(path="media/shots/09-tickets.png")
        await pg.evaluate("location.hash='tickets/T-106'"); await pg.wait_for_timeout(900)
        await pg.screenshot(path="media/shots/10-reopened.png")
        await pg.evaluate("document.querySelector('#curation').scrollIntoView()"); await pg.wait_for_timeout(300)
        await pg.screenshot(path="media/shots/11-curation.png")
        await pg.evaluate("window.scrollBy(0,600)"); await pg.wait_for_timeout(300)
        await pg.screenshot(path="media/shots/12-curation-2.png")
        await pg.goto(URL); await pg.wait_for_timeout(500)
        await pg.screenshot(path="media/shots/full.png", full_page=True)
        print("errors:", errs)
        await b.close()
asyncio.run(main())
