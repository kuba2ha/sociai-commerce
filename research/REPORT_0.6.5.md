# Discovery Next 0.6.5 – nákupní poradce a dvě varianty vzhledu

Větev `dev/discovery-next-0.6.5` (základ `59ab5e1`, kód 0.6.4 `8f00b8a`). **Stav: necommitnuto, nepushnuto, nemergnuto, nic nenasazeno.**
Čeká se na **vizuální volbu vlastníka (A, nebo B)** a kontrolu CTO. Bez placených služeb, bez nového modelu, bez stahování, bez externích požadavků.
Učení z kliknutí, sběr událostí a experimentální řazení jsou v této ukázce **vypnuté**. Automatické kontroly nejsou schválení vlastníkem.

## 1. Spuštění (Windows PowerShell)

```powershell
cd C:\Users\onlyf\SOCIAI-Search
git switch dev/discovery-next-0.6.5
$env:SOCIAI_NEXT = "1"
python -m discovery_next.server --demo --db data/discovery-next/synthetic-demo-v3.sqlite3
```

- **Varianta A – chytré hledání v hlavičce obchodu:** http://127.0.0.1:8791/next/demo/a
- **Varianta B – poradce s doporučením v odpovědi:** http://127.0.0.1:8791/next/demo/b
- Výchozí stránka 0.6.4 zůstává na http://127.0.0.1:8791/next/demo (beze změny vzhledu).

Ukončení Ctrl+C. Bez `--events` server zápis odmítá a stránky A/B sběr nenabízejí.
Automatická kontrola obou variant v Edge (vlastní server na náhodném portu, nic se neposílá ven):

```powershell
python -m discovery_next.browser_065 --channel msedge
python -m discovery_next.eval_065
```

## 2. Dvě varianty (stejné API `/next/v1/search`, stejná data, stejné odpovědi)

**A – kompaktní hledání (overlay):** běžná hlavička obchodu s polem hledání. Kliknutí ukáže příklady, psaní našeptává,
po pauze nebo Enter se pod polem otevře panel: krátká odpověď, 1 hlavní ověřený výrobek + nejvýše 2 alternativy, nebo odpověď poradce
(rady, skupiny, částečné shody). „Zobrazit všech N výsledků“ otevře v obchodě seznam s řazením, filtrem skladem a „Načíst další“.
Na mobilu panel vyplní obrazovku pod hlavičkou. Esc panel zavře a dotaz ponechá.

**B – poradce (konverzace):** stejný obchod, vpravo panel „Poradce výbavy“ (na mobilu celá obrazovka), otevře se tlačítkem
nebo hledáním v hlavičce. Zákazník píše vlastními slovy, odpověď obsahuje výrobky přímo v textu (1 + 2), volby jsou tlačítka;
kliknutá volba se zapíše jako zpráva zákazníka. Když poradce chce model helmy, napíše se do pole zprávy (s možností „Zrušit“).
„Zobrazit všech N“ otevře seznam v obchodě; na počítači panel zůstává vedle.

Obě: žádný velký úvodní obrázek ani obří ikony, žádný ladicí panel, technické zdůvodnění je sbalené („Jak jsme vybírali“),
barva obchodu z `brand.json` (kontrast se dopočítá), obrázky jsou poctivě označené ilustrace kategorie, ne fotografie.
Zelená fajfka = **ověřeno z katalogu**, oranžový otazník = **katalog neuvádí – neověřeno**.

## 3. Čtyři scénáře vlastníka – co se změnilo

Nové aditivní pole odpovědi `advisor` (jen pro tyto situace). **Stav, výsledky, počty, pořadí a doporučení přísné odpovědi se nemění**;
poradce staví jen z přísných navazujících dotazů (stejný ověřovač) a z údajů katalogu. Každá akce nese celý požadavek
(`query`, `choose`, `drop`, `filters`, `owned`), takže rozpočet, vyloučení i filtry zákazníka zůstávají.

| Věta | 0.6.4 (vlastník) | 0.6.5 |
|---|---|---|
| Mlží se mi plexi na helmě | otázka + jen tlačítko „koupit novou“ | 3 obecné rady (označené „ne údaj z katalogu ani záruka“), pole „Značka a model vaší helmy“ → údaje z katalogu o **té** helmě (příprava na Pinlock, Pinlock v balení), poctivě „v katalogu nemáme“ / „odpovídá více výrobků – který?“; nová helma jen jako volitelná možnost (18 ověřených). Bez tvrzení o kompatibilitě vložky. |
| Chci helmu na dálnici a nosím brýle | vynucené „Hledat bez: na dálnici“ | „Ověříme: pro brýle / Katalog neuvádí: na dálnici“, 3 částečné shody **mimo výsledky**, každá „Pro brýle ✓ · Na dálnici – neověřeno“, otázka na rozpočet (jen když chybí: do 3 000 / 5 000 Kč s počty), „Zobrazit všech 53 … bez ověření“ jako výslovný souhlas. Žádné „nejlepší na dálnici“. |
| Chci jezdit v dešti | jen otázka na typ oděvu | hned malý ověřený výběr po typech (pláštěnky „přes výbavu, kterou už máte“, bundy, kalhoty, rukavice, boty; 2 výrobky + počet + „Všechny …“), u každého výrobku **voděodolné / nepromokavé** podle katalogu, „Jen nepromokavé“ jako výslovná volba, upozornění, že úplnou ochranu výbavy nepotvrzujeme. Původní otázka a tlačítka v API zůstávají (politika deště beze změny). |
| Pánská nebo dámská bunda | vynucená volba | **sjednocení** přesně pánských a dámských (20 = 10 + 10, unisex ani neuvedené ne), dvě skupiny vedle sebe, „Jen pánské (10)“ / „Jen dámské (10)“, celý seznam s řazením a stránkováním. |

