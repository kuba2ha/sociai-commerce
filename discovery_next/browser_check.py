"""Drive the real demo page in a local browser and save screenshots. Optional tool.

Needs Playwright (not a project dependency) and the synthetic database. Starts
its own loopback server; nothing leaves the computer.

  python -m discovery_next.browser_check               # rules only
  python -m discovery_next.browser_check --semantic    # with local BGE-M3
  python -m discovery_next.browser_check --channel msedge
"""
import argparse
import json
import re
import sys
import threading
import time
from pathlib import Path

from . import DATA, adaptive, demo, knowledge, recommend, server
from .search import Index

SHOTS = DATA / "screenshots"
# Search calls of both the versioned API and the older route.
SEARCH = re.compile(r"/next/(?:v1/)?search\?")
BUNDA = re.compile(r"/next/(?:v1/)?search\?.*q=bunda")
VIEWPORTS = {"desktop": (1440, 900), "mobile": (390, 844), "narrow": (320, 700)}
QUERIES = ("rukavice", "nepromokavá bunda do 4000", "mrznou mi prsty", "černé rukavice velikost L",
           "helma skladem", "výklopná helma s Pinlockem", "bunda", "SYN-000005")

# Visible text with too little contrast, controls without a name, horizontal overflow.
AUDIT = """() => {
  const root = document.querySelector('#search').shadowRoot;
  const nodes = [...document.body.querySelectorAll('*'), ...root.querySelectorAll('*')];
  const rgb = value => (value.match(/[\\d.]+/g) || []).map(Number);
  const lum = ([r, g, b]) => [r, g, b].map(c => c / 255)
    .map(c => c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
    .reduce((sum, c, i) => sum + c * [0.2126, 0.7152, 0.0722][i], 0);
  const parent = node => node.parentElement || (node.getRootNode().host ?? null);
  const background = node => {
    for (; node; node = parent(node)) {
      const c = rgb(getComputedStyle(node).backgroundColor);
      if (c.length === 3 || c[3] > 0.5) return c;
    }
    return [255, 255, 255];
  };
  const visible = node => node.checkVisibility() && node.getBoundingClientRect().width > 1;
  const low = [], unnamed = [], small = [];
  for (const node of nodes) {
    if (!visible(node) || node.closest('.sr, .skip, option, svg')) continue;
    const text = [...node.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent.trim()).join('');
    const style = getComputedStyle(node);
    if (text) {
      const a = lum(rgb(style.color)), b = lum(background(node));
      const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
      const large = parseFloat(style.fontSize) >= 24 || (parseFloat(style.fontSize) >= 18.6 && style.fontWeight >= 700);
      if (ratio < (large ? 3 : 4.5)) low.push(text.slice(0, 30) + ' ' + ratio.toFixed(2));
    }
    if (node.matches('button, input, select, a[href]')) {
      const name = node.getAttribute('aria-label') || node.textContent.trim() || (node.labels && node.labels.length);
      if (!name) unnamed.push(node.outerHTML.slice(0, 60));
      // A product name's click area is stretched over its whole card.
      const target = (node.matches('input[type=checkbox]') ? node.closest('label')
        : node.matches('.name') ? node.closest('.card, .hero, .alt') : node) || node;
      const box = target.getBoundingClientRect();
      if (box.height < 24 || box.width < 24) small.push(node.outerHTML.slice(0, 60));
    }
  }
  const width = document.documentElement.clientWidth;
  const wide = nodes.filter(n => visible(n) && !n.closest('.sr, .skip, .table-wrap')
    && n.getBoundingClientRect().right > width + 1).map(n => n.tagName + '.' + n.className).slice(0, 5);
  return {contrast: low.slice(0, 8), unnamed, small: small.slice(0, 8), wide,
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
        self.that(name + ": bez vodorovného přetečení", report["scroll"] <= 0 and not report["wide"],
                  json.dumps(report["wide"]))
        self.that(name + ": kontrast textu AA", not report["contrast"], json.dumps(report["contrast"], ensure_ascii=False))
        self.that(name + ": ovládací prvky mají název", not report["unnamed"], json.dumps(report["unnamed"]))
        self.that(name + ": cíle alespoň 24 px", not report["small"], json.dumps(report["small"]))

    def shot(self, name, full=False):
        path = self.shots / f"{self.prefix}-{name}.png"
        self.page.screenshot(path=str(path), full_page=full)
        self.taken.append(str(path))

    def focus_on(self, key):
        """The dialog's close event is asynchronous; wait for focus to land."""
        try:
            self.page.wait_for_function(
                "key => document.querySelector('#search').shadowRoot.activeElement?.dataset.key === key", arg=key,
                timeout=2000)
            return True
        except Exception:
            return False

    def search(self, query, expand=True):
        """expand: open the full list ("Zobrazit všech N výsledků") as an older customer path would."""
        box = self.page.get_by_role("combobox", name="Hledat ve výbavě")
        box.fill(query)
        started = time.perf_counter()
        with self.page.expect_response(lambda r: SEARCH.search(r.url)):
            box.press("Enter")
        self.page.locator(".view:not([aria-busy])").wait_for()
        elapsed = (time.perf_counter() - started) * 1000
        if expand:
            self.expand()
        return elapsed

    def expand(self):
        show = self.page.locator(".show-all")
        if show.count():
            show.click()
            self.page.locator(".grid").wait_for()

    def results(self):
        self.page.locator(".view:not([aria-busy])").wait_for()
        self.page.locator(".reco, .grid").first.wait_for()

    def names(self):
        grid = self.page.locator(".grid .name")
        return grid.all_inner_texts() if grid.count() else self.page.locator(".reco .name").all_inner_texts()

    def focused(self):
        return self.page.evaluate("() => { const e = document.querySelector('#search').shadowRoot.activeElement;"
                                  " return e ? (e.dataset.key || e.getAttribute('role') || e.tagName) : ''; }")


