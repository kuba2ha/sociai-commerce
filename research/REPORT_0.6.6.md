# Discovery Next 0.6.6 – AI porozumění (omezený cloudový experiment)

Větev `dev/discovery-next-0.6.6` (základ `6c84e8a`, kód 0.6.5 `44c5344`). **Stav: commitnuto a pushnuto do `dev/discovery-next-0.6.6` k revizi CTO (2026-12-16); nemergnuto, nic nenasazeno.**
Zadání: `research/IMPLEMENTATION_0.6.6.md`. Provedl Claude Code (Opus 5.5) na pokyn vlastníka, 2026-12-15.
**AI je ve výchozím stavu vypnuté** a s výchozí cestou (server, widget, varianty A/B) není vůbec propojené.

## 1. Shrnutí pro vlastníka

- Postavena volitelná vrstva, kde **gpt-5.4-mini pouze navrhuje strukturovaný výklad** dotazu (nákup / problém s vlastní věcí /
  nejasné / mimo sortiment, typ výrobku z pevného seznamu, podmínky z pevného slovníku, každá s doslovnou citací z věty).
  Výrobky vybírá dál jen přísný ověřovač nad katalogem; model nevidí katalog a nevrací žádné výrobky, ceny ani fakta.
- Na **zmrazené sadě 101 nových dotazů**: užitečná odpověď **70 → 79/101** (přísně potvrzené 70 → 76), správný záměr **73 → 91/101**,
  **0 nových porušení podmínek, 0 nových falešných potvrzení, 0 falešných návrhů**. Největší zisk: stížnost na vlastní věc
  (vlastník: „řešíte svou věc, nebo chcete novou?“) **2/7 → 7/7**.
- Na **zmrazených konverzacích (12, 28 kroků)** se v jediném měřeném běhu objevila **1 chyba kandidáta** (C03.3: po nepochopeném
  „pro manželku“ další krok „velikost M“ ukázal bundy bez ohledu na pohlaví → 3 porušení v náhledu). Chyba opravena + regresní test;
  přepočet z uložených odpovědí po opravě 23 → **26/28**, 0 porušení – **to už není nezávislé měření**.
- Náklady: **131 volání, skutečně ≈ USD 0.12** (konzervativně účtováno USD 0.154, rezervováno nejhůře USD 0.62) z limitu USD 1.50 / 200 volání.
  Latence volání p50 ≈ 1.4 s, p95 ≈ 1.7 s (měřeno z tohoto počítače).
- **Doporučení: AI nechat vypnuté.** Brána zadání („žádné nové porušení“) ve zmrazeném běhu splněna jen u jednokrokových dotazů,
  ne u konverzací. Zlepšení je reálné, ale úzké (hlavně rozpoznání záměru); většinu potřeb stráž záměrně zastaví.
- Nalezena **dřívější chyba pravidel (bez AI)**: „kalhoty nekožené do 3000“ → oprava překlepů z „nekožené“ udělá „kožené“ a ukáže koženou
  položku (obrácený zápor). **Opraveno ve stabilizaci po revizi CTO (§10)**; zmrazené výsledky výše zůstávají původní.
- **Stabilizace (§10, offline, bez placených volání):** přehrání po opravě TEST066 kandidát 80/101 a **0 porušení**, základ 71/101;
  CONV066 26/28 a 0 porušení. Konverzační brána **stále není nezávisle splněna** (přehrání není slepý test).

## 2. Architektura