Stížnost na vlastní věc (mlžení, promokající rukavice, tlak brýlí) se nikdy nemění v nucený nákup.

### Záměrná změna politiky „NEBO“ (pohlaví)
- **Dříve (0.6.2–0.6.4):** „pánské nebo dámské“ = jedna povinná otázka. **Nyní (0.6.5, zadání CTO):** logické sjednocení přesně uvedených
  skupin (`gender_choice` ověřováno jako „pohlaví ∈ {uvedené}“, unisex/neznámé se nepřidává), bez jednoho „doporučeného“ výrobku
  (vybral by pohlaví za zákazníka), skupiny v poli `advisor.groups`.
- **Beze změny:** „A“ / výčet bez „nebo“ (žádný výsledek), rozpor „pánská nebo dámská – dětské“ (žádný výsledek), zápor („ne pánská“),
  jedno pohlaví, odpověď po „ – “ (zúžení na jednu skupinu).
- Původní vstupy a štítky regresí ponechány. Upraveno 5 jednotkových testů (stejné vstupy, nová sémantika):
  `test_discovery_next_062`: `test_choice_asks_one_short_question_with_verified_buttons`, `test_plain_search_never_confirms_an_open_choice`,
  `test_kids_choice_names_both_options`; `test_discovery_next_064`: `test_gender_choice_chip_has_a_customer_label`,
  `test_later_pages_and_questions_carry_no_recommendation`. V `browser_check.py` (0.6.4) jeden krok „pohlaví“ přepsán na sjednocení.
  `eval_062`, `eval_063` a `eval_064` (štítky) **nezměněny**.

## 4. Testy a výsledky (skutečně spuštěno 2026-12-15)

- `python -m unittest discover -v`: **607/607 OK** (575 původních, z toho 5 upraveno kvůli změně NEBO, + 32 nových v `test_discovery_next_065.py`).
  Jednou se objevila 1 chyba (výstup nebyl zachycen, neopakovala se); 3 následné úplné běhy 607/607 OK.
- `node --check`: `advisor-core.js`, `variant-a.js`, `variant-b.js`, `widget.js`, `web/sdk/discovery.js` OK.
- `python -m discovery_next.eval_065` (regrese, ne holdout): **18/18** (10 vět + 8 navazujících kroků), **0** porušení podmínek
  u všech zobrazených výrobků včetně náhledů a částečných shod. Šest dříve správných vět beze změny počtů: 22, 8, 11, 6, 0 (pračka), 19.
- `python -m discovery_next.eval_064` (štítky 0.6.4 beze změny): **10/11** – jediný rozdíl je věta s pohlavím (záměrná změna).
- Výslovné NEBO podle pohlaví v sadách 0.6.2 (9 dotazů): stará sémantika „ask“ 0/9, nová sémantika (sjednocení, přesné skupiny,
  součet skupin = počet) **9/9**.
- Zmrazené sady (pravidla): TEST062 **73/96** (0.6.4: 79/96), DEV062 **52/60** (55/60) – rozdíl je přesně 6 + 3 dotazů „pánské nebo dámské“,
  jejichž zmrazený štítek je stále „ask“; metrika „false_confirmations“ je proto 6 / 3 (podle starého štítku). Tvrdá porušení **0**.
  INTENT063 **45/50**, 1 falešné potvrzení – stejné jako 0.6.4; `hard_violations` 5 (vše „rukavice do deště“ vs. politika voděodolnosti)
  **stejně i na nezměněném kódu 0.6.4** (ověřeno ve samostatném worktree), tj. starší nesoulad štítku, ne regrese.
- **Edge 159 (Playwright, `--channel msedge`)**, `python -m discovery_next.browser_065`: **214 kontrol, 0 chyb**, A i B, 1440×900 a 390×844:
  všechny 4 toky včetně navazujících akcí (vlastní helma, nová helma, rozpočet, souhlas, jen nepromokavé, skupiny, celý seznam, řazení),
  šest předchozích vět, kontrast AA, pojmenované ovládací prvky, cíle ≥ 24 px (výjimka WCAG pro odkaz uvnitř věty), bez vodorovného
  přetečení, bez chyb konzole, bez požadavků mimo server, **žádný požadavek na `/events`**, skutečné API v1.
