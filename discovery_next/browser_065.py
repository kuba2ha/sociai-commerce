"""0.6.5 browser smoke of both design alternatives (A: search overlay, B: advisor). Optional tool.

Needs Playwright (not a project dependency) and the synthetic demo database. Starts its own
loopback server with learning and events off; nothing leaves the computer. Screenshots and
report.json go to data/discovery-next/screenshots/065/ (ignored by Git).

  python -m discovery_next.browser_065 --channel msedge

Assertions check behaviour and basic accessibility only; they are not owner acceptance.
"""
import argparse
import json
import re
import sys
import threading
import time
from pathlib import Path

from . import DATA, adaptive, demo, knowledge, server
from .search import Index

SHOTS = DATA / "screenshots" / "065"
VIEWPORTS = {"desktop": (1440, 900), "mobile": (390, 844)}
PASSING = (("Mrznou mi prsty na motorce", True), ("Vyklopna helma do 3000", True),
           ("Chci komunikovat se čtyřmi kamarády", True), ("Hledám boty velikost 44 do 4000 Kč", True),
           ("Pračka", False), ("Nechci rukavice z pravé kůže", True))
OWN_HELMET = "SYN Brisel BS-000001"

# Contrast, names and target size of visible controls, horizontal overflow (light DOM).
AUDIT = """() => {
  const nodes = [...document.body.querySelectorAll('*')];
  const rgb = value => (value.match(/[\\d.]+/g) || []).map(Number);
  const lum = ([r, g, b]) => [r, g, b].map(c => c / 255)
    .map(c => c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
    .reduce((sum, c, i) => sum + c * [0.2126, 0.7152, 0.0722][i], 0);
  const background = node => {
    for (; node; node = node.parentElement) {
      const c = rgb(getComputedStyle(node).backgroundColor);
      if (c.length === 3 || c[3] > 0.5) return c;
    }
    return [255, 255, 255];
  };
  const visible = node => node.checkVisibility() && node.getBoundingClientRect().width > 1;
  const covered = node => node.closest('#main, .foot, .announce') && document.body.classList.contains('ov-open');
  const low = [], unnamed = [], small = [];
  for (const node of nodes) {
    if (!visible(node) || node.closest('.sr, .skip, option, svg') || covered(node)) continue;
    const text = [...node.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent.trim()).join('');
    const style = getComputedStyle(node);
    if (text) {
      const a = lum(rgb(style.color)), b = lum(background(node));
      const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
      const large = parseFloat(style.fontSize) >= 24 || (parseFloat(style.fontSize) >= 18.6 && style.fontWeight >= 700);
      if (ratio < (large ? 3 : 4.5)) low.push(text.slice(0, 30) + ' ' + ratio.toFixed(2));
    }
    if (node.matches('button, input, select, a[href]')) {
      const name = node.getAttribute('aria-label') || node.textContent.trim() || (node.labels && node.labels.length)
        || node.getAttribute('placeholder');
      if (!name) unnamed.push(node.outerHTML.slice(0, 60));
      const target = node.matches('input[type=checkbox]') ? node.closest('label') : node.matches('.prod-open') ? node.closest('.prod') : node;
      const box = (target || node).getBoundingClientRect();
      // WCAG 2.5.8 exception: a link inside a sentence of text.
      const inline = node.matches('a[href]') && node.parentElement.matches('p') && node.parentElement.textContent.trim() !== node.textContent.trim();
      if (!inline && (box.height < 24 || box.width < 24)) small.push(node.outerHTML.slice(0, 60));
    }
  }
  const width = document.documentElement.clientWidth;
  const wide = nodes.filter(n => visible(n) && !n.closest('.sr, .skip, .cats') && n.getBoundingClientRect().right > width + 1)
    .map(n => n.tagName + '.' + n.className).slice(0, 5);
  return {contrast: low.slice(0, 8), unnamed: unnamed.slice(0, 5), small: small.slice(0, 8), wide,
          scroll: document.documentElement.scrollWidth - width};
}"""


