"""Lexical relevance (BM25) and rank fusion. Ranking only, never verification.

Fields: name x3, brand x2, model x2, description x1, summed into one weighted
term frequency; k1=1.2, b=0.75. Words are matched after removing diacritics and
trailing vowels, so "bunda", "bundu" and "bundy" count as one word. Equal scores
are ordered by product id.
"""
import heapq
import math
import re
import threading

import discovery as d
from . import queryplan, textnorm

VERSION = "bm25-v1"
K1, B = 1.2, 0.75
RRF_K = 60
# Cached shares, counted as (word, product) pairs; about 100 bytes each at most.
CONTRIBUTION_PAIRS = 1_000_000
# Cached words (shares and one-word keys together). A word with no products still costs
# one entry and one pair, so unknown words cannot grow the cache without limit (0.6.2).
CONTRIBUTION_ENTRIES = 50_000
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
        self._contributions, self._cached_pairs, self._lock = {}, 0, threading.Lock()
        self.max_pairs, self.max_entries = CONTRIBUTION_PAIRS, CONTRIBUTION_ENTRIES
        self.cache_resets = 0

    def _remember(self, key, found):
        """Keeps a computed value within both bounds. Only memoises: scores never depend on it."""
        cost = max(1, len(found))
        with self._lock:
            if key in self._contributions or cost > self.max_pairs:
                return
            if self._cached_pairs + cost > self.max_pairs or len(self._contributions) >= self.max_entries:
                self._contributions, self._cached_pairs = {}, 0  # Bounded memory; rebuilt on demand.
                self.cache_resets += 1
            self._contributions[key] = found
            self._cached_pairs += cost

    def contributions(self, word):
        """{product id: this word's share of the score}; the index never changes, so it is kept."""
        found = self._contributions.get(word)
        if found is None:
            postings, total = self.postings.get(word, {}), len(self.lengths)
            idf = math.log(1 + (total - len(postings) + 0.5) / (len(postings) + 0.5))
            found = {}
            for pid, count in postings.items():
                norm = count + K1 * (1 - B + B * self.lengths[pid] / self.average)
                found[pid] = idf * count * (K1 + 1) / norm
            self._remember(word, found)
        return found

    def ranked(self, word):
        """{product id: -round(share, 6)}, the relevance key of a one-word query; kept like the shares."""
        key = ("ranked", word)
        found = self._contributions.get(key)
        if found is None:
            found = {pid: -round(value, 6) for pid, value in self.contributions(word).items()}
            self._remember(key, found)
        return found

    def scores(self, words, among=None):
        """{product id: score} for products holding a word, optionally only among given ids.

        Each share is the same expression in the same word order as before 0.6.1, so the sums
        are bit-identical; ids outside `among` may be included and are never read."""
        out = {}
        for word in words:
            found = self.contributions(word)
            if not out:
                out = dict(found) if among is None or len(among) >= len(found) else {
                    pid: found[pid] for pid in among if pid in found}
                continue
            matches = found.items() if among is None or len(among) >= len(found) else (
                (pid, found[pid]) for pid in among if pid in found)
            for pid, value in matches:
                out[pid] = out.get(pid, 0.0) + value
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
