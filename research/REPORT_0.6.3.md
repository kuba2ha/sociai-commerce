# Discovery Next 0.6.3 – záměr zákazníka a stabilizace

Větev `dev/discovery-next-0.6.3` (základ `9c8ceeb`). **Stav: checkpoint commitnut a pushnut na `dev/discovery-next-0.6.3` ke kontrole CTO; nemergnuto, nic nenasazeno.**
Bez stahování modelů, bez 70k vektorů, bez placených služeb, žádný cizí proces neukončen. BGE-M3 zůstává vypnutý.

## 1. Co se změnilo
- **Rozlišení nákupu a stížnosti** (`language.complaint`, `adaptive.complaint`): symptom na vlastním produktu
  („zamlžuje se mi plexi na helmě“, „zahmlieva sa mi prilba“, „promokají mi rukavice“, „tlačí mi brýle v helmě“)
  už nepřidá požadavek `anti_fog`/… a nic nepotvrdí. Systém se zeptá, zda zákazník helmu už má, nebo hledá novou,
  a nabídne jedno tlačítko (jen když jeho přesný následný dotaz má ověřené výrobky). Tlačítko posílá původní slova
  + výslovný nákup, takže cena, barva a vyloučení zůstávají. Výslovný nákup (chci, hledám, aby se nemlžilo,
  Pinlock…) vítězí a chová se jako dřív. Holý problém bez vlastnictví („mrznou mi prsty“) zůstává potřebou.
- Slova příznaku se nikdy nenechají nepřečtená vedle nákupu. Neznámé slovo vlastnictví („starou helmu“) dál vede k odmítnutí/doptání.
- `Adaptive.weather`: pryč „spolehlivě řeší Pinlock“; nově jen to, co katalog ověřuje (Pinlock v balení), bez záruky.
- Slovenské tvary: ktorá/ktorý/ktoré/ktorú, novú; „proti zahmlievaniu“; „nositelé brýlí“ → příprava pro brýle (slot, ne věta).
- Drobná oprava zobrazení: záporná barva se psala po písmenech („ne barva b nebo l…“), nyní „ne barva černá“.
- Nový scénář `browser_check.complaints`. Nové soubory: `eval_063.py`, `test_discovery_next_063.py`, `research/OWNER_ACCEPTANCE_0.6.3.md`.

## 2. Testy
- Základ před změnou: 517/517 OK. Po změnách: **535/535 OK** (517 původních + 18 nových), JS `node --check` OK.
- Zmrazený TEST062 (jen regrese, syntetický katalog 600): pravidla **77 → 79/96**, falešná potvrzení **2 → 0**, 0 porušení podmínek,
  0 neověřené kompatibility, otázky 9/11, pokrytí 33/50. Oba nahlášené případy se nyní ptají a nic neukazují.
- **INTENT063** (50 vět, SHA-256 `27f02f4b…65cf425`, psal vývojář po zavedení pravidla, před prvním během; není slepá ani nezávislá):
  0.6.2 kód **37/50**, falešná potvrzení 5 → 0.6.3 první běh **42/50**, falešná potvrzení 1. Skupina „stížnost“ 13/17 → 17/17, otázky 0/3 → 3/3.
  Po prvním běhu jsem **přidal obecné slovní tvary** (slovenské ktorá/novú/proti zahmlievaniu, „nositelé brýlí“) a odstranil
  příliš široké „nov*“ jako nákupní slovo; druhý běh **45/50** není nezávislý (laděno po spatření chyb). Seznam se nemění.
- Zbývající selhání INTENT063 (neskryto): „chci jinou“ / „chcem inú“ (neznámé slovo → doptání), „ne integrální, ale s ochranou proti mlžení“,
  „bílá integrální helma proti mlžení do 6000“ (v syntetice nic ověřeného → bez výsledku, podmínky neuvolněny),
  „mokré ruce v dešti, co s tím“ (1 falešné potvrzení: potvrdí rukavice na déšť; je to holý problém bez vlastnictví, hraniční),
  „rukavice do deště“: **5 „porušení“ je neshoda mého očekávání** (waterproof) s dokumentovanou politikou, že déšť přijímá i voděodolné. Štítek jsem nezměnil.
- Falešná potvrzení a tvrdá omezení jsou počítána odděleně (viz JSON, mimo Git).

## 3. Prohlížeč (Edge 159, Playwright, pravidla, bez modelu)
`python -m discovery_next.browser_check --channel msedge`: **365 kontrol OK, 0 selhání**, 77 snímků (ignorováno Gitem, `data/discovery-next/screenshots`).
Pokryto: desktop/mobil/úzké, světlý i tmavý vzhled, klávesnice (tlačítko odpovědi fokus + Enter), nová otázka, zachování ceny a vyloučení,
výslovný nákup, přesný kód, filtry, žádné požadavky mimo server, žádné chyby v konzoli. UI nepřepracováno.
Příkazy a otázky pro vás: `research/OWNER_ACCEPTANCE_0.6.3.md`.

## 4. Zdroje a výkon 70k (syntetika, loopback, cache vypnutá, 300 požadavků/úroveň, 178 dev dotazů, `bench-70000-v3`)
Předběžně: volná RAM 5,1–5,7 GB z 15,7 GB (dost na jeden server ~0,8 GB; běhy sekvenčně), disk 110 GB volných.
**Napájení: baterie (81 %), ne síť.** To je zásadní omezení: dřívější měření CTO jsou ze sítě a notebook je na baterii asi 3× pomalejší.