class Check:
    def __init__(self, page, shots, prefix):
        self.page, self.shots, self.prefix = page, shots, prefix
        self.passed, self.failed, self.taken = [], [], []

    def that(self, name, condition, detail=""):
        (self.passed if condition else self.failed).append(name if condition else f"{name} {detail}".strip())
        if not condition:
            print("  FAIL", self.prefix, name, detail, flush=True)

    def audit(self, name):
        report = self.page.evaluate(AUDIT)
        self.that(name + ": bez vodorovného přetečení", report["scroll"] <= 0 and not report["wide"], json.dumps(report["wide"]))
        self.that(name + ": kontrast textu AA", not report["contrast"], json.dumps(report["contrast"], ensure_ascii=False))
        self.that(name + ": ovládací prvky mají název", not report["unnamed"], json.dumps(report["unnamed"]))
        self.that(name + ": cíle alespoň 24 px", not report["small"], json.dumps(report["small"]))

    def shot(self, name):
        path = self.shots / f"{self.prefix}-{name}.png"
        self.page.wait_for_timeout(150)
        self.page.screenshot(path=str(path))
        self.taken.append(str(path))

    def text(self, selector):
        return self.page.locator(selector).last.inner_text()


def _prices(page, scope):
    values = page.locator(scope + " .price > span:first-child").all_inner_texts()
    return [int(re.sub(r"\D", "", v)) for v in values if re.search(r"\d", v)]


