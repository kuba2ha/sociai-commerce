# MotoVšem visual pilot – local screenshot mode
The original homepage is captured from the public site by a fresh browser on your PC. This is a pixel-based snapshot, not an HTML clone; only search is interactive. The screenshot and geometry are kept in local_snapshot/ (ignored by Git). No login, purchases, original website scripts, or live forms are reproduced. Use this internally and do not publish without permission.

PowerShell:
```powershell
cd "$HOME\SOCIAI-Search"
python -m pip install playwright
python capture_motovsem.py
```
If Python is available as py, substitute py -3. Use your already installed Edge or Chrome. Close the cookie dialog if desired, allow public assets to render, return to the top, then press Enter in PowerShell. Do not sign in. Start SOCIAI and visit http://127.0.0.1:8765/motovsem-snapshot. If automatic detection misses the search bar, select Mark search bar and drag its rectangle. Alternatively import a manually captured homepage PNG via the preview. The image is kept in the browser in manual mode and is not sent to OpenAI.

The regular /motovsem-demo remains the editable approximation with product catalogue and model controls directly beneath search. New two products: CASSIDA Handy (price from 1490 CZK depending on variant), LS2 OF616 Airflow II (1999 CZK). Both are open-face, not flip-up; prices are source snapshots, stock not verified. For the helmet sample a bare budget 1–99 after do/pod/od/nad is interpreted as thousands when no currency/unit is specified. Explicit "do 2 Kč" remains 2 CZK. Queries with grams/kg are treated as weight, not price. Results still limited to nine sample products and documented attributes.