| Běh | Verze | 1 uživatel p50/p95/p99 ms | 10 uživatelů p50/p95/p99 ms | req/s (10) | chyby |
|---|---|---|---|---|---|
| 1 | 0.6.1 (`c842068`) | 47 / 96 / 128 | 452 / 725 / 861 | 21,6 | 0/600 |
| 1 | 0.6.3 | 51 / 113 / 145 | 521 / **2 365** / 3 445 | 14,3 | 0/600 |
| 2 (opačné pořadí) | 0.6.3 | 33 / 69 / 91 | 375 / **533** / 593 | 27,0 | 0/600 |
| 2 | 0.6.1 | 35 / 71 / 91 | 358 / **511** / 543 | 28,2 | 0/600 |

Interpretace: běh 1 u 0.6.3 byl výkyv baterie/rušení (po 2. běhu zmizel); ve 2. běhu jsou verze v šumu (p95 533 vs 511 ms).
**Cíl p95 ≤ 500 ms při 10 uživatelích NENÍ na baterii splněn u žádné verze** (511 a 533 ms), a nelze ho tak potvrdit ani vyvrátit; je třeba zopakovat na síťovém napájení.
Žádné chyby, RAM po startu 777 MB, start 45–65 s (závisí na stavu stroje). Rozptyl mezi běhy je větší než rozdíl verzí, proto netvrdím zlepšení ani zhoršení.
Cache-on neměřeno. 25/50/100 uživatelů neměřeno. Souběžně s během 1 jsem jen četl/psal soubory a hlídal běh.

## 5. Reloady 70k (0.6.3, 6 vynucených reloadů, `freeze`, dotazy včetně překlepu)
RSS 777,5 → 818 → 809 → 848 → 837 → 876 → 865 MB (po 7 generacích +88 MB, kolísá ±40 MB, bez monotónního trendu zrychlení);
`indexes_alive` = 1 v každé generaci, `gc_garbage` 0, zmrazených objektů +34 na reload (0.6.1: ~3 935), načtení ~45 s, dotaz p50 27–34 ms.
Závěr: jeden aktuální index, staré generace se uvolňují, paměť má plató v pásmu. **Lifecycle `gc.freeze` je pro 6 reloadů na 70k potvrzen**; dlouhodobý provoz (stovky reloadů) neměřen.
Srovnání s 0.6.1 ve stejném běhu neděláno (dříve zaznamenaných 777 → 1 164 MB není stejný běh).

## 6. Nezměřeno / omezení
- Výkon p95 ≤ 500 ms: potřeba síť/AC (nebo stolní PC 128 GB). Sémantické HTTP a BGE-M3 neměřeny (vypnutý). Cache-on neměřeno.
- Vše je syntetika vytvořená vývojářem. Skutečný katalog, nezávislé hodnocení prodejce a produkční bezpečnost zůstávají otevřené.
- HNSW výhoda u velkých katalogů je **hypotéza**, v této větvi neměřená.
- Stav 0.6.2 opraven v reportu/changelogu/roadmapu/docs: je commitnuto `81deb89`, pushnuto, draft PR #10.
- Porovnání („co je lepší“) nemá nové funkce; použije se stávající ověřené porovnání nebo doptání.

## 7. Příkazy
```powershell
python -m unittest discover -v
node --check web/sdk/discovery.js
python -m discovery_next.eval_062 test --failures
python -m discovery_next.eval_063 run --failures
python -m discovery_next.browser_check --channel msedge
python -m discovery_next.loadtest --sizes 70000 --users 1 10 --requests 300 --out data/discovery-next/bench/report-0.6.3.json
python -m discovery_next.reload_audit --db data/discovery-next/bench/bench-70000-v3.sqlite3 --reloads 6 --mode freeze
```
Další jediný krok: zopakovat párový výkon 70k na síťovém napájení a pak demo akceptace vlastníkem.

## 8. Dodatek po kontrole CTO: závěrečný výkonový běh na síti NEPROVEDEN
- Požadováno: jeden závěrečný párový běh 0.6.1 vs 0.6.3 na **napájení ze sítě**, 70k, 1 a 10 uživatelů, cache vypnutá.
- **Blokátor:** při kontrole (`Win32_Battery`) je `BatteryStatus` = 1 (vybíjení), nabití 70 %, tedy notebook není připojen k síti. Volná RAM 5 GB by stačila.
  Běh na baterii by zopakoval již zaznamenané nespolehlivé podmínky, proto jsem ho **neopakoval** (žádné opakované pokusy).
- Platí tedy výhradně oba dřívější baterií naměřené běhy z oddílu 4, beze změny a včetně nevydařeného prvního běhu 0.6.3 (p95 2 365 ms při 10 uživatelích):
  běh 1: 0.6.1 725 ms vs 0.6.3 2 365 ms; běh 2: 0.6.3 533 ms vs 0.6.1 511 ms. Cíl p95 ≤ 500 ms zůstává **nepotvrzený**.
- Zůstává viditelné: selhání INTENT063 (5 vět: „chci jinou“/„chcem inú“, „ne integrální, ale s ochranou proti mlžení“, „bílá integrální helma proti mlžení do 6000“,
  hraniční falešné potvrzení „mokré ruce v dešti, co s tím“) a neshoda očekávání „rukavice do deště“ (5 „porušení“) s politikou, že déšť přijímá i voděodolné.
- Závěrečná regrese po tomto dodatku: **535/535 OK**, JS OK, kód beze změny.
- Postup po připojení do sítě (stejný katalog, stejné dotazy, cache 0):
```powershell
python -m discovery_next.loadtest --tree <export c842068> --sizes 70000 --users 1 10 --requests 300 --out data/discovery-next/bench/report-0.6.1-ac.json
python -m discovery_next.loadtest --sizes 70000 --users 1 10 --requests 300 --out data/discovery-next/bench/report-0.6.3-ac.json
```
Export 0.6.1: `git archive c842068 | tar -x -C <prázdná složka>`. Spouštět sekvenčně, nic jiného na stroji.