def variant_a(c, requests):
    page = c.page
    c.shot("00-obchod")
    c.audit("obchod")
    page.click("#q")
    page.locator(".overlay .examples").wait_for()
    c.that("A: nápověda po kliknutí do hledání", page.locator(".overlay .examples button").count() >= 4)
    c.shot("01-napoveda")
    page.fill("#q", "helm")
    page.locator(".ov-sugg").first.wait_for()
    c.that("A: našeptávač během psaní", page.locator(".ov-sugg").count() >= 1)

    def ask(query):
        page.fill("#q", query)
        page.press("#q", "Enter")
        page.wait_for_function("q => document.querySelector('.overlay .lead') && !document.querySelector('.overlay.loading')", arg=query)
        page.wait_for_timeout(120)

    # 1. Fog on an owned helmet: tips, own model, optional new helmet.
    ask("Mlží se mi plexi na helmě")
    c.that("A mlžení: rady místo nákupu", page.locator(".overlay .tips li").count() == 3)
    c.that("A mlžení: žádné výrobky v první odpovědi", page.locator(".overlay .prod").count() == 0)
    c.that("A mlžení: pole pro vlastní helmu", page.locator(".overlay .owned-form input").is_visible())
    c.shot("02-mlzeni")
    c.audit("mlžení")
    page.fill(".overlay .owned-form input", OWN_HELMET)
    page.click(".overlay .owned-form button")
    page.locator(".owned-result.found").wait_for()
    c.that("A mlžení: vlastní helma ověřena z katalogu", "Pinlock" in c.text(".owned-result"))
    c.that("A mlžení: dotaz s owned", any("owned=" in r for r in requests))
    c.shot("03-mlzeni-vlastni-helma")
    page.locator(".overlay .adv-actions .btn-secondary").click()
    page.locator(".overlay .prod-hero").wait_for()
    c.that("A mlžení: nová helma jen s Pinlockem v balení", "Pinlock" in c.text(".overlay .prod-hero .evidence"))
    c.shot("04-mlzeni-nova-helma")

    # 2. Highway + glasses: verified part, unverified part, budget, explicit acceptance.
    ask("Chci helmu na dálnici a nosím brýle")
    c.that("A dálnice: ověřeno vs. neověřeno odděleně", page.locator(".overlay .split .ev.ok").count() >= 1
           and page.locator(".overlay .split .ev.no").count() >= 1)
    c.that("A dálnice: částečné shody označené", page.locator(".overlay .row3 .prod").count() == 3
           and page.locator(".overlay .row3 .ev.no").count() == 3)
    c.that("A dálnice: nic se nevydává za výsledek", page.locator(".ov-foot").count() == 0)
    c.that("A dálnice: otázka na rozpočet", page.locator(".overlay .budget button").count() >= 1)
    c.shot("05-dalnice")
    c.audit("dálnice")
    page.locator(".overlay .budget button").filter(has_text="5 000").click()
    page.wait_for_function("() => [...document.querySelectorAll('.overlay .cond')].some(n => n.textContent.includes('5 000'))")
    c.that("A dálnice: rozpočet zachován, dálnice dál neověřena", page.locator(".overlay .split").count() == 1
           and all(p <= 5000 for p in _prices(page, ".overlay .row3")))
    c.that("A dálnice: rozpočet poslán jako filtr", any("price_max=5000" in r for r in requests))
    c.shot("06-dalnice-rozpocet")
    page.locator(".overlay .adv-actions .btn-secondary").click()
    page.locator(".ov-foot .btn").wait_for()
    c.that("A dálnice: po souhlasu ověřené výsledky", page.locator(".overlay .prod-hero").count() == 1
           and "neověřujeme" not in c.text(".overlay .ov-main"))
    c.shot("07-dalnice-po-souhlasu")

    # 3. Rain: a small verified selection per type, waterproof only on request.
    ask("Chci jezdit v dešti")
    titles = page.locator(".overlay .group .adv-title > span:first-child").all_inner_texts()
    c.that("A déšť: výběr bez dotazníku", len(titles) >= 3 and titles[0] == "Pláštěnky a nepromoky", str(titles))
    c.that("A déšť: voděodolné ≠ nepromokavé", "Voděodolné není nepromokavé" in c.text(".overlay .lead"))
    c.shot("08-dest")
    c.audit("déšť")
    page.locator(".overlay .adv-actions button", has_text="Jen nepromokavé").click()
    page.wait_for_function("() => document.querySelector('.overlay .lead').textContent.includes('jen nepromokavé')")
    c.that("A déšť: jen nepromokavé", all(t == "Nepromokavé" for t in page.locator(".overlay .group .ev.ok span").all_inner_texts()))
    c.shot("09-dest-nepromokave")

    # 4. Explicit male OR female: two groups, full union list.
    ask("Pánská nebo dámská bunda")
    groups = page.locator(".overlay .groups.two .group .adv-title > span:first-child").all_inner_texts()
    c.that("A pohlaví: dvě skupiny bez vynucené volby", groups == ["Pánské", "Dámské"], str(groups))
    c.shot("10-pohlavi")
    c.audit("pohlaví")
    page.click(".ov-foot .btn")
    page.locator("#results-title").wait_for()
    c.that("A pohlaví: všech 20 v seznamu", c.text("#results-title").startswith("20 "))
    page.select_option(".results-tools select", "price_asc")
    page.wait_for_function("() => document.querySelectorAll('.results .grid .prod').length > 0 && !document.querySelector('#results-host[aria-busy]')")
    page.wait_for_timeout(200)
    prices = _prices(page, ".results .grid")
    c.that("A pohlaví: řazení podle ceny nad sjednocením", prices == sorted(prices) and len(prices) >= 10, str(prices[:6]))
    c.shot("11-vsechny-vysledky")
    c.audit("všechny výsledky")
    page.click(".results .back")
    page.locator(".overlay .lead").wait_for()
    c.that("A: zpět na doporučení", page.locator(".overlay").is_visible())

    # 5. The six passing owner sentences still answer with products (or none for Pračka).
    for query, products in PASSING:
        ask(query)
        shown = page.locator(".overlay .prod").count()
        c.that(f"A předchozí: {query}", (shown >= 1) == products, str(shown))
    c.shot("12-boty-44")
    page.keyboard.press("Escape")
    c.that("A: Esc zavře panel", page.locator(".overlay").is_hidden())