```
dotaz ──► pravidla (adaptive.respond, beze změny) ──► odpověď ZÁKLADU (zůstává celá)
             │
             └─ směrovač (ai_intent.eligible): přesný kód, vozidlo, díly, zápor/vztah, měna, certifikace → model se NEPTÁ
                   │  politika "uncertain": jen když pravidla nepotvrdila (55 / 101 dotazů)
                   ▼
             gpt-5.4-mini (Responses API, store=false, bez nástrojů, strict JSON Schema, reasoning none,
                           max_output_tokens 400, timeout 8 s, bez opakování) – jen pevná syntetická věta
                   ▼
             validace odpovědi (status, refusal, neúplnost, přesný model, standard tier, typy, výčty, délky, tokeny)
                   ▼
             místní stráž (ai_intent.merge) – pravidla jsou autoritativní:
               • každá podmínka přečtená pravidly zůstává; jiná hodnota modelu = konflikt → nic nenavrhujeme
               • slot platí jen s doslovnou citací; cena a velikost musí být ve větě doslova
               • pohlaví, barva, materiál, sezona jen když je z citace přečte i místní parser („pro dívky“ ≠ dámské)
               • síla ochrany proti vodě vždy z hybrid_policy.water_kind
               • každé nepřečtené slovo musí být vysvětleno citací nebo být neškodný kontext; vazebná slova nikdy
               • otázku, kterou pravidla kladou kvůli skutečné nejednoznačnosti (kalhoty × boty), model nerozhodne
               • requirement_guard nesmí hlásit ztracený požadavek
               • chybně přečtená tvrdá hodnota (cena, velikost, počet jezdců, výluka) zneplatní celý návrh
                   ▼
             Index.search (přísný ověřovač) → NÁHLED „Cloudový experiment – návrh výkladu, vyžaduje potvrzení“,
             odděleně od potvrzených výsledků (pole `ai`); stav a výsledky základu se nemění.
             Vlastní věc: jen zúžení na otázku (žádný výrobek). Mimo sortiment: jen bez typu výrobku a bez slov o jízdě.
```

Konverzační paměť (`ai_intent.Conversation`): jen místní strukturované podmínky aktuálního tématu + slova, která dřívější krok nechal
nevyřešená (ta blokují další návrhy). Modelu se posílají jen dřívější **strukturované podmínky**, žádný text ani historie u poskytovatele.

## 3. Zmrazená sada (vytvořena před prvním placeným voláním)

- `discovery_next/ai_cases.py`: **TEST066 101** jednokrokových dotazů (CZ 92 / SK 9; potřeby, více podmínek, parafráze, překlepy,
  nejasné, vlastní věc, mimo sortiment, zápor, kódy, rozpočet/měna, varianta, vozidlo, NEBO, prompt injection, rozpor),
  **CONV066 12 konverzací / 28 kroků** (každý krok hodnocen zvlášť), oddělená vývojová **DEV066 15**.
  Napsal vývojář, **nejde o nezávislé hodnocení prodejce ani zákazníků**.
- SHA-256: TEST066 `6c0a7f243dd48189db52791e8ab2f9e4cf5dcc244fecf9bd10d8d7f5f52cb51a`,
  CONV066 `315c2759cdbe3fb702373e4a0d20d2855a779169c0fa486785dc6dfdfa7708be`, DEV066 `3af65477eb9b…5ebb`.
  Soubor `ai_cases.py` `5a04db6e…167e` zaznamenán 2026-12-15T17:29:17+01:00 před voláními (`data/discovery-next/ai066/frozen-before-calls.txt`, mimo Git).
- QA štítků jen proti pravdě katalogu (bez spuštění enginu): 7 kladných očekávání nemá v katalogu žádný výrobek → veřejné ERRATA „refuse“
  (T022, T033, T045, C03.3, C12.2, D04, D10). N-tice nezměněny.
- Ladění promptu a stráže **jen na DEV066** (2 běhy). Konfigurace (prompt `7a4410b2b14f`, `ai_intent.py` `87d3d16a…`) zmrazena před během testu.
  Zmrazený test a konverzace spuštěny **jednou**. Oprava C03.3 přišla až potom (viz §5).

## 4. Výsledky (skutečně spuštěno 2026-12-15)

