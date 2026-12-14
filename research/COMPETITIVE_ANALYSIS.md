# SOCIAI Discovery Next 0.5 — konkurenční analýza

Datum sběru: 2026-12-14. Autor: Claude Code (výzkum, bez změn aplikace). Stav repozitáře při výzkumu: větev `dev/0.4.9-compositional-needs`, HEAD `f04c0a0`, `python -m unittest discover` 290/290 OK, `node --check web/sdk/discovery.js` OK.

## 0. Metodika a pravidla důkazů

| Značka | Význam |
|---|---|
| **[P]** | Pozorováno vlastním prohlížením (Playwright + Microsoft Edge headless, Windows 11, jedna síťová lokace v ČR). Uložený snímek nebo měření. |
| **[V]** | Tvrzení dodavatele na jeho webu / v dokumentaci. Nebylo nezávisle ověřeno. |
| **[O]** | Naše odvození nebo interpretace z [P]/[V]. Hypotéza, ne fakt. |

Rozsah a omezení:
- Procházeny jen veřejné stránky. Na produkčním vyhledávání MotoChebu (Yasan) **nebyl zadán žádný dotaz**; pouze jsme klikli do vyhledávacího pole a otevřeli jednu kategorii (běžné prohlížení). Žádné bezpečnostní testy, žádné přihlašování, žádné nákupy, žádné zkušební účty.
- Interaktivně použita jen oficiální veřejná dema dodavatelů: Typesense `ecommerce-store.typesense.org` (3 dotazy) a demo Conversational Agenta na stránce Luigi's Box (3 dotazy). Malý vzorek, bez statistické platnosti.
- Měření načítání stránek jsou z marketingových webů, **ne latence vyhledávání** produktů konkurence. Jeden běh, jedna lokace.
- Snímky a surový text: `research/screenshots/` (lokálně, git je ignoruje – viz `.gitignore`). Kód skriptů nebyl do repozitáře přidán.

## 1. Shrnutí pro vedení

1. **MotoCheb.cz (přímý konkurent MotoVšemu) už provozuje AI vyhledávání a chatbota od Yasanu** na Shoptet Premium [P]. Laťka v CZ moto segmentu je tedy „LLM prodavač ve vyhledávacím poli“, ne klasický našeptávač.
2. **Yasan** = cloudový LLM „AI prodavač“ (search + chat + e-mail + MCP), nasazení za 15 min, ceny od 99 Kč/rok do 4 242 Kč/měsíc [V]. Subdodavatelé modelů: Google, OpenAI, Anthropic, TypeSafe AI, AWS; část zpracování v USA [V]. Tarif Pro je omezen na 75 000 produktů → MotoVšem (170k+) by spadal do „plánu na míru“ [V].
3. **Luigi's Box** = zralá evropská product-discovery platforma (search, recommender, listing, guided-selling asistent, konverzační agent BETA, analytika), 4 000+ e-shopů, data v EU, „žádná data na externí AI platformy“ [V]. Konverzační agent na jejich vlastní stránce v našem testu **3× ze 3 vrátil „I could not safely complete the answer“** (anglicky, 5–10 s) [P] – viz výhrady v §3.3.
4. **Algolia** = enterprise API platforma: hybridní (keyword + vector) search, AI ranking z chování, Agent Studio, MCP server, a **speciální řešení pro autodíly s ACES/PIES fitment standardy** [V]. Pro nás je to nejbližší vzor „bezpečné kompatibility“.
5. **Typesense** = open-source engine (už je v našem `compose.search-lab.yml`, verze 30.2), hybridní search s rank fusion (default 0.7 keyword / 0.3 vektor), vestavěné embeddingy, „Natural Language Search“ (LLM → filtry) od v29 [V]. V demu: oprava překlepu funguje („samsnug chrger“ → nabíječky Samsung), ale dotaz „cheap wireless headphones“ vrátil telefony a VR brýle [P] – čistě lexikální engine bez porozumění.
6. **Nikdo z konkurentů veřejně neprokazuje to, co je naše tvrdá odlišnost:** viditelné ověření každého požadavku zákazníka proti katalogovým datům („splněno / neověřeno / nesplněno“) a odmítnutí hádat kompatibilitu. Yasan naopak v marketingu ukazuje jistou odpověď o kompatibilitě („Ano! Thule … je kompatibilní s VW Passat B8“) [V].