def variant_b(c, requests):
    page = c.page
    c.shot("00-obchod")
    c.audit("obchod")
    page.click("#launcher")
    page.locator(".msg.bot .chip-row").wait_for()
    c.that("B: přivítání s příklady", page.locator(".msg.bot .chip-btn").count() == 4)
    c.shot("01-poradce")

    def ask(query, where="#q"):
        count = page.locator(".msg.bot:not(.typing)").count()
        if where == "#q" and not page.locator("#q").is_visible():
            where = "#message"
        page.fill(where, query)
        page.press(where, "Enter")
        page.wait_for_function("n => document.querySelectorAll('.msg.bot:not(.typing)').length > n", arg=count)
        page.wait_for_timeout(120)

    def click(locator):
        count = page.locator(".msg.bot:not(.typing)").count()
        locator.click()
        page.wait_for_function("n => document.querySelectorAll('.msg.bot:not(.typing)').length > n", arg=count)
        page.wait_for_timeout(120)

    last = lambda: page.locator(".msg.bot:not(.typing)").last
    ask("Mlží se mi plexi na helmě", "#message")
    c.that("B mlžení: rady", last().locator(".tips li").count() == 3)
    c.that("B mlžení: poradce čeká na model helmy", page.locator("#pending").is_visible())
    c.shot("02-mlzeni")
    c.audit("mlžení")
    ask(OWN_HELMET, "#message")
    c.that("B mlžení: vlastní helma ověřena", last().locator(".owned-result.found").count() == 1)
    c.that("B mlžení: zpráva zákazníka v konverzaci", OWN_HELMET in page.locator(".msg.user").last.inner_text())
    c.shot("03-mlzeni-vlastni-helma")
    click(last().locator(".adv-actions .btn-secondary"))
    c.that("B mlžení: nová helma v odpovědi", last().locator(".in-answer .prod").count() >= 1)
    c.that("B mlžení: volba jako zpráva zákazníka", "novou helmu" in page.locator(".msg.user").last.inner_text())
    c.shot("04-mlzeni-nova-helma")

    ask("Chci helmu na dálnici a nosím brýle", "#message")
    c.that("B dálnice: ověřeno vs. neověřeno", last().locator(".split .ev.no").count() == 1)
    c.that("B dálnice: částečné shody označené", last().locator(".stack .ev.no").count() == 3)
    c.shot("05-dalnice")
    c.audit("dálnice")
    click(last().locator(".budget button").filter(has_text="5 000"))
    c.that("B dálnice: rozpočet zachován", all(p <= 5000 for p in _prices(page, ".msg.bot:not(.typing):last-child .stack")))
    c.shot("06-dalnice-rozpocet")
    click(last().locator(".adv-actions .btn-secondary"))
    c.that("B dálnice: po souhlasu ověřené výsledky", last().locator(".in-answer .prod").count() >= 1)
    c.shot("07-dalnice-po-souhlasu")

    ask("Chci jezdit v dešti", "#message")
    titles = last().locator(".group .adv-title > span:first-child").all_inner_texts()
    c.that("B déšť: výběr bez dotazníku", len(titles) >= 3 and titles[0] == "Pláštěnky a nepromoky", str(titles))
    c.shot("08-dest")
    c.audit("déšť")
    click(last().locator(".adv-actions button", has_text="Jen nepromokavé"))
    c.that("B déšť: jen nepromokavé", all(t == "Nepromokavé" for t in last().locator(".group .ev.ok span").all_inner_texts()))
    c.shot("09-dest-nepromokave")

    ask("Pánská nebo dámská bunda", "#message")
    groups = last().locator(".groups.two .group .adv-title > span:first-child").all_inner_texts()
    c.that("B pohlaví: dvě skupiny", groups == ["Pánské", "Dámské"], str(groups))
    c.shot("10-pohlavi")
    c.audit("pohlaví")
    last().locator(".link-btn", has_text="Zobrazit všech").click()
    page.locator("#results-title").wait_for()
    c.that("B pohlaví: všech 20 v obchodě", c.text("#results-title").startswith("20 "))
    c.shot("11-vsechny-vysledky")
    c.audit("všechny výsledky")
    page.click(".results .back")
    page.locator("#advisor").wait_for()
    c.that("B: zpět k poradci", page.locator("#advisor").is_visible())

    for query, products in PASSING:
        ask(query, "#message")
        shown = last().locator(".prod").count()
        c.that(f"B předchozí: {query}", (shown >= 1) == products, str(shown))
    c.shot("12-boty-44")