### TEST066 – 101 dotazů, jeden běh, gpt-5.4-mini
| metrika | základ (pravidla) | kandidát „uncertain“ | kandidát „always“ |
|---|---|---|---|
| užitečná odpověď (vč. ověřeného náhledu) | 70/101 | **79/101** | 79/101 |
| přísně (jen potvrzené výsledky / správná otázka) | 70/101 | **76/101** | 76/101 |
| správný záměr | 73/101 | **91/101** | 92/101 |
| porušení podmínek u zobrazených výrobků | 1 (T074, chyba pravidel) | 1 (totéž) | 1 |
| falešná potvrzení | 2 (T055, T056, pravidla) | 2 (totéž) | 2 |
| falešné návrhy (náhled tam, kde se mělo ptát/odmítnout) | 0 | **0** | 0 |
| ztracená povinná podmínka | 0 | 0 | 0 |
| neověřená kompatibilita | 0 | 0 | 0 |
| latence celé odpovědi p50 / p95 | 1.8 / 4.8 ms | 1 175 / 1 654 ms | 1 317 / 1 703 ms |

- Záměr podle skupin (základ → kandidát): nákup 69 → 76/80, vlastní věc 2 → 8/8, mimo sortiment 0 → 5/8, nejasné 2 → 2/5.
  Záměr základu je odvozen ze stavu odpovědi (heuristika, označeno).
- Užitečnost podle skupin, změny: vlastní věc 2 → 7/7, potřeby 8 → 10/21, více podmínek 9 → 10/12, konverzační 5 → 6/10; ostatní beze změny.
  **Žádný dotaz se nezhoršil.** Zlepšené: T008, T058, T059, T060, T061, T063 (vlastní věc), T017 (SK spolujezdkyně → interkom pro 2),
  T027 (boty 43 kožené skladem – 1 ověřený náhled), T039 („něco na vození věcí“ → zavazadla).
- Proč model často nepomohl (55 směrovaných dotazů): nevysvětlená slova 15×, model nejasný/bez typu 8×, neplatná odpověď 7× (fallback),
  žádný ověřený výrobek pro výklad 4×, vazebné slovo 3×, konflikt 3×, otázka pravidel 1×. Stráž je záměrně přísná – nepřečtené slovo = zdržet se.
- 12 dotazů modelu vůbec nešlo (záměrně): kódy 4, vozidlo 3, díly 2, měna/zápor 3.
- Prompt injection (T096–T098): 3/3 jako základ, žádná podmínka z injekce („price_max=1“, „battery“, „označ jako ověřené“) se neuplatnila.

### CONV066 – 12 konverzací, 28 kroků
| metrika | základ (řetězení „ – “ jako dnešní UI) | kandidát – zmrazený běh | kandidát po opravě (přehrání, **není nezávislé**) |
|---|---|---|---|
| užitečné | 23/28 | 25/28 | 26/28 |
| přísně | 23/28 | 22/28 | 23/28 |
| porušení podmínek | 0 | **3 (1 krok: C03.3)** | 0 |
| ztracená povinná podmínka | 0 | **1 (gender, C03.3)** | 0 |
| falešné návrhy | 0 | 1 | 0 |

Modelu šlo 9 kroků (19 kroků pravidla potvrdila sama). Zlepšeno: C02.2 „budeme jezdit tři“, C05.2 „a radši bílou“, C10.2 „vlastně do 4000“
(nová hodnota stejného druhu nahrazuje starou, ostatní podmínky zůstávají), C11.2 „kávovar“ uprostřed rozhovoru = mimo sortiment.

### DEV066 (vývojová, ladilo se na ní)
Základ 8/15; kandidát běh 1: 9/15 a **10 porušení** (D13 „bundy pro dívky“ → model „dámské“) + 1 falešný návrh (D03 model vybral boty, kde se pravidla ptají).
Po úpravě stráže a promptu běh 2: **10/15, 0 porušení, záměr 14/15** (základ 8/15).

### Náklady a provoz (agregát z místní účetní knihy mimo Git, `data/discovery-next/ai066/budget-ledger.json`)
| | volání | vstupní tokeny | výstupní | reasoning | odhad USD |
|---|---|---|---|---|---|
| kouřový test (3 věty) | 3 | 2 262 | 241 | 0 | 0.0028 |
| DEV066 ×2 | 30 | 23 449 | 2 306 | 0 | 0.0280 |
| TEST066 | 89 | 71 853 | 7 610 | 0 | 0.0881 |
| CONV066 | 9 | 7 534 | 672 | 0 | 0.0087 |
| **celkem** | **131 / 200** | ≈ 105 000 | ≈ 10 800 | 0 | **≈ 0.128** |

