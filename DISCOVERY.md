# SOCIAI Discovery — Presentation Preview

Local, read-only presentation branch. The current storefront and main catalogue are untouched. Open /discovery for a functional presentation, or /discovery-snapshot for the actual public homepage screenshot with the new search overlay. The screenshot is not an interactive HTML clone. Capture locally using the existing capture_motovsem.py and Playwright, or upload a screenshot through the local page. No checkout/login or changes to the live site.

## Local catalog
270 records out of the box: 9 public snapshot records, 261 synthetic records (brand names used as illustrative examples, not real brand models). Place the owner's original vyklopacky.xlsx in data/demo-source/ to add up to 49 original product/variant records. It is not committed; imported price and stock remain null. Total expected 319 when all rows are valid. No fake certification. No verified fitment data; part queries refuse to recommend a part. The motorcycle dropdown is a demo selection only.

Search is a local rule/lexical relevance prototype with bounded optional OpenAI selection. It is not a vector index or evidence of better search quality than competitors. AI button sends query and at most 24 public/synthetic records; private owner records never enter the OpenAI candidate payload. Cloud may fail; local fallback is labelled. No paid calls per keystroke. External images off by default; only some existing product photos are available. Synthetic inventory/prices explicitly labelled. Never publish as a real shop.

Test: python -m unittest discover -v. Browser smoke test still required. Use Ctrl+F5 after updating. See /discovery status for catalogue counts. No extra Python dependencies for the Excel reader. Only install Playwright if capturing the actual homepage.
