# Akceptace demo 0.6.3 vlastníkem (Windows PowerShell)

Jen smyšlená data, jen váš počítač (127.0.0.1). Nic se neposílá ven, nic se nenasazuje na MotoVšem.

## 1. Spuštění

```powershell
cd C:\Users\onlyf\SOCIAI-Search
git switch dev/discovery-next-0.6.3
$env:SOCIAI_NEXT = "1"
python -m discovery_next.server --demo --db data/discovery-next/synthetic-demo-v3.sqlite3
```

Otevřete **http://127.0.0.1:8791/next/demo**. Ukončení: Ctrl+C v tom okně.
Chybí-li databáze `synthetic-demo-v3.sqlite3`, vytvoří se příkazy z `DISCOVERY_NEXT.md` (oddíl Spuštění 0.6.0).
Výchozí cesta je jen pravidla; sémantický model (BGE-M3) je vypnutý a nespouští se.

Automatická kontrola stejné stránky v Edge (Playwright, bez zásahu do vašeho profilu):

```powershell
python -m discovery_next.browser_check --channel msedge
```

Snímky obrazovky vznikají v `data\discovery-next\screenshots\` (složka je ignorovaná Gitem, nic se nekopíruje do repozitáře).

## 2. Co zkusit (napište vlastními slovy; tabulka dole je jen pomůcka)

| Napište | Očekávání |
|---|---|
| `zamlžuje se mi plexi na helmě` | Žádné výrobky. Otázka, zda helmu už máte, nebo hledáte novou. Jedno tlačítko „Hledám novou helmu…“. |
| `zahmlieva sa mi prilba` | Stejné jako výše (slovensky). |
| `zamlžuje se mi plexi na helmě do 8000 bez černé` | Otázka; v podmínkách zůstane „do 8 000 Kč“ a „ne barva černá“. Tlačítko pak ukáže jen helmy do 8 000 Kč, ne černé, s Pinlockem v balení. |
| `chci novou helmu, ve které se plexi nemlží` | Rovnou ověřené helmy (výslovný nákup). |
| `promokají mi rukavice` | Otázka, ne náhrada. |
| `tlačí mi brýle v helmě` | Otázka, ne náhrada. |
| `mrznou mi prsty` | Rovnou rukavice (potřeba bez „už mám“). |
| kód výrobku, např. `SYN-000005` | Otevře přesný výrobek. |
| filtr barva/cena, klávesnice (Tab, Enter, Esc), mobilní šířka okna | Podmínky se přidávají, nic se neuvolňuje. |

## 3. Otázky k hodnocení (odpovězte ano/ne a poznámku)

1. Ptá se systém jen tam, kde zákazník popisuje problém s věcí, kterou už má? Nebo se ptá zbytečně?
2. Je text otázky srozumitelný a neslibuje, že se mlžení vyřeší?
3. Zůstala vaše cena, barva a vyloučení po kliknutí na tlačítko?
4. Zobrazil se někdy výrobek, který jste nechtěli (špatná barva, cena, kategorie)?
5. Poznali byste z odpovědi, co je ověřený údaj z katalogu a co ne?
6. Co zákazníci MotoVšem skutečně píšou a tady to nefunguje? (zapište 10 vlastních vět níže)

## 4. Vaše věty (sem zapisujte; nejde o hodnocení prodejce, jen sběr dotazů)

```
1.
2.
3.
```

Zapsané věty nejsou součástí repozitáře, dokud je výslovně nepředáte. Neposílejte exporty katalogu ani údaje zákazníků.