def scenarios(c, semantic_on, searches):
    page = c.page
    c.that("start: kategorie", page.locator(".tile").count() == 8)
    c.shot("01-domu")
    c.audit("domů")

    # Autocomplete: keyboard, typed conditions stay, no search or model call per keystroke.
    box = page.get_by_role("combobox", name="Hledat ve výbavě")
    before = len(searches)
    box.press_sequentially("černé ruka", delay=20)
    page.get_by_role("option").first.wait_for()
    options = page.get_by_role("option").all_inner_texts()
    c.that("našeptávač zachová napsanou podmínku", all(o.startswith("černé ") for o in options), str(options))
    c.that("našeptávač nevolá vyhledávání", len(searches) == before)
    box.press("ArrowDown")
    c.that("aria-activedescendant", bool(box.get_attribute("aria-activedescendant")))
    c.shot("02-naseptavac")
    c.audit("našeptávač")
    box.press("Escape")
    c.that("Escape zavře návrhy", box.get_attribute("aria-expanded") == "false" and box.input_value() == "černé ruka")
    box.press("Escape")
    c.that("druhé Escape smaže dotaz", box.input_value() == "")

    # Product suggestion opens the exact item.
    box.fill("SYN-000005")
    page.get_by_role("option").first.wait_for()
    box.press("ArrowDown")
    box.press("Enter")
    page.locator("dialog.detail[open]").wait_for()
    c.that("přesný kód otevře detail", "SYN-000005" in page.locator("dialog.detail[open]").inner_text())
    c.shot("03-detail")
    c.audit("detail")
    page.keyboard.press("Escape")
    c.that("Escape zavře detail a vrátí fokus", c.focus_on("product-SYN-000005"), c.focused())

    # Results, filters, chips.
    c.search("nepromokavá bunda do 4000")
    total = page.locator(".count").inner_text()
    c.that("počet ověřených", "ověřen" in total and len(c.names()) > 0, total)
    c.that("demo údaje jsou označené", "Smyšlená testovací data" in page.locator(".notices").inner_text())
    c.shot("04-vysledky")
    c.shot("04-vysledky-cela", full=True)
    c.audit("výsledky")
    mobile = page.viewport_size["width"] <= 800
    if mobile:
        page.locator(".open-filters").click()
        page.locator("dialog.sheet[open]").wait_for()
        c.shot("05-filtry")
        c.audit("filtry")
    scope = page.locator("dialog.sheet") if mobile else page.locator("aside")
    color = scope.locator(".choice.color").first
    with page.expect_response(lambda r: "color=" in r.url):
        color.click()
    page.locator(".view:not([aria-busy])").wait_for()
    c.that("filtr přidá podmínku a zachová původní",
           all(t in page.locator(".chips").inner_text() for t in ("do 4 000 Kč", "nepromokavé", "barva")),
           page.locator(".chips").inner_text())
    c.that("fokus zůstane na filtru", c.focused().startswith("color-"), c.focused())
    if mobile:
        page.keyboard.press("Escape")
        c.that("Escape zavře filtry a vrátí fokus", c.focus_on("open-filters"), c.focused())
    with page.expect_response(lambda r: SEARCH.search(r.url)):
        page.get_by_role("button", name="Zrušit podmínku do 4 000 Kč").click()
    page.locator(".chip.removed").wait_for()
    c.that("zrušená podmínka je vidět", "do 4 000 Kč" in page.locator(".chip.removed").inner_text())
    c.shot("06-zrusena-podminka")
    with page.expect_response(lambda r: SEARCH.search(r.url)):
        page.get_by_role("button", name="Vrátit podmínku do 4 000 Kč").click()
    page.locator(".chip.removed").wait_for(state="detached")
    c.that("podmínku lze vrátit", page.get_by_role("button", name="Zrušit podmínku do 4 000 Kč").count() == 1)

    # A filter that excludes everything must stay removable (query without its own price).
    c.search("bunda")
    if mobile:
        page.locator(".open-filters").click()
    scope.locator("input[data-key=price]").fill("1")
    with page.expect_response(lambda r: "price_max=1&" in r.url + "&"):
        scope.get_by_role("button", name="Použít").click()
    page.locator(".question").wait_for()
    if mobile:
        page.keyboard.press("Escape")
    c.that("prázdný filtr nic neukáže a jde zrušit", page.locator(".card").count() == 0
           and page.get_by_role("button", name="Zrušit podmínku do 1 Kč").count() == 1
           and (not mobile or page.locator(".open-filters").is_visible()))
    c.shot("05b-filtr-bez-shody")
    c.audit("filtr bez shody")
    with page.expect_response(lambda r: SEARCH.search(r.url)):
        page.get_by_role("button", name="Zrušit podmínku do 1 Kč").click()
    c.results()
    # Natural language need, then a clarification and its real follow-up.
    c.search("mrznou mi prsty")
    c.that("potřeba: jen rukavice", c.names() and all("rukavice" in n.lower() for n in c.names()), str(c.names()[:3]))
    c.shot("07-potreba")
    c.search("mrznou mi nohy do 3000")
    c.that("upřesnění nemá výrobky", page.locator(".card").count() == 0
           and "kalhoty, nebo boty" in page.locator(".question").inner_text())
    c.shot("08-upresneni")
    c.audit("upřesnění")
    with page.expect_response(lambda r: "choose=boots" in r.url and "nohy" in r.url) as reply:
        page.get_by_role("button", name="Ano, hledám boty").click()
    body = reply.value.json()
    c.that("odpověď na otázku drží podmínky",
           body["status"] == "confirmed" and all(r["category"] == "boots" and r["variant"]["price_czk"] <= 3000
                                                 for r in body["results"]), body["status"])
    c.results()

    # Unverifiable property: nothing shown until the customer agrees to drop it.
    c.search("tichá helma do 5000")
    c.that("neověřitelná vlastnost nic neukáže", page.locator(".card").count() == 0)
    c.shot("09-nelze-overit")
    c.audit("nelze ověřit")
    with page.expect_response(lambda r: "drop=ticha" in r.url):
        page.get_by_role("button", name="Hledat bez: tichá").click()
    c.results()
    notes = page.locator(".notices").inner_text()
    c.that("uvolnění je viditelné", "tichá" in notes and page.locator(".chip.removed").count() == 1, notes)

    # The semantic step only proposes a type; the customer must agree to drop the unread words.
    c.search("něco na telefonování za jízdy do 3000")
    if semantic_on:
        answer = page.locator(".answer").first
        c.that("sémantika se jen ptá", page.locator(".card").count() == 0 and "Ukážeme" in answer.inner_text()
               and "Bez ověření" not in page.locator(".view").inner_text(),
               page.locator(".view").inner_text()[:200])
        c.shot("10-semanticka-otazka")
        with page.expect_response(lambda r: "choose=" in r.url):
            answer.click()
        c.results()
        c.that("po potvrzení ověřené výsledky se zachovanou cenou",
               "do 3 000 Kč" in page.locator(".chips").inner_text() and len(c.names()) > 0)
        c.shot("11-po-potvrzeni")
    else:
        c.that("bez modelu přizná omezení", "nerozumíme" in page.locator(".question").inner_text().lower())
        c.shot("10-bez-modelu")

    c.search("recept na guláš")
    c.that("mimo sortiment bez doporučení", page.locator(".card").count() == 0)
    c.shot("12-mimo-sortiment")
    c.search("ZX999999")
    c.that("neznámý kód nic nenahradí", page.locator(".card").count() == 0
           and "Jiný za něj nedosazujeme" in page.locator(".question").inner_text())
    c.search("brzdové destičky na Yamaha MT-07")
    c.that("kompatibilita se nedomýšlí", page.locator(".card").count() == 0
           and "Kompatibilitu" in page.locator(".question").inner_text())
    c.search("<img src=x onerror=window.__x=1>")
    c.that("dotaz se nevykreslí jako HTML", page.evaluate("() => window.__x === undefined")
           and page.locator(".view img").count() == 0)

    intents(c)
    complaints(c)

    # Missing data is shown as missing; progressive loading appends the next page.
    c.search("bunda")
    more = page.get_by_role("button", name="Načíst další")
    if more.count():
        first = page.locator(".grid .card").count()
        with page.expect_response(lambda r: "offset=24" in r.url):
            more.click()
        page.locator(".view:not([aria-busy])").wait_for()
        c.that("načíst další připojí další stránku", page.locator(".grid .card").count() > first,
               str(page.locator(".grid .card").count()))
        c.that("fokus na prvním novém výrobku", c.focused().startswith("product-"), c.focused())
        c.shot("21-nacteno-dalsi")
    text = page.locator(".grid").inner_text()
    c.that("chybějící sklad je přiznaný", "Dostupnost neuvedena" in text)
    with page.expect_response(lambda r: "sort=price_asc" in r.url):
        page.locator(".sort select").select_option("price_asc")
    page.locator(".view:not([aria-busy])").wait_for()
    prices = [int("".join(ch for ch in t if ch.isdigit())) for t in page.locator(".grid .price").all_inner_texts()
              if "Kč" in t]
    c.that("řazení od nejlevnějších", prices == sorted(prices), str(prices[:6]))


