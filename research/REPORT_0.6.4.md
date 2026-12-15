# Discovery Next 0.6.4 – doporučení a základ učení

Větev `dev/discovery-next-0.6.4` (základ `4872aa7`). **Stav: checkpoint commitnut a pushnut na `dev/discovery-next-0.6.4` ke kontrole CTO; nemergnuto, nic nenasazeno.**
Bez placených služeb, bez nových modelů, bez 70k vektorů, bez externího měření. BGE-M3 zůstává vypnutý, výchozí cesta je jen pravidla.
Vizuální přijetí rozhoduje vlastník – automatické testy neprokazují „prémiovost“.

## 1. Základ před změnou
- `python -m unittest discover -v`: **535/535 OK** (103 s).
- 10 vět vlastníka na `synthetic-demo-v3` (kód 0.6.3), skutečný stav:

| Věta | Hodnocení vlastníka | Kód 0.6.3 | Příčina |
|---|---|---|---|
| Mrznou mi prsty na motorce | správně | 22 rukavic | – |
| Vyklopna helma do 3000 | správně | 8 helem | – |
| Chci komunikovat se čtyřmi kamarády | správně | 11 interkomů (≥5 jezdců) | – |
| Hledám boty velikost 44 do 4000 Kč | správně | 6 bot | první výsledek měl velikost 44 **není skladem** (UX) |
| Pračka | správně | žádné výrobky | – |
| Mlží se mi plexi na helmě | částečně | otázka + 1 tlačítko | politika 0.6.3 (záměr), ne chyba |
| Chci jezdit v dešti | částečně | otázka na typ oděvu | politika deště bez schválení neměníme |
| Pánská nebo dámská bunda | částečně | otázka | **chyba UI**: podmínka „gender_choice“ (interní klíč) |
| Chci helmu na dálnici a nosím brýle | špatně | „neumíme ověřit: dálnici, nosím“ | **chyba parseru** („nosím“) + chybějící poctivá odpověď na „dálnici“ |
| Nechci rukavice z pravé kůže | špatně | 13 výrobků „ne rukavice, materiál pravá kůže“ (bundy, boty) | **chyba parseru**: zápor přiřazen typu výrobku |

Z hodnocení nelze zjistit přesná ID výrobků, která vlastník považoval za špatná.

## 2. Co se změnilo
**A – widget (jen `/next/demo`; staré trasy a API beze změny, jen přidaná pole `recommendation`, `intent`, `ranking`)**
- Odpověď je krátká věta + **jeden doporučený výrobek a nejvýše dvě alternativy**; „**Zobrazit všech N výsledků**“ otevře dosavadní seznam
  s filtry, řazením, stránkováním a porovnáním (a tlačítko „Zpět na doporučení“). První vykreslení nenačítá velkou mřížku.
- Doporučení (`discovery_next/recommend.py`) vybírá jen z ověřených výsledků první stránky. **„Doporučujeme“ jen při ověřeném rozdílu**:
  skladem v **té jedné variantě, kterou ověřovač potvrdil** (stejná varianta dává cenu i velikost; jiné velikosti se neberou v úvahu,
  mohou porušovat rozpočet či velikost), zatímco jiné shody ne. Jinak **neutrální „Doporučené shody“**
  ve stabilním pořadí, bez vymyšlených výhod. Alternativa „Levnější o X Kč“ jen s ověřenou cenou a splněnými podmínkami.
  Přesný kód → „Přesná shoda podle kódu“. Výslovné řazení podle ceny (filtr nebo „nejlevnější“) → rovnou seznam, bez doporučení.
- Důvody jsou krátké fráze z kontrol, které prošly, a z údajů katalogu: „vyhřívané“ / „zateplené“, „spojí až 8 jezdců“,
  „velikost 44 skladem“, „bez pravé kůže (úplný výčet materiálů)“, „v rozpočtu do 3 000 Kč“. Neznámý sklad nikdy není důvod.
