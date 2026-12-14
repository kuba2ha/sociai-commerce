# SOCIAI Discovery Next 0.6.0 – produkční architektura (návrh, neveřejné)

Stav: připraveno a otestováno jen na loopbacku (127.0.0.1). Veřejné nasazení vyžaduje samostatné
schválení vlastníka. Nic z tohoto dokumentu neběží na internetu.

## Tok požadavku

```
prohlížeč zákazníka ── widget (shadow DOM, textContent) ── GET /next/v1/search
        │  X-Sociai-Tenant, X-Api-Key (publikovatelný klíč obchodu), Origin obchodu
        ▼
 reverse proxy (TLS, HTTP/2, limity těla, logy bez dotazů)   ← mimo repozitář, zatím neexistuje
        ▼
 discovery_next.server (jen čtení, GET)                      ← 127.0.0.1, za proxy
   tenancy: klient → vlastní databáze, klíč (SHA-256, hmac.compare_digest), povolené originy, CORS
   RateLimiter: token bucket na (klient, IP), 429 + Retry-After
   ResponseCache: LRU hotových JSON odpovědí, klíč obsahuje generaci indexu
   Metrics: počty a histogram latence podle cesty a stavu – nikdy text dotazu
        ▼
 adaptive.Adaptive → queryplan (CZ/SK, záměry, vozidla) → search.verify (fakta z katalogu)
        ▼
 Index v paměti (jeden na klienta) ← SQLite schéma 3 (jen čtení, mode=ro)
        ▲
 import (samostatné lokální příkazy, žádné admin API na veřejném serveru):
   feeds heureka / feeds motovsem → knowledge.update (inkrementálně podle otisku záznamu)
   server pozná změnu souboru databáze (mtime) a index vymění na pozadí (generace +1)
```

## Oddělení klientů

- Každý obchod má vlastní soubor databáze a vlastní index v paměti; slovník, značky a vozidla
  se mezi obchody nesdílí (`queryplan.Vocabulary` je per index).
- Klíč v `tenants.json` je jen SHA-256 otisk; samotný klíč se nikam neukládá.
- Klíč widgetu je **publikovatelný** (je vidět v prohlížeči). Chrání jen proti cizímu použití
  kvóty spolu s kontrolou originu a limitem. Neotevírá žádná data navíc – API je jen pro čtení.
- Syntetická a skutečná data nikdy ve stejné databázi (`knowledge.update` to odmítne).

## Verze API

`/next/v1/…` je zmrazená smlouva odpovědi (`schema_version` v těle). Starší `/next/search` zůstává
beze změny kvůli zpětné kompatibilitě a jen pro loopback. Nekompatibilní změna = `/next/v2/`.

## Škálování (změřeno, viz REPORT_0.6.0.md)

- Python vyhodnocuje dotaz v jednom jádře (GIL). Jeden proces zvládne na 70 000 výrobcích
  jednotky dotazů za sekundu; `--workers N` přidá procesy, každý s vlastním indexem (RAM × N).
- Pro ostrý provoz se 70 000+ výrobky je potřeba: stroj na síti (ne notebook na baterii),
  workers podle jader, cache odpovědí, a dále předpočítané stavy požadavků v indexu
  (sloupcové pole stavů) – zatím neimplementováno.
- Sémantika (BGE-M3) je omezena na 2 000 výrobků; vektory pro 70 000 výrobků zatím nevznikly
  (odhad několik hodin CPU, vyžaduje souhlas).

## Bezpečnost vstupu

- Dotaz max. 300 znaků, řídicí znaky odstraněny, max. 40 parametrů, `drop` max. 12×60 znaků,
  `offset` 0–2000, `limit` 1–50, filtry jen z výčtu hodnot.
- Feed: XML s DOCTYPE/ENTITY odmítnut; HTML popisy převedeny na prostý text (skripty pryč);
  URL jen http(s) bez uvozovek a mezer; EAN jen číslice 8–14.
- Odpověď je JSON; widget nic nevkládá jako HTML.

## Co chybí do produkce

TLS a reverse proxy, správa klíčů a jejich rotace, persistentní metriky a alerting, audit
importů, zálohy databází, test na serverovém hardwaru, nasazení widgetu do skutečného obchodu
(vyžaduje schválení), a skutečná data obchodu (cena, sklad, URL a fotky v exportu BSADMIN chybí).