def intents(c):
    """0.6.0: described needs, comparison, compatibility and natural questions."""
    page = c.page
    c.search("Chci si povídat se spolujezdcem")
    understood = page.locator(".understood")
    c.that("záměr přeložený do češtiny", understood.count() == 1 and
           "interkom pro komunikaci mezi jezdcem a spolujezdcem" in understood.inner_text(),
           page.locator(".view").inner_text()[:160])
    c.that("bez interních formulací", "Bez ověření" not in page.locator(".view").inner_text()
           and "riders" not in page.locator(".view").inner_text())
    c.that("proč výrobek odpovídá", page.locator(".why-line").count() > 0
           and "spolujezdce" in page.locator(".why-line").first.inner_text())
    c.shot("15-zamer-interkom")
    c.audit("záměr")
    toggles = page.locator(".compare-toggle")
    toggles.nth(0).click()
    toggles.nth(1).click()
    bar = page.locator(".compare-bar")
    c.that("lišta porovnání", bar.is_visible() and "2 z 3" in bar.inner_text())
    page.get_by_role("button", name="Porovnat", exact=True).click()
    page.locator("dialog.compare-dialog[open]").wait_for()
    table = page.locator("dialog.compare-dialog table")
    c.that("porovnání ukazuje parametry z katalogu", table.locator("th[scope=col]").count() == 2
           and "Spojení jezdců" in table.inner_text(), table.inner_text()[:200])
    c.shot("16-porovnani")
    c.audit("porovnání")
    page.keyboard.press("Escape")
    c.that("Escape zavře porovnání", page.locator("dialog.compare-dialog[open]").count() == 0)
    page.get_by_role("button", name="Zrušit výběr").click()
    c.that("výběr k porovnání lze zrušit", not page.locator(".compare-bar").is_visible())

    c.search("Potřebuji helmu, ve které se mi nebude mlžit plexi.")
    c.that("mlžení = Pinlock v balení", len(c.names()) > 0 and "Pinlock v balení" in
           page.locator(".why-line").first.inner_text(), page.locator(".view").inner_text()[:200])
    c.search("Mám BMW R 1250 GS a hledám kompatibilní kufry.")
    c.that("kompatibilita: ptáme se na ročník", page.locator(".card").count() == 0
           and "Z jakého roku" in page.locator(".question").inner_text())
    c.shot("17-kompatibilita-dotaz")
    c.search("kufry na BMW R 1250 GS 2021")
    notes = page.locator(".notices").inner_text()
    c.that("ověřená kompatibilita s označením dema", len(c.names()) > 0 and "ověřena" in notes and "smyšlená" in notes,
           notes[:200])
    c.shot("18-kompatibilita-overena")
    c.search("chci mluvit s kamarády na motorce")
    c.that("ptáme se na počet jezdců", "Kolik vás pojede" in page.locator(".question").inner_text())
    c.shot("19-pocet-jezdcu")
    with page.expect_response(lambda r: SEARCH.search(r.url) and "jezdci" in r.url):
        page.get_by_role("button", name=re.compile("Celkem 4 jezdci")).click()
    c.results()
    c.that("po odpovědi interkomy pro 4 jezdce", "4 jezdců" in page.locator(".chips").inner_text(),
           page.locator(".chips").inner_text())
    c.search("Jezdím každý den do práce i v dešti.")
    c.that("déšť bez typu: otázka na oděv", page.locator(".card").count() == 0
           and "bundu" in page.locator(".question").inner_text())
    c.shot("20-dest")
    c.audit("déšť")
    c.search("helma do 150 eur")
    c.that("cizí měna se nepřevádí", page.locator(".card").count() == 0
           and "korunách" in page.locator(".question").inner_text())