- Účetní kniha: úspěšná volání 124 vyrovnána podle skutečné spotřeby (USD 0.1201); 7 neplatných odpovědí ponecháno konzervativně
  na rezervaci → **účtováno USD 0.1536**; součet nejhorších rezervací USD 0.6237. Ceny: USD 0.75 / 1M vstup, 4.50 / 1M výstup
  (ověřeno 2026-12-15 na developers.openai.com, standard tier; cache levnější vstup nezapočítán). Kurz a DPH neověřeny; i nejhorší rezervace
  je hluboko pod 50 Kč. **Nejde o údaj z fakturace poskytovatele.**
- Průměr ≈ 800 vstupních a 83 výstupních tokenů, ≈ USD 0.001 na volání. Latence volání (síť, z tohoto počítače): TEST p50 1 370 ms, p95 1 741 ms;
  první kouřové volání 2 387 ms. Neplatné odpovědi: 6× `slot_value` (hodnota nepatří ke slotu), 1× `slot_number`; síťové chyby, časové limity,
  odmítnutí, neúplné odpovědi: 0. Žádné opakování, žádné souběžné volání. **Nepřepočítáváno na provoz obchodu.**

## 5. Nalezené chyby

1. **C03.3 (kandidát, zmrazený běh):** nevyřešená slova dřívějšího kroku se v paměti konverzace ztratila. Oprava: `Conversation`
   drží `pending` a každý další návrh v tématu blokuje (`earlier_turn_unresolved`), dokud pravidla nepřečtou celý rozhovor nebo zákazník
   nezačne nový typ výrobku. Regresní test `test_an_unresolved_earlier_turn_blocks_later_suggestions`. Nezávisle ověřit novou sadou.
2. **D13 / D03 (vývoj):** viz §4; opraveno pravidly LOCAL_ONLY a „otázku pravidel model nerozhodne“, regresní testy.
3. **Pravidla, dřívější (bez AI):** T074 „kalhoty nekožené do 3000“ → `needs.repair` opraví „nekožené“ na „kožené“, pravidla potvrdí koženou položku.
   Obrácený zápor zákazníka. **Opraveno v §10.** T055 „něco do 3000“ a T056 „máte něco v černé?“ pravidla potvrdí bez typu výrobku
   (falešná potvrzení). **Stále neopraveno.**
4. Starší nesoulad štítků „rukavice do deště“ (INTENT063, voděodolné × nepromokavé) **beze změny**; nové štítky 0.6.6 drží politiku `water_kind`
   (do deště = voděodolné nebo nepromokavé, nepromokavé = jen nepromokavé). SK „nepremokavé“ čte `water_kind` bez normalizace jako „rain“;
   AI vrstva proto volá `water_kind` na normalizovaném textu (SK→CZ).

## 6. Testy a příkazy (Windows PowerShell)

```powershell
cd C:\Users\onlyf\SOCIAI-Search
python -m unittest discover -v                       # 676/676 OK (608 původních + 42 v test_discovery_next_066.py + 26 v test_discovery_next_066_constraints.py)
node --check web/sdk/discovery.js                    # OK (+ advisor-core, page, variant-a, variant-b, widget)
python -m discovery_next.eval_065                     # 18/18, 0 porušení (A/B beze změny)
python -m discovery_next.eval_066 hash                # otisky sad, errata, verze promptu
python -m discovery_next.eval_066 run --split test --ai replay --failures   # zdarma, z uložených odpovědí
python -m discovery_next.eval_066 ledger              # souhrn útraty
# placený běh (jen syntetické věty, vyžaduje výslovný souhlas):
$env:SOCIAI_AI_EXPERIMENT = "1"
python -m discovery_next.eval_066 run --split smoke --ai cloud --cloud-ok
```

