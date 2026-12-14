"""Fast text normalization with exactly the output of discovery.norm.

discovery.norm decomposes every character in a Python loop; building a 70k
index spent most of its time there. Here each non-ASCII character is decomposed
once (NFKD, combining marks removed) and remembered. NFKD only decomposes, and
the marks it could reorder are removed, so per-character results equal the
whole-string result; test_discovery_next_perf checks this on real text.
"""
import unicodedata


class _Table(dict):
    def __missing__(self, code):
        value = "".join(c for c in unicodedata.normalize("NFKD", chr(code)) if not unicodedata.combining(c))
        if len(self) < 100000:
            self[code] = value
        return value


TABLE = _Table()


def norm(text):
    text = str(text).lower()
    if not text.isascii():
        text = text.translate(TABLE)
    return " ".join(text.split())