def complaints(c):
    """0.6.3: a problem with an owned product is asked about, never answered with a replacement."""
    page = c.page
    for query in ("zamlžuje se mi plexi na helmě", "zahmlieva sa mi prilba"):
        c.search(query)
        c.that(f"stížnost nic nedoporučí: {query}", page.locator(".card").count() == 0
               and "už máte" in page.locator(".question").inner_text(), page.locator(".view").inner_text()[:200])
    c.that("bez příslibu vyřešení", "spolehlivě" not in page.locator(".view").inner_text())
    c.shot("22-stiznost-otazka")
    c.audit("stížnost")
    c.search("zamlžuje se mi plexi na helmě do 8000 bez černé")
    c.that("podmínky ze stížnosti zůstanou v otázce", all(t in page.locator(".chips").inner_text()
                                                         for t in ("do 8 000 Kč", "ne barva černá")),
           page.locator(".chips").inner_text())
    answer = page.get_by_role("button", name=re.compile("Hledám novou helmu"))
    c.that("odpověď je tlačítko s ověřeným počtem", answer.count() == 1)
    answer.focus()
    with page.expect_response(lambda r: SEARCH.search(r.url)) as reply:
        page.keyboard.press("Enter")
    body = reply.value.json()
    c.results()
    chips = page.locator(".chips").inner_text()
    c.that("po odpovědi ověřené helmy se zachovanou cenou a vyloučením",
           body["status"] == "confirmed" and len(c.names()) > 0
           and all(t in chips for t in ("do 8 000 Kč", "ne barva černá", "Pinlock v balení"))
           and all(r["variant"]["price_czk"] <= 8000 for r in body["results"]), chips)
    c.shot("23-stiznost-po-odpovedi")
    c.search("chci novou helmu, ve které se plexi nemlží")
    c.that("výslovný nákup zůstává potvrzený", len(c.names()) > 0 and page.locator(".question").count() == 0)
    c.search("promokají mi rukavice")
    c.that("promokavé rukavice: otázka", page.locator(".card").count() == 0
           and "už máte" in page.locator(".question").inner_text())
    c.search("SYN-000005")
    c.that("přesný kód projde beze změny", len(c.names()) > 0)