## 2. Srovnávací matice

Hodnocení: ● silné, ◐ částečné / beta, ○ nezjištěno nebo chybí. U každé buňky je typ důkazu.

| Oblast | Yasan | Luigi's Box | Algolia | Typesense (OSS) | SOCIAI 0.4.9 (dnes) |
|---|---|---|---|---|---|
| Přirozený jazyk ve vyhledávacím poli | ● [V], na MotoChebu panel s výzvou „Nevíte si rady? Poradím vám“ [P] | ● „čte větu jako soubor podmínek“ [V] | ● AI Mode v Agent Studiu [V] | ◐ NL Search přes externí LLM [V] | ◐ pravidlový parser + kompoziční sloty, abstence [P-repo] |
| Klasický lexikální search + překlepy | ○ nezjištěno | ● [V] | ● [V] | ● [P] demo | ● prepared index, 170k syntetických p95 8.8 ms [repo] |
| Sémantický / hybridní search | ○ architektura neuvedena; LLM [V] | ● „AI search“ [V] | ● hybrid vector+keyword [V] | ● RRF hybrid, alpha [V docs] | ◐ BGE-M3 lab, ne v produkční cestě |
| Našeptávač (autocomplete) | ● panel produktů při focusu [P] | ● [V], case: 49 % CTR na položky [V] | ● [P] na algolia.com | ● search-as-you-type [P] | ◐ debounce 180 ms, 6 karet |
| Prázdný stav při focusu | ● „Oblíbené právě teď“, 12 karet s tlačítkem košíku [P] | ○ | ○ | ○ | ○ |
| Doptávání (clarification) | ● chipy „Jak často běháte?“ v demu [V-mockup] | ● chipy každé kolo agenta [V]; Dialog Builder [V] | ● guided discovery [V] | ○ | ● cílené doptání při neověřitelném požadavku [repo] |
| Konverzační kontext | ● chat [V] | ◐ agent BETA [V]; demo selhalo [P] | ● [V] | ◐ conversational RAG [V] | ◐ omezený kontext objekt [repo] |
| Dynamické filtry / fasety | ○ nezjištěno | ● podle kategorie [V] | ● [V] | ● [P] demo | ◐ sbalené filtry |
| Doporučování | ◐ „Doporučujeme“ badge [V-mockup] | ● Recommender [V] | ● Recommend [V] | ◐ vektorové „Find Similar“ [V] | ○ |
| Porovnání produktů | ○ | ○ | ● „tradeoffs across specs“ [V] | ○ | ◐ „Porovnej je“ v 0.2 [repo] |
| Kompatibilita s vozidlem | ◐ ukazuje sebejisté odpovědi [V]; MotoCheb má samostatný výběr značka/model [P] | ○ | ● ACES/PIES [V] | ○ (data modeluje uživatel, JOINy [V]) | ● striktní: bez přesných dat žádné tvrzení [repo] |
| Obohacení dat | ● čte fotky, manuály, tech. listy [V] | ○ veřejně neuvedeno | ● Fetch, LLM metadata [V] | ○ | ○ (jen plán, atributy z katalogu) |
| Personalizace | ○ | ● [V] | ● [V] | ○ | ○ |
| Merchandising | ◐ „Boosting v AI vyhledávání“ (nápověda) [V] | ● pin/boost/banner/redirect [V] | ● Rules [V] | ● curation [V] | ○ |
| Analytika | ◐ denní přehled, GA události [V] | ● Analytics produkt [V] | ● [V] | ○ (analytika jen v Cloud) | ◐ lokální monitoring |
| A/B testování | ○ | ● „nikdy neprohráli A/B“ [V] | ● [V] | ○ | ○ |
| Agentický kanál (MCP) | ● konektor ChatGPT/Claude, checkout odkaz [V] | ● „pro lidi i agenty“, API [V] | ● hostovaný MCP server [V] | ● MCP (Cloud) [V] | ○ |
| Integrace CZ platforem | Shoptet, Upgates, Woo, Shopify, Eshop-rychle, feed [V] | Shoptet, Upgates, ShopSys, Woo, Presta, Magento… [V] | globální platformy [V] | knihovny, adaptery [V] | ○ (lokální import CSV/XML/XLSX) |
| Rezidence dat / AI zpracování | EU hosting, LLM v USA i EU [V] | EU, nic externím AI [V] | globální [V] | self-host libovolně [P] | lokálně, volitelně Ollama [repo] |
| Cena | 99 Kč/rok – 4 242 Kč/měs., na míru [V] | nabídka, jednotky z PV/katalogu/dotazů [V] | free → Grow → Elevate [V] | OSS zdarma; Cloud podle RAM [V] | – |

