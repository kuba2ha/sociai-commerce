"""Opt-in local UI sandbox: a fixed set of static files and the brand settings."""
import json
import re
from pathlib import Path

WEB = Path(__file__).with_name("web")
# A fixed table: a request path never becomes a file path.
FILES = {
    "/next/demo": ("index.html", "text/html; charset=utf-8"),
    "/next/demo/page.css": ("page.css", "text/css; charset=utf-8"),
    "/next/demo/page.js": ("page.js", "text/javascript; charset=utf-8"),
    "/next/demo/widget.css": ("widget.css", "text/css; charset=utf-8"),
    "/next/demo/widget.js": ("widget.js", "text/javascript; charset=utf-8"),
    # 0.6.5 design alternatives for owner acceptance; the default page above stays unchanged.
    "/next/demo/a": ("a.html", "text/html; charset=utf-8"),
    "/next/demo/b": ("b.html", "text/html; charset=utf-8"),
    "/next/demo/shop.css": ("shop.css", "text/css; charset=utf-8"),
    "/next/demo/variant-a.css": ("variant-a.css", "text/css; charset=utf-8"),
    "/next/demo/variant-b.css": ("variant-b.css", "text/css; charset=utf-8"),
    "/next/demo/advisor-core.js": ("advisor-core.js", "text/javascript; charset=utf-8"),
    "/next/demo/variant-a.js": ("variant-a.js", "text/javascript; charset=utf-8"),
    "/next/demo/variant-b.js": ("variant-b.js", "text/javascript; charset=utf-8"),
}
CONFIG_PATH = "/next/demo/config.json"
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; "
       "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
BRAND = WEB / "brand.json"
TEXT_KEYS = ("name", "tagline")


def load_brand(path=BRAND):
    """Validated brand settings; raises ValueError so a typo is noticed at start."""
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or set(data) - {*TEXT_KEYS, "accent", "theme"}:
        raise ValueError("brand: povolené klíče jsou name, tagline, accent, theme")
    for key in TEXT_KEYS:
        if not isinstance(data.get(key, ""), str) or len(data.get(key, "")) > 80:
            raise ValueError(f"brand: {key} musí být text do 80 znaků")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(data.get("accent", ""))):
        raise ValueError("brand: accent musí být barva #rrggbb")
    if data.get("theme", "auto") not in ("auto", "light", "dark"):
        raise ValueError("brand: theme je auto, light nebo dark")
    return data


def static(path):
    """(content type, bytes) of one sandbox file, or None."""
    found = FILES.get(path)
    return None if found is None else (found[1], (WEB / found[0]).read_bytes())