def recommendation(c):
    """0.6.4: one pick and at most two alternatives first; every match one click away."""
    page = c.page
    c.search("Hledám boty velikost 44 do 4000 Kč", expand=False)
    hero = page.locator(".hero")
    c.that("doporučení: jeden hlavní výrobek", hero.count() == 1 and page.locator(".grid").count() == 0)
    c.that("nejvýše dvě alternativy", page.locator(".reco .alt").count() <= 2)
    c.that("důvody z ověřených údajů", "Velikost 44 skladem" in hero.inner_text()
           and "V rozpočtu do 4 000 Kč" in hero.inner_text(), hero.inner_text()[:200])
    show = page.locator(".show-all")
    c.that("odkaz na všechny výsledky", show.count() == 1 and "Zobrazit všech 6 výsledků" in show.inner_text(),
           show.inner_text() if show.count() else "")
    c.shot("30-doporuceni")
    c.shot("30-doporuceni-cele", full=True)
    c.audit("doporučení")
    show.click()
    page.locator(".grid").wait_for()
    c.that("rozbalení ukáže všechny shody", page.locator(".grid .card").count() == 6)
    c.that("rozbalený seznam má filtry a řazení", page.locator(".sort select").count() == 1)
    c.shot("31-vsechny-vysledky")
    page.get_by_role("button", name="Zpět na doporučení").click()
    c.that("zpět na doporučení", page.locator(".hero").count() == 1)
    if page.viewport_size["width"] > 800:  # the side panel; the mobile sheet is covered in scenarios()
        c.search("rukavice", expand=True)
        with page.expect_response(lambda r: "color=" in r.url):
            page.locator("aside .choice.color").first.click()
        page.locator(".view:not([aria-busy])").wait_for()
        page.get_by_role("button", name="Zpět na doporučení").click()
        c.that("zpět zachová filtr zákazníka", page.locator(".chip.from-filter").count() == 1
               and page.locator(".reco").count() == 1, page.locator(".chips").inner_text())
        picked = page.locator(".reco .name").first.inner_text()
        c.that("doporučení respektuje filtr", page.locator(".reco").count() == 1 and bool(picked))

    c.search("rukavice skladem", expand=False)  # stock is a condition, so it cannot single one out
    c.that("bez rozlišujícího údaje neutrální shody", page.locator(".reco.neutral").count() == 1
           and "doporučené shody" in page.locator(".reco").inner_text().lower()
           and "doporučujeme" not in page.locator(".reco").inner_text().lower(), page.locator(".view").inner_text()[:200])
    c.shot("32-neutralni-shody")
    c.search("nejlevnější rukavice", expand=False)
    prices = [int("".join(ch for ch in t if ch.isdigit())) for t in page.locator(".grid .price").all_inner_texts()
              if "Kč" in t]
    c.that("výslovné řazení podle ceny má přednost", page.locator(".reco").count() == 0 and prices == sorted(prices),
           str(prices[:5]))
    c.search("SYN-000005", expand=False)
    c.that("přesný kód: přesná shoda", "přesná shoda" in page.locator(".hero").inner_text().lower())
    page.keyboard.press("Escape")

    # Owner's failures, 2026-12-15.
    c.search("Nechci rukavice z pravé kůže", expand=False)
    c.that("zápor patří materiálu, ne rukavicím", c.names() and all("rukavice" in n.lower() for n in c.names())
           and "bez pravé kůže" in page.locator(".hero").inner_text().lower(), page.locator(".view").inner_text()[:200])
    c.shot("33-bez-kuze")
    c.search("Chci helmu na dálnici a nosím brýle", expand=False)
    question = page.locator(".question").inner_text()
    c.that("dálnice: přiznáme, že ji katalog neověří", page.locator(".hero, .card").count() == 0
           and "dálnic" in question and "pro brýle" in page.locator(".chips").inner_text(), question[:200])
    c.shot("34-dalnice")
    with page.expect_response(lambda r: SEARCH.search(r.url) and "drop=usage" in r.url):
        page.get_by_role("button", name="Hledat bez: na dálnici").click()
    c.results()
    c.that("po souhlasu helmy pro brýle", "pro brýle" in page.locator(".chips").inner_text()
           and page.locator(".chip.removed").count() == 1, page.locator(".chips").inner_text())
    c.search("bunda", expand=False)
    toggle = page.locator(".complement-block .link")
    if toggle.count():
        c.that("doplňky jsou skryté, dokud o ně zákazník nepožádá", not page.locator(".complements").is_visible())
        toggle.click()
        c.that("doplňky po kliknutí, s označením vazby", page.locator(".complements").is_visible()
               and "Kalhoty" not in page.locator(".hero").inner_text()
               and "komplet" in page.locator(".complements").inner_text().lower())
        c.shot("36-doplnky")
    # 0.6.5 policy change (research/IMPLEMENTATION_0.6.5.md): explicit OR is the union of both groups,
    # no forced question. Was: "pánské, nebo dámské" question (0.6.2–0.6.4).
    c.search("Pánská nebo dámská bunda", expand=False)
    c.that("pohlaví: sjednocení bez vynucené volby a bez interního klíče",
           "gender_choice" not in page.locator(".view").inner_text() and page.locator(".question").count() == 0
           and page.locator(".count").first.inner_text().startswith("20 "), page.locator(".view").inner_text()[:200])