- Původní kontrola 0.6.4 (`browser_check`, výchozí stránka): **439/439** (po přepisu kroku „pohlaví“).
- Lokální odezva (600 smyšlených výrobků, v procesu, 30 opakování, jen smoke): poradce přidá p50 ≈ 0 ms (mlžení), +2 ms (pohlaví),
  +4 ms (déšť), +5 ms (dálnice: náhled + 3 počty rozpočtu). **70k neměřeno** (spárovaný běh na síti dál otevřený).

Během práce nalezeno a opraveno (v prototypech): vnořený formulář „model helmy“ spouštěl i hledání v hlavičce; „Zpět na doporučení“
v A panel hned zavřel; Esc ve vyhledávacím poli mazal text a panel znovu otevřel; na mobilu A zůstával vpravo pruh stránky;
u deště karta říkala jen „do deště“ – nyní „voděodolné“/„nepromokavé“ podle katalogu.

Kontrola CTO (2026-12-15): vyhledání vlastní helmy porovnávalo kódy jako podřetězec, takže kód, který v katalogu není
(„TV-123“, „KV-H10“, „BS-40000“), se ohlásil jako jiná helma („TV-12“, „KV-H1“, „BS-4000“) i s jejími údaji o Pinlocku.
Opraveno: kód nebo model platí jen jako souvislá řada celých slov zákazníka (oddělovače a velikost písmen se dál ignorují).
Přidán regresní test; `python -m unittest discover -v` po opravě **608/608 OK**.

## 5. Snímky obrazovky (mimo Git: `data/discovery-next/` je v `.gitignore`)

`C:\Users\onlyf\SOCIAI-Search\data\discovery-next\screenshots\065\` – 52 snímků + `report.json`.
Vzor názvu `{a|b}-{desktop|mobile}-NN-nazev.png` (desktop 1440 px, mobil 390 px):
`00-obchod`, `01-napoveda` / `01-poradce`, `02-mlzeni`, `03-mlzeni-vlastni-helma`, `04-mlzeni-nova-helma`, `05-dalnice`,
`06-dalnice-rozpocet`, `07-dalnice-po-souhlasu`, `08-dest`, `09-dest-nepromokave`, `10-pohlavi`, `11-vsechny-vysledky`, `12-boty-44`.
Snímky výchozí stránky 0.6.4: `data\discovery-next\screenshots\rules\`.

## 6. Omezení a otevřené body

- **Volba vlastníka A/B zbývá.** Před doladěním nebo přepisem zbytku widgetu je potřeba vědět, kterým směrem jít; přesná preferovaná
  podoba není známa (vlastník snímky nedodal). Prosím o hodnocení 1–10 vzhledu A, vzhledu B a výběru u stejných 10 vět.
- Katalog nemá samostatná plexi ani vložky Pinlock – poradce to říká a nic nedomýšlí. Vlastní helmu najde jen podle přesného kódu
  nebo značky + modelu v katalogu; skutečné názvy (např. reálné značky) ve smyšleném katalogu nejsou.
- „Dálnice“ je stále jediný slot užití; částečné shody jen pro něj. Rozpočtové hranice 3 000 / 5 000 / 8 000 Kč jsou pevné.
- Prototypy jsou jen světlé (tmavý vzhled má výchozí stránka 0.6.4). Košík, účet a detail objednávky jsou v ukázce jen zástupné.
- Změna NEBO se projeví i ve výchozí stránce 0.6.4 (stejné API): místo otázky ukáže sjednocený seznam.
- Otevřené dál: nálezy statické kontroly sběru událostí v PR #12 (retence, indexy, vazba na generaci, hodnoty od klienta, potvrzení) –
  oddělit před pilotem učení 0.7; 70k výkon na síti; skutečný autorizovaný katalog, práva k datům a fotky.

## 7. Bezpečnost a Git

- Nic necommitnuto ani pushnuto. V Gitu nejsou snímky, databáze, události, `owner-065.json` (vše v `data/discovery-next/`).
- Nové soubory: `discovery_next/advisor.py`, `eval_065.py`, `browser_065.py`, `web/a.html`, `web/b.html`, `web/shop.css`,
  `web/variant-a.css|js`, `web/variant-b.css|js`, `web/advisor-core.js`, `test_discovery_next_065.py`, tento report.
- Změněné: `adaptive.py` (pole `advisor`, parametr `owned`, sjednocení pohlaví), `search.py` (ověření `gender_choice`), `labels.py`
  (popisky), `server.py` (`owned` v API v1 a v klíči cache), `demo.py` (trasy A/B), `complete.py` (našeptávač bez poradce),
  `__init__.py` (verze 0.6.5), `browser_check.py` (1 krok), 2 testovací moduly (5 testů).
- Žádné vložené skripty (CSP `script-src 'self'`), veškerý text se vkládá jako `textContent`, `owned` je omezen na 80 znaků.