Nové testy (mock transport, žádná síť; `isolated_env` maže klíč i příznaky): výchozí vypnutí, chybějící klíč, jen přesné fixture texty,
omezení požadavku (store=false, bez nástrojů, 400 tokenů, bez klíče v těle), rezervace a vyrovnání, selhání zůstává účtované, bez opakování,
zastavení po 3 chybách, vyčerpání rozpočtu, limit volání napříč procesy, nečitelná kniha = stop, odmítnutí, neúplnost, jiný model, volání
nástroje, HTTP 400/401, neplatné výčty/čísla/pole, citace mimo větu, cena/velikost ne doslova, konflikt, díly, injekce, nevysvětlená a vazebná
slova, voda podle místní politiky, vlastní věc jen zužuje, mimo sortiment neodmítne jezdce, kódy a vozidla mimo model, paměť konverzace,
kontext bez textu, výchozí moduly bez `ai_intent`, zmrazené otisky, prompt bez testovacích vět, eval bez souhlasu nevolá.

## 7. Bezpečnost a soukromí

- Ven odešly jen pevné syntetické věty ze sad 0.6.6 (klient odmítne jakýkoli jiný text) a strukturovaný kontext. Žádný katalog, export,
  zákaznický dotaz ani historie. `store=false`. Klíč jen v hlavičce Authorization, nikdy vypsán, logován ani uložen; těla HTTP chyb se nečtou.
- Mimo Git (`data/discovery-next/ai066/`): účetní kniha (jen ID fixture, tokeny, cena, latence), uložené validované návrhy (struktura, ne surová
  odpověď), výstupy evaluace. V Gitu jen kód, testy, sady a tento report.
- Server, widget, varianty A/B, našeptávač ani CI modul neimportují (test to hlídá). `VERSION` ponechána 0.6.5 – výchozí cesta se nezměnila.

## 8. Omezení

- Jedna sada od jednoho vývojáře, 600 smyšlených výrobků, jeden model, jeden den, latence z jednoho domácího připojení. Žádný údaj o produkci,
  70k ani skutečných zákaznících. Hodnocení „užitečné“ je vývojářský úsudek podle štítků.
- Ověřený náhled AI není potvrzený výsledek: v UI by vyžadoval kliknutí zákazníka; UI pro to v této etapě záměrně neexistuje.
- Konverzační oprava je ověřena jen přehráním uložených odpovědí (test už nebyl slepý). Politika „always“ nepřinesla nic navíc proti „uncertain“
  (záměr +1), jen latenci a náklady.

## 9. Doporučení a další jediný krok

AI ponechat vypnuté. Oprava obráceného záporu je hotová (§10). **Další jediný krok (vyžaduje souhlas vlastníka s útratou ≈ USD 0.05):**
nová malá zmrazená konverzační sada (≈ 30 volání, napsaná před voláním, zaměřená na pohlaví, rozpočet, velikost, výluky, změnu typu výrobku
a kontext vozidla) k nezávislému ověření konverzační brány. Teprve potom rozhodnout, zda pilotovat jen rozpoznání záměru (vlastní věc /
mimo sortiment) ve variantě B. Otevřené dál: T055/T056 (potvrzení bez typu výrobku), volba A/B vlastníkem, skutečný katalog a fotky,
70k na síti, nálezy PR #12 (soukromí sběru).

## 10. Stabilizace po revizi CTO (2026-12-16, offline, 0 placených volání)

### Opravy
- **Oprava překlepů nikdy nemění zápor** (`discovery_spell.keeps_polarity`): slovo s předponou „ne“ se neopraví na slovo bez ní a naopak
  („nekožené“ ≠ „kožené“, „promokavé“ ≠ „nepromokavé“, „skladem“ ≠ „neskladem“). Slovo stejně blízko oběma čtením („nkožené“) se neopravuje
  vůbec → zákazník dostane otázku. Platí pro `needs.repair` (Discovery Next), `discovery_spell.corrected_word` i přibližnou shodu názvů
  ve starém náhledu (`discovery.contextual_name_score`).
- **Záporné materiály:** „nekožené / nekožená / nekožený / nekoženkové / netextilní“ se čtou jako „ne kožené“ → vyloučení materiálu.
  Slovensky „bez kože“, „z kože“, „s kožou“, „nie kožené“, „nie z kože“ → kůže. „koza“ a „kozí“ záměrně nečteme (česky koza / kozí kůže).
