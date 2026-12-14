"""Lexical relevance (BM25) and rank fusion. Ranking only, never verification.

Fields: name x3, brand x2, model x2, description x1, summed into one weighted
term frequency; k1=1.2, b=0.75. Words are matched after removing diacritics and
trailing vowels, so "bunda", "bundu" and "bundy" count as one word. Equal scores
are ordered by product id.
"""
import heapq
import math
import re

import discovery as d
from . import queryplan, textnorm

VERSION = "bm25-v1"
K1, B = 1.2, 0.75
RRF_K = 60
FIELDS = (("name", 3), ("name_alt", 3), ("brand", 2), ("model", 2), ("description", 1))
# A negator is not something to look for.
STOP = queryplan.FILLER | queryplan.UNRESOLVED_NEGATION


_STEMS = {}


def stem(word):
    found = _STEMS.get(word)
    if found is None:
        found = _stem(word)
        if len(_STEMS) < 500000:
            _STEMS[word] = found
    return found


def _stem(word):
    if len(word) >= 4 and word.isalpha():
        cut = word.rstrip("aeiouy")
        if len(cut) >= 3:
            return cut
    return word


def tokens(text):
    return [stem(w) for w in re.findall(r"[a-z0-9]+", textnorm.norm(text))]


def search_words(plan):
    """Words worth searching for. Bare numbers are prices or sizes; an excluded
    value ("ne černé") must not pull exactly those products to the top."""
    excluded = {w for r in plan.requirements if r.negated for w in re.findall(r"[a-z0-9]+", textnorm.norm(r.text))}
    words = re.findall(r"[a-z0-9]+", plan.text or textnorm.norm(plan.query))
    return tuple(dict.fromkeys(w for w in words if w not in STOP and w not in excluded and not w.isdigit()))


def query_tokens(plan):
    return tuple(dict.fromkeys(stem(w) for w in search_words(plan)))


class BM25:
    def __init__(self, products):
        self.postings, self.lengths = {}, {}
        for p in products:
            counts = {}
            for field, weight in FIELDS:
                for token in tokens(p.get(field) or ""):
                    counts[token] = counts.get(token, 0) + weight
            self.lengths[p["id"]] = sum(counts.values())
            for token, count in counts.items():
                self.postings.setdefault(token, {})[p["id"]] = count
        self.average = sum(self.lengths.values()) / len(self.lengths) if self.lengths else 0.0

    def scores(self, words, among=None):
        """{product id: score} for products holding a word, optionally only among given ids."""
        out, total = {}, len(self.lengths)
        for word in words:
            found = self.postings.get(word, {})
            idf = math.log(1 + (total - len(found) + 0.5) / (len(found) + 0.5))
            matches = found.items() if among is None or len(among) >= len(found) else (
                (pid, found[pid]) for pid in among if pid in found)
            for pid, count in matches:
                norm = count + K1 * (1 - B + B * self.lengths[pid] / self.average)
                out[pid] = out.get(pid, 0.0) + idf * count * (K1 + 1) / norm
        return out

    def top(self, words, depth):
        ranked = heapq.nsmallest(depth, self.scores(words).items(), key=lambda s: (-s[1], s[0]))
        return [pid for pid, _score in ranked]


def fuse(rankings, depth, k=RRF_K):
    """Reciprocal rank fusion of ranked id lists; ties are ordered by id."""
    scores = {}
    for ranking_ in rankings:
        for rank, pid in enumerate(dict.fromkeys(ranking_), 1):
            scores[pid] = scores.get(pid, 0.0) + 1 / (k + rank)
    return sorted(scores, key=lambda pid: (-scores[pid], pid))[:depth]