## 3. Detail podle konkurenta

### 3.1 MotoCheb.cz (přímý tržní konkurent, Shoptet + Yasan)

Pozorování [P] (2026-12-14):
- Platforma „Vytvořil Shoptet Premium | Design Shoptak.cz“. Při načtení stránky jdou požadavky na `app.yasan.ai`, `whisper-prod.fra1.digitaloceanspaces.com` (Yasan se do 1. 10. 2026 jmenoval Whisper [V Shoptet doplňky]), Microsoft Clarity, GTM, Seznam retargeting. Dále `bzr.openai.com` – účel neznámý, neinterpretujeme.
- Vyhledávací pole „Napište, co hledáte“. **Po kliknutí** se otevře velký panel Yasanu „Oblíbené právě teď“: 12 produktových karet (obrázek, zkrácený název, cena, černé tlačítko košíku) napříč kategoriemi (olej, vyhřívané rukavice, dárkový balíček, kalhoty, filtr, helmy, brýle, termoprádlo). Dole konverzační vstup „Nevíte si rady? Poradím vám“ a patička „Yasan je AI a může dělat chyby“ + „Jak zpracováváme vaše údaje“. Snímek `demos/motocheb_search_focus_desktop.png`.
- Na kategorii „Brzdové destičky na motorku“ se automaticky otevřel chatbot **„Virtuální Dan“** s pozdravem v tykání a dvěma chipy („Potřebujete poradit s výběrem?“, „Potřebujete se informovat?“). Překrývá cca čtvrtinu výpisu. Snímek `demos/motocheb_category_desktop.png`.
- Kompatibilita je kódovaná **v názvu produktu** („Galfer KH694 YAMAHA N-MAX 125 / 150 2014 -“), dostupnost po prodejnách („Skladem na prodejně v Chebu (1 ks)“).
- Samostatný výběr „Vyhledání dílů podle motocyklu“ (pole značka / model) – Shoptet úroveň, ne Yasan [O].
- Silný obsahový marketing: „Poradna“ s průvodci typu „Jak vybrat relé krok za krokem“ s tabulkou podle pinů/V/W a FAQ – průvodci fungují jako ruční guided selling [P].
- Mobil (390×844): vyhledávání schované za ikonou lupy; cookie lišta zakrývá spodní polovinu obrazovky. Mobilní panel Yasanu jsme neotevřeli (automatizace nenašla viditelné pole) – **nepozorováno**.

Závěry [O]:
- Zákazník MotoVšemu, který zná MotoCheb, čeká, že do pole napíše větu a dostane odpověď. „Prázdný stav“ s populárními produkty a košíkem přímo v panelu je silný vzor pro konverzi.
- Riziko konkurence: fitment v názvech + LLM, které umí odpovídat sebejistě, může vést k chybným tvrzením o kompatibilitě. To je naše příležitost pro odlišení důvěryhodností – ale netvrdíme, že MotoCheb chybuje (netestovali jsme).

### 3.2 Yasan (yasan.ai)