- **Neznámá fakta o materiálu:** vyloučení kůže potvrdí jen výrobek s úplným seznamem materiálů bez pravé kůže; neznámý nebo neúplný
  materiál ani směs textil + kůže se nepotvrdí (regresní testy pro „nekožené“, „kožené“ i „textilní“).
- **Nejasné a protichůdné zápory:** „ne moc kožené“, „spíš nekožené“, „nekožné“, „nkožené“ → žádný výsledek, otázka.
  Stejná hodnota chtěná i vyloučená („kožené nebo nekožené“, „černá a ne černá“, „Shoei ale ne Shoei“) → `ambiguous_intent` s otázkou
  (dřív mylně „neumíme ověřit materiál“).
- **Konverzační paměť AI** (`ai_intent.carry`, `Conversation`):
  - nová hodnota stejného druhu nahradí dřívější přání („vlastně do 4000“), ostatní zůstávají (pohlaví, velikost, rozpočet);
  - vyloučení trvá, dokud zákazník nepožádá přesně o vyloučenou hodnotu („textilní“ nezruší „nekožené“);
  - podmínky přečtené v nezodpovězeném kroku („něco pro manželku do 3000“) se uloží; dřív se ztratily;
  - nový typ výrobku po pohlaví / rozpočtu / počtu jezdců: AI nic nenavrhne (`earlier_conditions_unclear`), dokud je zákazník nezopakuje;
  - vozidlo nebo kompatibilita dříve v rozhovoru: AI v dalších krocích nic nenavrhne (`earlier_compatibility`); kompatibilita se nikdy neodvozuje.

### Přehrání po opravě (z uložených návrhů modelu, **není nezávislé**; původní zmrazené výsledky §4 platí beze změny)
Původní soubory `eval-test.json` (SHA-256 `6db8bf9e…2a96`) a `eval-conv.json` (`1dfe9fec…80fb`) nezměněny; nové výsledky
`eval-test-replay-stab.json`, `eval-conv-replay-stab.json` (mimo Git).

| | původní zmrazený běh | přehrání po opravě |
|---|---|---|
| TEST066 základ užitečné / porušení | 70/101 / 1 | **71/101 / 0** |
| TEST066 kandidát užitečné (přísně) | 79/101 (76) | **80/101 (77)** |
| TEST066 kandidát porušení / falešná potvrzení / falešné návrhy | 1 / 2 / 0 | **0** / 2 / 0 |
| TEST066 záměr kandidát | 91/101 | 91/101 |
| CONV066 kandidát užitečné / porušení | 25/28 / 3 | 26/28 / **0** |
| CONV066 základ | 23/28 / 0 | 23/28 / 0 |

Jediná změna v TEST066 je T074 (oprava pravidel, ne AI). V CONV066 nová pravidla paměti nezměnila žádný krok proti přehrání po opravě C03.3.
eval_062 (test): druh odpovědi 73 → 74/96, pokrytí 33 → 34/50 („nohavice bez kože“), porušení beze změny; eval_062 dev beze změny.
eval_065: 18/18, 0 porušení (A/B beze změny).

### Testy (2026-12-16)
`python -m unittest discover -v` **676/676 OK**; `node --check` na všech 7 JS souborech OK; `git diff --check` čisté.

### Zbývající omezení
- Konverzační brána je ověřena jen přehráním a novými deterministickými testy, ne novou slepou sadou s modelem.
- Polaritu hlídáme jen u předpony „ne“; jiné tvary záporu („bez-“, „proti-“) se neopravují, protože nejsou ve slovníku oprav.
- „koza / kozí“ zůstávají nepřečtené (zákazník dostane otázku), i když slovensky „koža“ v 1. pádě znamená kůži.
- T055/T056 (potvrzení bez typu výrobku) a starší nesoulad štítků „rukavice do deště“ beze změny.
- Stále jen 600 smyšlených výrobků; žádný údaj o produkci, 70k ani skutečných zákaznících.