def events(c):
    """0.6.4: local collection is off until the visible opt-in; then shown, opened and rated items are stored."""
    page = c.page
    status = lambda: page.evaluate("() => fetch('/next/demo/events/status').then(r => r.json())")
    page.get_by_role("button", name="Smazat lokální data").click()
    page.wait_for_timeout(200)
    c.search("rukavice", expand=False)
    page.wait_for_timeout(300)
    c.that("sběr je vypnutý, dokud ho nepovolíte", status()["events"] == 0 and page.locator(".vote").count() == 0)
    page.get_by_label("Povolit lokální sběr").check()
    c.search("Mrznou mi prsty na motorce", expand=False)
    page.locator(".hero .primary").click()
    page.locator("dialog.detail[open]").wait_for()
    page.keyboard.press("Escape")
    page.locator(".hero .vote").first.click()
    page.locator(".hero .thanks").wait_for()
    c.shot("35-hodnoceni")
    page.locator(".show-all").click()
    page.locator(".grid").wait_for()
    page.wait_for_timeout(400)
    c.search("bunda")  # more than one page of verified matches
    more = page.get_by_role("button", name="Načíst další")
    if more.count():
        with page.expect_response(lambda r: "offset=24" in r.url):
            more.click()
        page.locator(".view:not([aria-busy])").wait_for()
        with page.expect_response(lambda r: r.url.endswith("/next/demo/events")) as stored:
            page.locator(".grid .name").first.click()  # shown by the first page, not the appended one
        page.locator("dialog.detail[open]").wait_for()
        page.keyboard.press("Escape")
        c.that("klik po načtení další stránky patří zobrazení, které výrobek ukázalo", stored.value.status == 202,
               str(stored.value.status))
    kinds = status()["by_type"]
    c.that("uloženo zobrazení, otevření, hodnocení a rozbalení", all(kinds.get(k) for k in
           ("impression", "click", "feedback", "expand_all")), json.dumps(kinds))
    page.get_by_role("button", name="Smazat lokální data").click()
    page.wait_for_timeout(300)
    c.that("lokální data jdou smazat", status()["events"] == 0)
    page.get_by_label("Povolit lokální sběr").uncheck()


