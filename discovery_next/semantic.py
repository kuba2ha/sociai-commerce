"""Local BGE-M3 embeddings with a versioned cache, and two dense backends.

Reuses the loopback-only Ollama and Typesense calls of hybrid_lab. Never pulls a
model, never sends anything off this computer, and only ever creates and deletes
its own uniquely named Typesense collection.
"""
import hashlib
import json
import math
import sqlite3
import time
import urllib.parse
import uuid
from array import array
from contextlib import closing
from pathlib import Path

import discovery as d
import hybrid_lab
from . import DATA

CACHE_VERSION = 1
DOC_VERSION = "name-description-v1"
CACHE = DATA / "lab" / f"embeddings-v{CACHE_VERSION}.sqlite3"
COLLECTION_PREFIX = "sociai_next_lab_"
BATCH = 16


class Unavailable(RuntimeError):
    """A local prerequisite of the live experiment is missing."""


def doc_text(product):
    """Retrieval evidence only; nothing read from here becomes a product fact."""
    return product["name"] + "\n" + product["description"][:2000]


def model_info():
    """Name and digest of the installed model. Never downloads one."""
    try:
        models = hybrid_lab.request(hybrid_lab.OL, "/api/tags", timeout=10).get("models", [])
    except (OSError, ValueError) as error:
        raise Unavailable("Ollama neběží na 127.0.0.1:11434.") from error
    wanted = (hybrid_lab.MODEL, hybrid_lab.MODEL + ":latest")
    for model in models:
        if model.get("name") in wanted:
            return {"model": model["name"], "digest": model["digest"],
                    "size_bytes": model.get("size")}
    raise Unavailable(f"Model {hybrid_lab.MODEL} není stažený. Stažení (asi 1,2 GB) vyžaduje souhlas vlastníka: "
                      f"ollama pull {hybrid_lab.MODEL}")


def unit(vector):
    """Length-one float vector, so that a dot product is the cosine."""
    length = math.sqrt(math.fsum(x * x for x in vector))
    if not vector or not math.isfinite(length) or not length:
        raise ValueError("invalid embedding")
    return array("f", (x / length for x in vector))