def run(channel=None, db=None, shots=None):
    from playwright.sync_api import sync_playwright

    index = Index.open(db or knowledge.default_db("synthetic-demo"))
    service = adaptive.Adaptive(index)  # no relations, no experiment
    httpd = server.make_server(index, 0, service, brand=demo.load_brand())  # events off
    thread = threading.Thread(target=httpd.serve_forever)
    thread.start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    shots = Path(shots or SHOTS)
    shots.mkdir(parents=True, exist_ok=True)
    report = {"channel": channel or "chromium", "passed": 0, "failed": [], "screenshots": [], "timing_ms": {}}
    try:
        with sync_playwright() as play:
            browser = play.chromium.launch(channel=channel)
            report["browser"] = browser.version
            for variant, flow in (("a", variant_a), ("b", variant_b)):
                for name, (width, height) in VIEWPORTS.items():
                    context = browser.new_context(viewport={"width": width, "height": height}, locale="cs-CZ",
                                                  color_scheme="light", has_touch=width < 800)
                    page = context.new_page()
                    page.set_default_timeout(8000)
                    errors, requests, remote = [], [], []
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                    page.on("request", lambda r: requests.append(r.url))
                    page.on("request", lambda r: remote.append(r.url) if not r.url.startswith((base, "data:")) else None)
                    started = time.perf_counter()
                    page.goto(f"{base}/next/demo/{variant}")
                    page.locator(".cat-tiles button").first.wait_for()
                    report["timing_ms"][f"{variant}-{name} první zobrazení"] = round((time.perf_counter() - started) * 1000)
                    c = Check(page, shots, f"{variant}-{name}")
                    try:
                        flow(c, requests)
                    except Exception as error:  # report and continue with the next viewport
                        c.that("scénář doběhl", False, f"{type(error).__name__}: {str(error)[:300]}")
                        c.shot("chyba-scenare")
                    c.that("žádné chyby v konzoli", not errors, str(errors[:3]))
                    c.that("žádné požadavky mimo server", not remote, str(remote[:3]))
                    c.that("učení a události vypnuté", not any("/events" in r for r in requests))
                    searches = [r for r in requests if "/next/v1/search?" in r]
                    c.that("skutečné API v1", len(searches) >= 10, str(len(searches)))
                    report["passed"] += len(c.passed)
                    report["failed"] += [f"{c.prefix}: {item}" for item in c.failed]
                    report["screenshots"] += c.taken
                    context.close()
            browser.close()
    finally:
        httpd.shutdown()
        thread.join()
        httpd.server_close()
    (shots / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="0.6.5 browser smoke of design alternatives A and B")
    parser.add_argument("--channel", choices=("msedge", "chrome"))
    parser.add_argument("--db", type=Path)
    args = parser.parse_args(argv)
    report = run(args.channel, args.db)
    print(json.dumps({k: v for k, v in report.items() if k != "screenshots"}, ensure_ascii=False, indent=2))
    print(len(report["screenshots"]), "snímků v", SHOTS)
    return 1 if report["failed"] else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    raise SystemExit(main())