- Vzhled: nová typografie, hierarchie, karta doporučení, alternativy, upřesňující otázky jako volby, tmavý režim, 320/390/1440 px,
  klávesnice a fokus zachovány, žádné externí skripty, obrázky jen neutrální ilustrace kategorie (fotky závisí na datech).
- **Doplňky** jen z výslovného seznamu vazeb (`--relations`, druhy „komplet“/„příslušenství“, nikdy kompatibilita, nikdy díl,
  nikdy stejný typ jako hledaný). Zobrazí se až po kliknutí „Hodí se k tomu“. Syntetický katalog vazby nemá;
  `python -m discovery_next.recommend` vytvoří **smyšlené** demo vazby (bunda + kalhoty stejné značky a barvy) mimo Git.

**B – chyby z dotazů vlastníka (obecně, ne podle vět)**
- Zápor + typ výrobku + jeho vlastnost („nechci rukavice z pravé kůže“, „nechci helmu v černé barvě“): zápor patří vlastnosti
  (`queryplan.MODIFIER_GAP`). Holý zápor typu („nechci rukavice“, „nechci rukavice ani bundu“) dál vylučuje typ.
  „Bez pravé kůže“ potvrdíme jen s **úplným** výčtem materiálů; smíšené/neúplné ne. Výsledek: 19 rukavic (dříve 13 jiných výrobků).
- „nosím / nosíme brýle“ = slot „pro brýle“ (rozšířen tvar slovesa, ne věta).
- „dálnice“ = nový slot `usage` (nikdy ověřený ani odhadnutý z ceny či typu): odpověď vysvětlí, že vhodnost pro dálnici
  (hlučnost, aerodynamika) katalog neuvádí, ponechá „pro brýle“ a nabídne „Hledat bez: na dálnici“ → 53 helem pro brýle.
- „pánské nebo dámské“: podmínka má zákaznický popis „pánské nebo dámské (upřesněte)“.
- Novým testem nalezena **starší chyba**: „z umělé kůže“ se četlo jako pravá kůže (slovo „umělé“ zůstalo nepřečtené, takže
  systém odmítl – nebylo to falešné potvrzení). Nyní umělá kůže.
- „barva“ vedle barvy („v černé barvě“, „barva černá“) se čte s barvou.
- **Beze změny politiky**: déšť (voděodolné vs. nepromokavé), mlžení plexi u vlastní helmy (otázka), přesné pohlaví, kódy, kompatibilita.

**C – lokální sběr a experiment (`discovery_next/learning.py`)**
- `--events` (jen s `--demo`): `POST /next/demo/events`, `GET /next/demo/events/status`, `POST /next/demo/events/clear`.
  Jen z vlastní stránky (Host + Origin), jen `application/json`, max 4 KB. Bez `--events` zápis 405, stav 404. Ostatní trasy jen čtení.
- Na stránce je sběr **vypnutý** a po každém načtení znovu vypnutý; zapíná se viditelným zaškrtnutím, mazání tlačítkem.
- Událost: `impression` (zobrazená ID a pořadí), `click`, `expand_all`, `feedback` (užitečné/neužitečné), `filter` (jen název),
  `clarification`; `simulated_conversion` jen jako výslovně simulovaná. Náhodné ID stránky a zobrazení (16 hex, neukládá se v prohlížeči),
  server sám doplní klienta (tenant), generaci katalogu, verzi řazení a čas zaokrouhlený na minutu. **Bez textu dotazu, jména,
  e-mailu, IP, User-Agentu, URL a trvalého identifikátoru.** Klik se uloží jen k výrobku, který stejné zobrazení ukázalo; opakování se zahodí.
  Uchování 7 dní, max. 5 000 událostí / 2 MB. Klienti oddělení. Klik není fakt o výrobku.