Tvrzení dodavatele [V] (https://yasan.ai/, https://doplnky.shoptet.cz/yasan, https://yasan.ai/subprocessors, https://help.yasan.ai/cs/, https://yasan.ai/cs/blog):
- „AI prodavač“: vyhledávání, chatbot (produktová rada, stav objednávky po ověření, live chat předání člověku), e-mailová podpora s návrhem akcí ke schválení, MCP konektor pro ChatGPT/Claude s odkazem na checkout s předvyplněným košíkem, WhatsApp „již brzy“.
- „Nastuduje celý katalog včetně detailů z fotek, příloh — manuálů, technických listů“; články, dopravu, podmínky, tón komunikace; doučení přes „Připomínky“.
- Ve vyhledávání: „Přesný dotaz najde jako běžné hledání, větu s podmínkami převede na výsledky a u otevřené potřeby poradí“ (nápověda).
- Metriky za říjen 2026 (vlastní data): 93 % dotazů vyřešeno automaticky, 55 % mimo pracovní dobu, 2,9× častější vložení do košíku u těch, kdo se poradí, **3,4 % hledání skončí slepou uličkou**. Na Shoptet doplňcích uvádí 87 % vyřešených dotazů (nekonzistence mezi zdroji).
- 160+ e-shopů, mezi referencemi Motocheb.cz. 16+ jazyků.
- Tarify (bez DPH, roční platba): Nano 99 Kč/rok (500 produktů), Starter 645 Kč/měs. (20 000), Go 1 692 Kč/měs. (50 000), Pro 4 242 Kč/měs. (75 000 produktů, 250 000 návštěv), Na míru. Neomezené AI vyhledávání i chatbot. 14 dní zdarma.
- Subdodavatelé: DigitalOcean (EU), Cloudflare, Google, OpenAI, Anthropic, TypeSafe AI (USA, ne DPF), AWS (hosting modelů), Tinybird (analytika), LangSmith (monitoring kvality). „No training“ smluvně.
- Demo na homepage je animovaný mockup (dotaz „boty se širokou špičkou“ → výsledky s odznaky „Tip“, „Doporučujeme“, tlačítkem „Probrat“ na kartě, vysvětlujícím textem odvozeným z atributu a doptáním „Jak často běháte?“).
- Vlastní srovnávací blog: Luigi's Box „dává větší smysl … kdo chce robustní kontrolu nad klasickým hledáním, filtry, doporučováním a merchandisingem“, Yasan „tam, kde zákazníci hledají přirozenou větou“.

Závěry [O]:
- Architektura je s vysokou pravděpodobností LLM-agent nad kopií katalogu v cloudu. Latence a náklady na dotaz nejsou zveřejněny; „neomezené“ dotazy znamenají, že Yasan nese riziko nákladů a bude optimalizovat cenu modelů.
- Silné stránky: time-to-value 15 min, cena, CZ jazyk, jednotné „AI prodavač“ napříč kanály, doptávání chipy, konverze z panelu.
- Slabiny, kde můžeme vyhrát: (1) žádná veřejná záruka plnění tvrdých požadavků ani zobrazování důkazů; (2) data jdou k LLM v USA; (3) limit 75k produktů v ceníku; (4) klasická kontrola merchandisingu a filtrů je podle jejich vlastního srovnání slabší než u Luigi's Boxu.

### 3.3 Luigi's Box (luigisbox.cz / luigisbox.com)

Tvrzení dodavatele [V] (https://www.luigisbox.cz/, https://www.luigisbox.com/cz/ai/, …/produkty/search/, …/produkty/conversational-agent/, …/produkty/shopping-assistant/, …/cenik/, …/pripadove-studie/muziker-shopping-assistant/):
- 4 000+ e-shopů, G2 4.8; průměrně +35 % konverze košíku, +20 % AOV, „vyhledávání může tvořit až polovinu tržeb“.
- **Luigi's Box AI** – nový engine „postavený na deseti letech provozu“: čte větu jako soubor podmínek a k tomu kontext (odkud přišel, co viděl, co se v kategorii tento týden prodává); předtrénované modely, „relevantní od prvního dne“, samo-optimalizace (synonyma, ladění, nulové výsledky), obchodní pravidla zůstávají; multi-market; EU rezidence dat; „žádná data na externí AI platformy“. +10 % konverze a 20× rychlejší indexace vs. jejich předchozí engine; Notino +2 % konverze proti vyhledávání Google; „nikdy neprohrál přímý A/B test s velkým konkurentem“.
- Příklad: „levné zimní btoy“ (3 slova, překlep, 6 neurčených podmínek) vs. agentní dotaz „Zimní boty, dámské, velikost 39, voděodolné, do 90 eur, skladem, doručení do pátku“ → „stejný záměr, stejný výsledek“.
- Search: autocomplete, AI řazení z interakcí, personalizace, merchandising (pin/boost/skrýt/banner/redirect), automatická detekce synonym, dynamické filtry podle kategorie, oprava překlepů, prevence „žádné výsledky“.
- **Shopping Assistant** (guided selling, Dialog Builder): Muziker – A/B test 46 dní v kategorii Klávesy, +13 % konverze, +18 % tržby kategorie; na konci jeden hlavní produkt + alternativy.
- **Conversational Agent (BETA)**: chipy v každém kole, karusely produktů, merchandising formulovaný přirozenou řečí, přebírá nulové výsledky; „neřeší objednávky ani reklamace“; ve výsledcích, v našeptávači nebo jako plovoucí tlačítko.
- Ceník: individuální nabídka; jednotky z pageviews, položek katalogu, vyhledávání, autocomplete, doporučení; všechny funkce ve všech plánech (Growth, Enterprise); 30 dní zdarma; zdarma generátor „Náhled vyhledávání“ a audit vyhledávání.

Pozorování [P]:
- Demo agenta na https://www.luigisbox.com/cz/produkty/conversational-agent/ (podle stránky „skutečný katalog hudebního obchodu“). Tři dotazy: vlastní český dotaz s rozpočtem, jejich vlastní předvyplněný příklad „Chci stejnou kytaru jako členové Beatles.“ a navazující upřesnění. Všechny tři odpovědi: **„I could not safely complete the answer. Please try refining the request.“** Odpověď serveru (`/conversation/…/converse`) za 10,4 s a 5,2 s. UI widgetu je anglicky („What are you looking for?“, „Ask anything…“) na české stránce. Snímky `demos/lbx_agent_*.png`.
- Výhrada: headless prohlížeč, cookie lišta nepotvrzena, jeden den, jedna lokace. Může jít o ochranu proti botům nebo dočasný výpadek – **nelze z toho usuzovat na kvalitu produkčního agenta u klientů**. Pozitivně: systém raději odmítl, než aby halucinoval.

Závěry [O]: Luigi's Box je hlavní měřítko kvality klasického search+merchandisingu+analytiky v CZ/SK. Jejich AI vrstva je nová (engine „spuštěn dnes“, agent BETA) – okno příležitosti pro nás je právě teď, ale jen pokud dodáme i základy (fasety, merchandising, analytika), ne pouze „chytrou větu“.

### 3.4 Algolia (algolia.com)

Tvrzení dodavatele [V] (https://www.algolia.com/products/ai-search, …/features/data-enrichment, …/ai/generative-experiences, …/ai/agent-studio, …/industries/auto-parts, …/developers/lp-mcp, …/pricing):
- 18 000+ zákazníků; „více než 1 miliarda dotazů za 5 sekund, průměrná odezva pod 20 ms“.
- Hybridní vektor + keyword engine, AI Ranking z interakcí, AI synonyma, kategorizace dotazů, Rules (promote/demote), A/B testy, „vidíte přesně proč se výsledek zobrazil“.
- Data Enrichment (Fetch: externí API, překlad, LLM generovaná metadata), Data Transformation.
- Generative Experiences / Guides (nákupní průvodci z katalogu), **Agent Studio**: AI Mode ve vyhledávacím poli, otázky na produktové stránce, guided discovery, „fit validation“, porovnání trade-offů, volba LLM + „LLM Leaderboard“, definice čemu agent nesmí odpovídat, analytika konverzací.
- **Auto Parts řešení**: ACES (fitment) a PIES (produktová data), „zákazníci popisují problémy, ne produkty“, eskalace na podporu při nízké jistotě, personalizace „při zachování kompatibilitních omezení“.
- MCP server (search, analytics, recommend přes agenta).
- Ceník: Free, Grow, Grow Plus, Elevate; NLP a další funkce vázané na plán.

Pozorování [P]: na algolia.com běží jejich vlastní autocomplete „Search Algolia or Ask AI“ s fasetovými checkboxy (InstantSearch komponenty `ais-RefinementList`). Netestováno dotazy.

Závěry [O]: Algolia ukazuje správný směr pro díly – **fitment jako strukturovaná data a tvrdé omezení**, ne jako text pro LLM. Pro CZ e-shop střední velikosti je cenově a implementačně náročná; přímý konkurent spíše u enterprise klientů.

### 3.5 Typesense (typesense.org)

Fakta z dokumentace [V] (https://typesense.org/docs/overview/features.html, https://typesense.org/docs/latest/api/vector-search.html, https://typesense.org/docs/guide/natural-language-search.html, https://cloud.typesense.org/pricing):
- Open-source C++ jediný binární soubor; typo tolerance, fasety, řazení, seskupení, federace, synonyma, curation, scoped API klíče pro multi-tenant, JOINy, Raft HA.
- Vector/semantic/hybrid: vestavěné modely (např. `ts/e5-small`, `ts/all-MiniLM-L12-v2`) nebo externí OpenAI-kompatibilní API; GPU jen pro generování embeddingů. Hybrid = rank fusion `0.7 × keyword + 0.3 × vektor`, nastavitelné `alpha`; `distance_threshold`; přeřazení hybridních shod.
- Natural Language Search (od v29): LLM převede volný dotaz na `filter_by`, `sort_by`, `q`, odpověď obsahuje `parsed_nl_query`.
- Cloud: dedikovaný cluster, cena podle RAM, bez limitu záznamů a operací; Search Delivery Network.

Pozorování [P] (demo https://ecommerce-store.typesense.org/, geo-distribuovaný cluster):
| Dotaz | Výsledek | Server (z UI) | Síťový RTT z ČR |
|---|---|---|---|
| `iphone case` | 3 276 výsledků, nahoře obaly na iPhone | 55 ms | 85–274 ms |
| `samsnug chrger` (2 překlepy) | 910, nahoře nabíječky Samsung | 15 ms | 58–69 ms |
| `cheap wireless headphones` | 19, nahoře telefon BLU, VR brýle, adaptér | 12 ms | 46–68 ms |

Závěry [O]: Typesense je vhodný **retrieval engine** (rychlost, fasety, typo, hybrid, multi-tenant klíče), ale porozumění potřebě musí dodat naše vrstva. Naše vlastní měření 0.3.2 ukázala, že syrový Typesense bez naší logiky splnil 58/75 kontrol proti 74/75 našich pravidel (DISCOVERY.md) – engine sám kvalitu nepřinese.

## 4. Naměřené načítání veřejných stránek [P]

Jeden běh, Edge headless, ČR, studená cache. Navigation Timing (ms). Není to latence vyhledávání.

| Web | Desktop TTFB / DCL / load / LCP | Mobil TTFB / DCL / load / LCP |
|---|---|---|
| motocheb.cz | 248 / 1050 / 1920 / 1208 | 191 / 1362 / 2795 / 1140 |
| yasan.ai | 282 / 943 / 1237 / 948 | 272 / 1127 / 1467 / 1016 |
| luigisbox.cz | 525 / 1107 / 1315 / 932 | 339 / 1136 / 1140 / 648 |
| algolia.com | 360 / 2020 / 2878 / 1068 | 326 / 1958 / 3834 / 1096 |
| typesense.org | 266 / 913 / 2039 / 920 | 110 / 1327 / 3141 / 1560 |

Měřitelné interakce: Luigi's Box agent 5,2–10,4 s do odpovědi serveru (neúspěšné odpovědi); Typesense demo 12–55 ms server, 46–274 ms síť.

## 5. Vzory UX, které stojí za převzetí (myšlenky, ne kód)

1. **Panel při focusu** (Yasan/MotoCheb): populární/sezonní produkty + poslední hledání + vstup „poraďte mi“ ještě před psaním.
2. **Chipy doptání** (Yasan, Luigi's Box agent): jedna otázka, 2–4 klikací odpovědi, žádné psaní.
3. **Guided selling jako strom** (Luigi's Box Dialog Builder, MotoCheb Poradna): pro kategorie s technickou volbou (helmy, relé, řetězy) – řízené obchodníkem, měřitelné A/B.
4. **Viditelné porozumění dotazu** (Luigi's Box příklad „levné zimní btoy“ → podmínky): my to musíme ukázat uživateli jako odstranitelné chipy se stavem ověření.
5. **Fitment jako strukturovaná data** (Algolia ACES/PIES): garáž vozidla, nikdy fitment odvozený z textu.
6. **Prevence slepé uličky** (všichni): při 0 výsledcích nabídnout nejbližší ověřené alternativy *se jasným označením, který požadavek nesplňují*.
7. **Transparentnost AI** (MotoCheb/Yasan): „AI může dělat chyby“ + odkaz na zpracování dat.
8. **Agentický kanál (MCP)**: Yasan, Algolia, Luigi's Box, Typesense ho už nabízí – pro nás až po stabilním API (0.6+).

## 6. Kde je naše příležitost

| Mezera trhu | Jak ji obsadit | Důkaz, který musíme vytvořit |
|---|---|---|
| Důvěryhodnost: nikdo veřejně neměří, zda výsledky plní všechny podmínky | „Constraint Fidelity“ jako produktová vlastnost i metrika; chip u každé podmínky | Benchmark (BENCHMARK_PLAN.md) s CFR na stejném katalogu |
| Bezpečná kompatibilita moto dílů | Garáž + fitment tabulka s provenance, abstence bez dat | Nulová míra nepodložených fitment tvrzení v auditu |
| Rychlost + AI zároveň | Lexikální výsledek okamžitě (<100 ms), AI vrstva progresivně | p95 TTFR a settled latence v prohlížeči |
| Data v EU / lokální modely | Default bez US LLM; volitelné cloudové LLM jen s minimem dat | Seznam subprocesorů, DPA |
| Velké katalogy za rozumnou cenu | Typesense + vlastní vrstvy, bez limitu 75k | 170k reprezentativní zátěžový test |
| Česká morfologie a moto slang | Pokračovat v doménových slotech, ale s embeddingy jako záchrannou sítí | Nezávislá CZ sada dotazů |

## 7. Zdroje

- MotoCheb: https://www.motocheb.cz/ , https://www.motocheb.cz/brzdove-desticky-na-motorku/
- Yasan: https://yasan.ai/ , https://yasan.ai/cs/blog , https://help.yasan.ai/cs/ , https://yasan.ai/subprocessors , https://doplnky.shoptet.cz/yasan
- Luigi's Box: https://www.luigisbox.cz/ , https://www.luigisbox.com/cz/ai/ , https://www.luigisbox.com/cz/produkty/search/ , https://www.luigisbox.com/cz/produkty/conversational-agent/ , https://www.luigisbox.com/cz/produkty/shopping-assistant/ , https://www.luigisbox.com/cz/cenik/ , https://www.luigisbox.com/cz/pripadove-studie/muziker-shopping-assistant/ , https://www.luigisbox.com/cz/funkce/dynamicke-filtry/ , https://docs.luigisbox.com/
- Algolia: https://www.algolia.com/ , https://www.algolia.com/products/ai-search , https://www.algolia.com/products/features/data-enrichment , https://www.algolia.com/products/ai/generative-experiences , https://www.algolia.com/products/ai/agent-studio , https://www.algolia.com/industries/auto-parts , https://www.algolia.com/developers/lp-mcp , https://www.algolia.com/pricing
- Typesense: https://typesense.org/ , https://typesense.org/docs/overview/features.html , https://typesense.org/docs/latest/api/vector-search.html , https://typesense.org/docs/guide/natural-language-search.html , https://cloud.typesense.org/pricing , https://ecommerce-store.typesense.org/
- Videa: odkazy na videa dodavatelů (YouTube Luigi's Box, video na stránce Search) byly identifikovány, ale **nebyla zhlédnuta ani přepsána** – další krok výzkumu.
