"""Capture the public MotoVsem homepage for a LOCAL, non-interactive visual demo.
Run from the repo with Python 3.10+ and Playwright installed. No login, checkout,
or real-site interaction is reproduced; only a PNG and search-box coordinates.
"""
import json
import struct
from pathlib import Path
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parent
DEST=ROOT/"local_snapshot"

def main():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Install Playwright first: python -m pip install playwright")
        return 1
    with sync_playwright() as p:
        browser=None
        for channel in ("msedge","chrome"):
            try:
                browser=p.chromium.launch(channel=channel,headless=False)
                break
            except Exception:
                pass
        if browser is None:
            print("Edge/Chrome not found. Use a manual full-page PNG in /motovsem-snapshot.")
            return 1
        try:
            context=browser.new_context(viewport={"width":1440,"height":900},device_scale_factor=1,locale="cs-CZ")
            page=context.new_page()
            page.goto("https://www.motovsem.cz/",wait_until="domcontentloaded",timeout=60000)
            print("Public homepage opened in a fresh browser. Do not sign in.")
            print("Dismiss cookie dialog if desired; scroll to load images, then return to top.")
            input("Press Enter HERE in the terminal when the homepage is ready: ")
            u=urlsplit(page.url)
            if u.scheme!="https" or u.hostname not in ("www.motovsem.cz","motovsem.cz") or u.path not in ("","/"):
                print("Capture cancelled: return to the public homepage first.")
                return 1
            page.evaluate("window.scrollTo(0,0)")
            page.wait_for_timeout(800)
            box=page.evaluate("""() => {
              const items=[...document.querySelectorAll('input')].map(e=>{
                const r=e.getBoundingClientRect();
                const tag=[e.type,e.name,e.id,e.placeholder,e.getAttribute('aria-label'),e.title].join(' ').toLowerCase();
                const s=getComputedStyle(e);
                if(r.width<100||r.height<15||r.top<0||r.top>850||s.visibility==='hidden'||s.display==='none')return null;
                if(!(/search|hled|vyhled|query/.test(tag)||e.name==='q'))return null;
                return {x:r.x,y:r.y+window.scrollY,w:r.width,h:r.height,score:(e.type==='search'?20:0)+(/hled|vyhled/.test(tag)?20:0)+Math.min(r.width,1000)/100};
              }).filter(Boolean).sort((a,b)=>b.score-a.score);
              return items[0]||null;
            }""")
            png=page.screenshot(full_page=True,animations="disabled",timeout=60000)
            w,h=struct.unpack(">II",png[16:24])
            DEST.mkdir(exist_ok=True)
            (DEST/"home.png").write_bytes(png)
            (DEST/"geometry.json").write_text(json.dumps({"width":w,"height":h,"box":box}),encoding="utf-8")
            print("Saved local_snapshot/home.png.")
            if not box: print("Search box not detected. Mark its area manually in the local preview.")
            print("Open http://127.0.0.1:8765/motovsem-snapshot after starting SOCIAI.")
        finally:
            browser.close()
    return 0
if __name__=="__main__":
    raise SystemExit(main())