- Offline experiment: agregace podle záměru (kategorie + klíče podmínek) a výrobku, korekce pozice 1/log2(pořadí+1),
  minimum 20 zobrazení, klik jednou za zobrazení, výslovná zpětná vazba váží víc. Výsledek posune výrobek **jen uvnitř první stránky
  ověřených shod** (každý výrobek **nejvýše o 2 místa** nahoru či dolů – zaručeno algoritmem a testováno na 300 náhodných pořadích), nikdy nepřidá ani neodebere výrobek, nikdy u kódu ani u řazení
  podle ceny. Zapíná se jen `--experimental-ranking SOUBOR`; návrat = restart bez něj. Žádné živé ani automatické učení.
- **Simulace** (`learning replay`, 600 simulovaných relací, 247 kliků; ne zákazníci): průměrné pořadí skrytě oblíbeného výrobku
  6,2 → 4,47, největší posun 2 místa; stejné výrobky ve všech případech. To ukazuje jen mechaniku, ne přínos – kliky nejsou důkaz relevance.
- Přehled (dashboard) odložen na 0.7.0.

## 3. Testy a výsledky (skutečně spuštěno)
- `python -m unittest discover -v`: **575/575 OK** (535 původních beze změny + 40 nových v `test_discovery_next_064.py`:
  jazyk, doporučení, vazby, validace událostí, retence, duplicity, oddělení klientů, server se sběrem vypnutým/zapnutým, experiment).
- `node --check` widget.js, page.js, web/sdk/discovery.js: OK.
- `python -m discovery_next.eval_064` (10 vět vlastníka + navazující krok, regrese, ne holdout): **11/11** chování podle zadání CTO,
  **0** porušení podmínek u zobrazených výrobků. Na kódu 0.6.3 se chovaly chybně 3 věty (dálnice, kůže, interní klíč u pohlaví), viz tabulka v oddílu 1.
- Zmrazené sady beze změny (stejné výsledky na kódu 0.6.3 i 0.6.4): TEST062 **79/96**, 0 falešných potvrzení; DEV062 **55/60**;
  INTENT063 **45/50**, 1 falešné potvrzení („mokré ruce v dešti, co s tím“) – známé selhání z 0.6.3, štítky nezměněny.
- Edge (Playwright, `--channel msedge`, Edge 159): **439 kontrol, 0 chyb**, 1440/390/320 px, světlý i tmavý vzhled, kontrast AA,
  pojmenované ovládací prvky, cíle ≥ 24 px, bez vodorovného přetečení, bez chyb konzole, bez požadavků mimo server,
  klávesnice, zrušení starších dotazů, sběr vypnutý do zaškrtnutí, uložení zobrazení/otevření/hodnocení/rozbalení, smazání.
  Lokální odezva v prohlížeči (600 výrobků, smyšlená data) p50 ≈ 34–37 ms – jen smoke, **ne** výkonové tvrzení.
- Výkon 70k: **neměřeno** (spárovaný běh na síťovém napájení dál otevřený). Vyhledávací jádro se nezměnilo; doporučení pracuje jen s první stránkou.