def failures_and_races(c, searches):
    page = c.page
    page.route(SEARCH, lambda route: route.abort())
    c.page.get_by_role("combobox", name="Hledat ve výbavě").fill("rukavice")
    page.get_by_role("combobox", name="Hledat ve výbavě").press("Enter")
    page.locator(".panel.error").wait_for()
    c.shot("13-chyba")
    c.audit("chyba")
    page.unroute(SEARCH)
    with page.expect_response(lambda r: SEARCH.search(r.url)):
        page.get_by_role("button", name="Zkusit znovu").click()
    c.results()
    c.that("opakování po chybě", len(c.names()) > 0)

    # A slow first answer must not overwrite a newer one, and a repeated Enter sends nothing.
    held = []
    page.route(BUNDA, lambda route: held.append(route))
    box = page.get_by_role("combobox", name="Hledat ve výbavě")
    before = len(searches)
    box.fill("bunda")
    box.press("Enter")
    box.press("Enter")
    page.locator(".skeleton").first.wait_for()
    c.that("stav načítání", page.locator(".skeleton").count() > 0)
    c.shot("14-nacitani")
    c.that("dvojí Enter neposílá druhý dotaz", len(searches) - before == 1, str(searches[before:]))
    c.search("kalhoty")
    for route in held:
        try:
            route.continue_()
        except Exception:  # Already cancelled by the newer search.
            pass
    page.wait_for_timeout(500)
    c.that("starší odpověď nepřepíše novější",
           c.names() and all("kalhoty" in n.lower() for n in c.names()), str(c.names()[:2]))
    page.unroute(BUNDA)


def keyboard(c):
    """Reach a product and open it with the keyboard alone."""
    page = c.page
    c.search("rukavice")
    page.get_by_role("combobox", name="Hledat ve výbavě").focus()
    reached = ""
    for _step in range(80):
        page.keyboard.press("Tab")
        reached = c.focused()
        if reached.startswith("product-"):
            break
    c.that("Tab dojde k výrobku", reached.startswith("product-"), reached)
    page.keyboard.press("Enter")
    page.locator("dialog.detail[open]").wait_for()
    page.keyboard.press("Escape")
    c.that("fokus zpět na výrobek", c.focus_on(reached), c.focused())


def percentile(values, share):
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(share * len(ordered)))], 1)


