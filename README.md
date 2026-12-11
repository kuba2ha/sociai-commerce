# SOCIAI Commerce Local 0.2.0

Lokální vývojový prototyp pro Windows/Linux. Python 3.10+; žádné pip balíčky. Volitelně Ollama na 127.0.0.1:11434 a lokální model, např. `ollama pull qwen2.5:7b`. Cloudové modely nevybírejte. Aplikace se připojuje jen k localhost, produktové odkazy může uživatel otevřít sám.

## Instalace a aktualizace přes Git
- První instalace: `git clone https://github.com/kuba2ha/sociai-commerce.git`. Vyžaduje přístup k privátnímu repozitáři.
- Spusťte START_WINDOWS.bat (Linux: `bash START_LINUX.sh`). Otevřete http://127.0.0.1:8765.
- Aktualizace: vypněte server (Ctrl+C), zazálohujte lokální databázi, spusťte `git pull --ff-only` ve složce repozitáře, poté `python -m unittest -v` a znovu spusťte aplikaci.
- Při přechodu z 0.1 zálohujte starou složku a při vypnutých serverech zkopírujte pouze catalog.sqlite3 vedle app.py. Pokud používáte SOCIAI_DB, zkontrolujte jeho cestu.
- Databáze, klíče a logy nepatří do GitHubu. Bez kopie DB se použije 12 fiktivních produktů.

## Testovací scénář
Nová konverzace: Výklopná helma do 8 000 Kč ECE 22.06 skladem -> A velikost M -> Do 5 tisíc (žádná shoda v demo katalogu). Nová konverzace: Výklopná helma do 8000 Kč -> Porovnej je. Další testy jsou v záložce Testing Lab a v `python -m unittest -v`.

## Funkce a omezení
- Konverzace pamatuje strukturované filtry, změna kategorie začíná nový výběr. Obnova stránky začne novou relaci. Nejde o volný generativní dialog; neznámý text může způsobit nulovou shodu. Pro změnu tématu používejte Nová konverzace. Textové podmínky se kumulují.
- Ollama pouze přerazuje prvních 20 kandidátů, které předem ověřila pravidla. Výpadek modelu přepne na pravidla. Odpovědi generuje šablona, nikoliv LLM. Nejde o sémantické vektorové vyhledávání ani automatický trénink modelu.
- Import CSV (UTF-8, čárka/středník/tab), XML UTF-8 (SHOPITEM/product/item/offer s plochými poli), XLSX (první list, první neprázdný řádek = hlavičky, bez vzorců). Maximálně 12 MB vstup. Povinné sku, name, price; běžné české a anglické aliasy viz commerce2.py. Cena musí být konečná v Kč, sklad celé nezáporné číslo nebo prázdný. Nepodporujeme libovolné feedy, varianty, XML parametry ani online synchronizaci. Před nahrazením katalogu zálohujte DB; celý import se odmítne při chybě. Před importem skutečných dat ověřte oprávnění a význam sloupců.
- Homologace, popisy a cena vycházejí z dodaných údajů. Sklad je celkový, nikoliv po variantách. Neznámá homologace neprojde filtrem ECE; nejde o nezávislou certifikaci.
- Widget je pouze lokální náhled s oddělenou relací. Bez autentizace; neotvírejte server veřejně ani neměňte vazbu na localhost. Monitoring ukládá dotazy i poznámky lokálně, bez automatického učení. Testing Lab kontroluje tvrdé filtry, nikoliv procento přesnosti.
- Testováno v Linux kontejneru; skutečná Ollama/GPU a Windows nebyly ověřeny.