def document_vectors(products, info, cache=CACHE, embed=None):
    """({product id: unit vector}, stats). Cached per model digest, document version and text."""
    embed = embed or hybrid_lab.embed
    started = time.perf_counter()
    cache = Path(cache)
    cache.parent.mkdir(parents=True, exist_ok=True)
    texts = {p["id"]: doc_text(p) for p in products}
    keys = {pid: hashlib.sha256(text.encode()).hexdigest() for pid, text in texts.items()}
    identity = (info["model"], info["digest"], DOC_VERSION)
    with closing(sqlite3.connect(cache)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS vectors(model TEXT, digest TEXT, doc_version TEXT, "
                   "text_sha TEXT, vector BLOB, PRIMARY KEY(model, digest, doc_version, text_sha))")
        known = dict(db.execute("SELECT text_sha, vector FROM vectors WHERE model=? AND digest=? "
                                "AND doc_version=?", identity))
        missing = sorted({keys[pid]: texts[pid] for pid in texts if keys[pid] not in known}.items())
        for start in range(0, len(missing), BATCH):
            batch = missing[start:start + BATCH]
            for (sha, _text), vector in zip(batch, embed([text for _sha, text in batch]), strict=True):
                known[sha] = unit(vector).tobytes()
                db.execute("INSERT INTO vectors VALUES (?,?,?,?,?)", identity + (sha, known[sha]))
            db.commit()  # An interrupted run keeps the finished batches.
    vectors = {pid: array("f", known[sha]) for pid, sha in keys.items()}
    if len({len(v) for v in vectors.values()}) > 1:
        raise ValueError("cached vectors differ in length")
    corpus = hashlib.sha256(json.dumps(sorted(keys.items())).encode()).hexdigest()[:16]
    return vectors, {"model": info["model"], "model_digest": info["digest"], "doc_version": DOC_VERSION,
                     "cache_version": CACHE_VERSION, "corpus_digest": corpus, "documents": len(vectors),
                     "dimensions": len(next(iter(vectors.values()), ())),
                     "computed": len(missing), "from_cache": len(known.keys() & set(keys.values())) - len(missing),
                     "seconds": round(time.perf_counter() - started, 2)}


def query_vector(query, embed=None):
    return unit((embed or hybrid_lab.embed)([query])[0])


class ExactDense:
    """Exhaustive cosine in this process: deterministic, ties ordered by id."""
    name = "exact"

    def __init__(self, vectors):
        self.vectors = sorted(vectors.items())

    def search(self, vector, depth):
        ranked = sorted((-math.sumprod(vector, other), pid) for pid, other in self.vectors)
        return [pid for _score, pid in ranked[:depth]]

    def close(self):
        pass


class Typesense:
    """A temporary collection for the experiment; close() removes only that one."""
    name = "typesense"

    def __init__(self, products, vectors, key, url=None, request=None, hnsw=None):
        url = url or hybrid_lab.TS
        if urllib.parse.urlsplit(url).hostname not in ("127.0.0.1", "localhost"):
            raise ValueError("Typesense lab accepts only a loopback address")
        if not key:
            raise Unavailable("Chybí SOCIAI_TYPESENSE_KEY pro lokální Typesense.")
        self.url, self.key, self.request = url, key, request or hybrid_lab.request
        self.collection, self.created = COLLECTION_PREFIX + uuid.uuid4().hex[:12], False
        started = time.perf_counter()
        dimensions = len(next(iter(vectors.values())))
        try:
            self._call("/collections", {"name": self.collection, "fields": [
                {"name": "name", "type": "string"}, {"name": "text", "type": "string"},
                {"name": "embedding", "type": "float[]", "num_dim": dimensions}
                | ({"hnsw_params": dict(hnsw)} if hnsw else {})]})
            self.created = True
            for start in range(0, len(products), 100):
                batch = products[start:start + 100]
                lines = "\n".join(json.dumps(
                    {"id": p["id"], "name": d.norm(p["name"]), "text": d.norm(p["description"][:2000]),
                     "embedding": list(vectors[p["id"]])}, ensure_ascii=False, allow_nan=False) for p in batch)
                result = self._call(f"/collections/{self.collection}/documents/import?action=create",
                                    lines, raw=True)
                if len(result) != len(batch) or not all(r.get("success") for r in result):
                    raise ValueError("Typesense import failed")
        except BaseException:
            self.close()
            raise
        self.build_seconds = round(time.perf_counter() - started, 2)

    def _call(self, path, body=None, **options):
        return self.request(self.url, path, body, key=self.key, **options)

    def _search(self, params):
        params = {"collection": self.collection, "exclude_fields": "embedding,text"} | params
        result = self._call("/multi_search", {"searches": [params]})["results"][0]
        if "error" in result:
            raise ValueError("Typesense search failed: " + str(result["error"]))
        return [hit["document"]["id"] for hit in result.get("hits", [])]

    def search(self, vector, depth):
        return [pid for pid, _distance in self.nearest(vector, depth)]

    def nearest(self, vector, depth, ef=None):
        """[(id, vector_distance)] from the native HNSW index. Typesense's cosine distance is
        1 - cosine: a rank signal, not a probability."""
        values = json.dumps(list(vector), separators=(",", ":"), allow_nan=False)
        query = f"embedding:({values}, k: {depth}" + (f", ef: {int(ef)}" if ef else "") + ")"
        params = {"collection": self.collection, "exclude_fields": "embedding,text", "q": "*",
                  "per_page": depth, "vector_query": query}
        result = self._call("/multi_search", {"searches": [params]})["results"][0]
        if "error" in result:
            raise ValueError("Typesense search failed: " + str(result["error"]))
        return [(hit["document"]["id"], hit.get("vector_distance")) for hit in result.get("hits", [])]

    def keyword(self, words, depth):
        if not words:
            return []
        return self._search({"q": " ".join(words), "query_by": "name,text", "query_by_weights": "3,1",
                             "per_page": depth, "num_typos": 2, "prefix": False,
                             "drop_tokens_threshold": depth,
                             "enable_typos_for_numerical_tokens": False,
                             "enable_typos_for_alpha_numerical_tokens": False})

    def close(self):
        if self.created:
            self.request(self.url, "/collections/" + self.collection, method="DELETE", key=self.key)
            self.created = False
