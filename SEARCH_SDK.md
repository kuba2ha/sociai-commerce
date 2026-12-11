# SOCIAI Search SDK – lokální preview

Cílem je vyhledávač v existujícím e-shopu, nikoli chatbot.

Lokální ukázka: spusťte START_WINDOWS.bat a otevřete http://127.0.0.1:8765/shop-demo.
SDK připojte ke stávajícímu formulářovému poli pomocí selektoru:

```html
<script src="/sdk/search.js"></script>
<script>
SociaiSearch.mount({
  input: "#existing-search-input",
  endpoint: "/api/search",
  debounce: 350
});
</script>
```

Skript vyžaduje, aby formulář existoval v DOM. Používá izolované styly, zpoždění při psaní, rušení starších požadavků, klávesu Escape a odkazy z katalogu. Při nedostupnosti API nabízí původní odeslání formuláře (v demo e-shopu jen reload). Pouze stejné origin; produkční instalace bude potřebovat autorizovaný proxy endpoint nebo samostatně navržené veřejné API s omezením domén a provozu. Nepřipojujte tento lokální administrační server k internetu.

Zatím jeden lokální katalog, bez více klientů, bez veřejné integrace, bez obrázků, bez automatického připojení ke všem platformám. Produktové odkazy vyžadují URL v importu. SKU, cena a sklad vycházejí z dodaného katalogu; vyhledávání je pravidlové, volitelný lokální model přerazuje kandidáty při odeslání. Pro skutečný SaaS budou potřeba oddělené katalogy klientů, autentizovaná administrace, veřejný read-only vyhledávací endpoint, konektory feedů a měření relevance i latence.