## 4. Snímky (mimo Git: `data/discovery-next/` je v `.gitignore`)
`data\discovery-next\screenshots\rules\` – 101 snímků, hlavní:
`desktop-light-30-doporuceni.png`, `desktop-dark-30-doporuceni.png`, `mobile-light-30-doporuceni.png`, `narrow-light-30-doporuceni.png`,
`*-31-vsechny-vysledky.png`, `*-32-neutralni-shody.png`, `*-33-bez-kuze.png`, `*-34-dalnice.png`, `desktop-light-35-hodnoceni.png`,
`*-36-doplnky.png`, `*-01-domu.png`, `*-08-upresneni.png`. Report `report.json` ve stejné složce.

## 5. Příklad odpovědí (synthetic-demo-v3)
- „Hledám boty velikost 44 do 4000 Kč“ → „6 ověřených shod. Doporučujeme ten, který splňuje vše a je skladem ve vaší velikosti.“
  Doporučeno: KV-000546 (3 360 Kč; v rozpočtu do 4 000 Kč, velikost 44 skladem); alternativy BS-000006 „Levnější o 2 261 Kč“ a QX-000261 (44 není skladem).
- „rukavice skladem“ → neutrální „Doporučené shody“ (sklad je podmínka, nic dalšího ověřeného výrobky nerozlišuje).
- „Vyklopna helma do 3000“ → doporučena BS-000105 (skladem 14 ks ve velikosti M, tj. v ověřené variantě), jedna ze shod ve své variantě skladem není.
- „Mrznou mi prsty na motorce“ → doporučeny zateplené rukavice skladem; alternativa vyhřívané.
- „Nechci rukavice z pravé kůže“ → 19 rukavic, každá s úplným výčtem materiálů bez pravé kůže.

## 6. Omezení a otevřené body
- Vizuální a obchodní přijetí vlastníkem zbývá (doporučuji projít 10 vět znovu a ohodnotit 1–10 vzhled a výběr).
- Rozlišovací údaj doporučení je zatím jen sklad; další (např. úplnost ochrany proti vodě, certifikace) až s reálnými daty a schválením.
- Smyšlený katalog má jen ilustrace; skutečné fotky a vazby doplňků závisí na datech obchodu.
- Sběr je jen lokální ukázka, ne produkční řešení; žádné tvrzení o souladu s GDPR. Data skutečných zákazníků nepoužita.
- „dálnice“ je jediný nový slot užití; další situace (okruh, terén) až po schválení.
- 70k spárovaný výkonový test na síti, nezávislé hodnocení prodejcem a reálný autorizovaný katalog zůstávají otevřené.

## 6a. Kontrola před commitem (CTO, 2026-12-15) – nalezeno a opraveno
1. **Sklad, cena a velikost z jedné varianty**: dříve se bez zadané velikosti bral sklad z libovolné varianty (i dražší než rozpočet),
   cena z ověřené varianty. Opraveno: jen ověřená varianta; test `test_stock_price_and_size_come_from_the_same_eligible_variant`.
   Důsledek: „Vyklopna helma do 3000“ je nyní „Doporučujeme“ (ověřený rozdíl skladu), dříve neutrální.
2. **Filtry**: „Zpět na doporučení“ s filtrem filtry mazalo, odpověď na upřesnění také. Opraveno; doporučení se počítá i s filtry
   (server je bere jako podmínky). Kontrola v Edge „zpět zachová filtr zákazníka“.
3. **Přiřazení kliků**: po „Načíst další“ šel klik na výrobek z první stránky k novému zobrazení a server ho odmítl (400).
   Nyní widget pamatuje, které zobrazení výrobek ukázalo; kontrola v Edge (202). Zobrazení nesou skutečná ID a pořadí (offset).
4. **Bez textu dotazu a osobních údajů**: ověřeno – validace povoluje jen vyjmenovaná pole, záměr jsou jen kategorie a klíče podmínek
   (nepřečtená slova se nikdy neposílají; test `test_intent_carries_no_query_words`), server neukládá IP ani hlavičky.
   Klíče podmínek mohou obsahovat hodnoty z katalogového slovníku (značka, model vozidla, certifikace) – nejsou osobní, ale jsou to slova katalogu.
5. **Maximální posun experimentu**: dříve až 3 místa, dokumentace slibovala 2. Nové řazení s pevnou mezí; test na 300 náhodných pořadích.

Zbývající známá omezení: tlačítka upřesnění ukazují počet ověřených výrobků bez UI filtrů (v praxi se otázka s filtry nevyskytuje);
když prohlížeč odešle zobrazení s více než 16 podmínkami, server ho odmítne a kliky z něj se neuloží (hledání to neovlivní).

## 7. Bezpečnost a Git
- Commit ke kontrole CTO jen na `dev/discovery-next-0.6.4`, nemergnuto. V Gitu nejsou události, snímky, databáze, demo vazby ani report vlastníka (vše v `data/discovery-next/`).
- Nové soubory: `discovery_next/recommend.py`, `learning.py`, `eval_064.py`, `test_discovery_next_064.py`, tento report.