def run(semantic_on=False, channel=None, db=None, shots=None):
    from playwright.sync_api import sync_playwright

    demo_db = knowledge.default_db("synthetic-demo")
    index = Index.open(db or (demo_db if demo_db.is_file() else knowledge.default_db("synthetic")))
    ranker = adaptive.open_semantic(index) if semantic_on else None
    brand = demo.load_brand()
    event_file = DATA / "events" / "browser-check.jsonl"  # ignored by Git, cleared by the check itself
    service = adaptive.Adaptive(index, ranker)
    if index.dataset == knowledge.SYNTHETIC:  # smyšlené vazby, aby šly vidět doplňky
        rows = recommend.demo_relations(index.products)["relations"]
        service.relations = {}
        for row in rows:
            service.relations.setdefault(row["product"], []).append((row["related"], row["kind"]))
    httpd = server.make_server(index, 0, service, brand=brand, events=event_file)
    thread = threading.Thread(target=httpd.serve_forever)
    thread.start()
    url = f"http://127.0.0.1:{httpd.server_address[1]}/next/demo"
    shots = Path(shots or SHOTS / ("semantic" if semantic_on else "rules"))
    shots.mkdir(parents=True, exist_ok=True)
    report = {"semantic": semantic_on, "channel": channel or "chromium", "passed": 0, "failed": [],
              "screenshots": [], "timing_ms": {}}
    try:
        with sync_playwright() as play:
            browser = play.chromium.launch(channel=channel)
            report["browser"] = browser.version
            for name, (width, height) in VIEWPORTS.items():
                for scheme in ("light", "dark") if name != "narrow" else ("light",):
                    context = browser.new_context(viewport={"width": width, "height": height}, locale="cs-CZ",
                                                  color_scheme=scheme, has_touch=width < 800,
                                                  reduced_motion="reduce" if name == "narrow" else "no-preference")
                    page = context.new_page()
                    page.set_default_timeout(8000)
                    errors, searches, remote = [], [], []
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.on("console", lambda m: errors.append(m.text) if m.type == "error"
                            and "ERR_FAILED" not in m.text else None)
                    page.on("request", lambda r: (searches if SEARCH.search(r.url) else []).append(r.url))
                    page.on("request", lambda r: remote.append(r.url) if not r.url.startswith(
                        (url.rsplit("/next", 1)[0], "data:")) else None)
                    started = time.perf_counter()
                    page.goto(url)
                    page.locator(".tile").first.wait_for()
                    report["timing_ms"][f"{name}-{scheme} první zobrazení"] = round((time.perf_counter() - started) * 1000)
                    c = Check(page, shots, f"{name}-{scheme}")
                    try:
                        if scheme == "dark":
                            c.that("tmavý vzhled",
                                   page.evaluate("() => document.documentElement.dataset.theme") == "dark")
                            c.shot("01-domu")
                            c.audit("domů")
                            c.search("Hledám boty velikost 44 do 4000 Kč", expand=False)
                            c.shot("30-doporuceni")
                            c.audit("doporučení")
                            c.search("nepromokavá bunda do 4000")
                            c.shot("04-vysledky")
                            c.audit("výsledky")
                            c.search("mrznou mi nohy")
                            c.shot("08-upresneni")
                            c.audit("upřesnění")
                        else:
                            scenarios(c, semantic_on, searches)
                            recommendation(c)
                            if name == "desktop":
                                events(c)
                            failures_and_races(c, searches)
                            keyboard(c)
                            times = [c.search(q) for q in QUERIES * 3]
                            report["timing_ms"][f"{name} hledání po vykreslení"] = {
                                "p50": percentile(times, 0.5), "p95": percentile(times, 0.95), "calls": len(times)}
                        if name == "narrow":
                            c.that("omezený pohyb", page.evaluate(
                                "() => matchMedia('(prefers-reduced-motion: reduce)').matches"))
                    except Exception as error:  # Report and continue with the next viewport.
                        c.that("scénář doběhl", False, f"{type(error).__name__}: {str(error)[:300]}")
                        c.shot("chyba-scenare")
                    c.that("žádné chyby v konzoli", not errors, str(errors[:3]))
                    c.that("žádné požadavky mimo server", not remote, str(remote[:3]))
                    report["passed"] += len(c.passed)
                    report["failed"] += [f"{c.prefix}: {item}" for item in c.failed]
                    report["screenshots"] += c.taken
                    context.close()
            browser.close()
    finally:
        httpd.shutdown()
        thread.join()
        httpd.server_close()
    if ranker:
        report["model_stats"] = dict(ranker.stats)
    (shots / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Browser check of the local demo page")
    parser.add_argument("--semantic", action="store_true")
    parser.add_argument("--channel", choices=("msedge", "chrome"))
    parser.add_argument("--db", type=Path)
    args = parser.parse_args(argv)
    report = run(args.semantic, args.channel, args.db)
    print(json.dumps({k: v for k, v in report.items() if k != "screenshots"}, ensure_ascii=False, indent=2))
    print(len(report["screenshots"]), "snímků")
    return 1 if report["failed"] else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    raise SystemExit(main())
