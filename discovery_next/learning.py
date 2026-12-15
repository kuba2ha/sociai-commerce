"""0.6.4 local feedback foundation: opt-in interaction events and an offline ranking experiment.

Nothing here is on by default, nothing leaves the computer and nothing learns live.

Events (schema 1) describe what a demo visitor saw and did, never who they are:
random per-page session and per-search ids, the tenant and catalogue generation the
server stamps itself, the ranking version, structured intent keys (no query text),
product ids with ranks, and an explicit useful / not useful answer. No names, e-mails,
IP addresses, user agents, URLs or persistent identifiers. A click counts only when
the same search showed that product before; repeats are ignored.

The offline experiment (`python -m discovery_next.learning replay`) aggregates
impressions, clicks and explicit feedback per intent and product, corrects for
position bias, ignores sparse data and turns the rest into a bounded move of at most
MAX_SHIFT places inside the first page of already verified products. It never adds
or removes a product, never touches an exact-code answer or a price sort. A frozen
aggregate can be loaded with --experimental-ranking; restart without it to roll back.
"""
import argparse
import hashlib
import json
import math
import random
import re
import sys
import threading
import time
from collections import OrderedDict, defaultdict
from pathlib import Path

from . import DATA

SCHEMA = 1
EVENTS = DATA / "events" / "local-events.jsonl"
MAX_EVENTS = 5000
MAX_FILE_BYTES = 2_000_000
MAX_BODY = 4096
RETENTION_DAYS = 7
TYPES = ("impression", "click", "expand_all", "feedback", "filter", "clarification", "simulated_conversion")
FEEDBACK = ("useful", "not_useful")
FILTERS = ("price_max", "size", "color", "brand", "stock", "sort", "reset")
ID = re.compile(r"[0-9a-f]{16}")
PRODUCT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}")
# Requirement keys as QueryPlan.label() writes them, e.g. "warmth:True", "not_color:black", "brand:syn korvan".
INTENT_KEY = re.compile(r"[a-z_]{1,24}(?::[A-Za-z0-9_.,:+ -]{1,48})?")
MAX_SHOWN = 24
# Offline experiment bounds.
MIN_IMPRESSIONS = 20
MAX_SHIFT = 2
FEEDBACK_WEIGHT = 3.0


class Rejected(ValueError):
    """A malformed, unknown or unassociated event. Its text is safe to return."""


def intent_signature(intent):
    """Stable key of what was asked: sorted categories and requirement keys, no free text."""
    return "|".join(sorted(intent.get("categories", ()))) + "#" + "|".join(sorted(intent.get("requirements", ())))


def validate(raw, known):
    """A clean event dict from untrusted JSON bytes. known(product id) -> bool."""
    if not isinstance(raw, (bytes, bytearray)) or not 0 < len(raw) <= MAX_BODY:
        raise Rejected("Událost je prázdná nebo příliš velká.")
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise Rejected("Událost není platný JSON.") from None
    allowed = {"v", "type", "session", "search", "intent", "shown", "offset", "product", "rank", "value", "filter"}
    if not isinstance(data, dict) or set(data) - allowed:
        raise Rejected("Událost má nepovolená pole.")
    if data.get("v") != SCHEMA or data.get("type") not in TYPES:
        raise Rejected("Neznámá verze nebo druh události.")
    for key in ("session", "search"):
        if not isinstance(data.get(key), str) or not ID.fullmatch(data[key]):
            raise Rejected("Chybí náhodný identifikátor relace nebo hledání.")
    kind = data["type"]
    event = {"v": SCHEMA, "type": kind, "session": data["session"], "search": data["search"]}
    intent = data.get("intent")
    if kind == "impression":
        if not isinstance(intent, dict) or set(intent) - {"categories", "requirements"}:
            raise Rejected("Záměr musí mít jen kategorie a podmínky.")
        cats, reqs = intent.get("categories", []), intent.get("requirements", [])
        if not (isinstance(cats, list) and isinstance(reqs, list) and len(cats) <= 12 and len(reqs) <= 16
                and all(isinstance(c, str) and re.fullmatch(r"[a-z_]{1,24}", c) for c in cats)
                and all(isinstance(r, str) and INTENT_KEY.fullmatch(r) for r in reqs)):
            raise Rejected("Záměr má neplatný tvar.")
        shown = data.get("shown")
        if not isinstance(shown, list) or not 0 < len(shown) <= MAX_SHOWN:
            raise Rejected("Zobrazení musí mít 1–24 výrobků.")
        ids = []
        for entry in shown:
            if not (isinstance(entry, str) and PRODUCT.fullmatch(entry) and known(entry)) or entry in ids:
                raise Rejected("Zobrazený výrobek není v katalogu.")
            ids.append(entry)
        offset = data.get("offset", 0)
        if type(offset) is not int or not 0 <= offset <= 2000:
            raise Rejected("Posun stránky musí být 0–2000.")
        event |= {"intent": {"categories": sorted(set(cats)), "requirements": sorted(set(reqs))}, "shown": ids,
                  "offset": offset}
    elif kind in ("click", "feedback", "simulated_conversion"):
        product = data.get("product")
        if not (isinstance(product, str) and PRODUCT.fullmatch(product) and known(product)):
            raise Rejected("Výrobek není v katalogu.")
        event["product"] = product
        if kind == "feedback":
            if data.get("value") not in FEEDBACK:
                raise Rejected("Zpětná vazba je useful nebo not_useful.")
            event["value"] = data["value"]
    elif kind == "filter":
        if data.get("filter") not in FILTERS:
            raise Rejected("Neznámý filtr.")
        event["filter"] = data["filter"]
    elif kind == "clarification":
        value = data.get("value")
        if not (isinstance(value, str) and re.fullmatch(r"[a-z_]{1,24}", value)):
            raise Rejected("Volba upřesnění má neplatný tvar.")
        event["value"] = value
    return event


class Collector:
    """Local append-only store with bounded size and age. Thread safe; one per server."""

    def __init__(self, path=EVENTS, tenant="local", generation=1, ranking="", known=lambda _id: False,
                 clock=time.time, max_events=MAX_EVENTS):
        self.path, self.tenant, self.generation, self.ranking = Path(path), tenant, generation, ranking
        self.known, self.clock, self.max_events = known, clock, max_events
        self.lock = threading.Lock()
        self.impressions = OrderedDict()  # search id -> {product id: rank}, bounded
        self.seen = set()  # (search, type, product) already stored
        self.events = self._load()

    def _load(self):
        if not self.path.is_file():
            return []
        cutoff = self.clock() - RETENTION_DAYS * 86400
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict) and event.get("ts", 0) >= cutoff and event.get("tenant") == self.tenant:
                out.append(event)
        out = out[-self.max_events:]
        for event in out:
            self._remember(event)
        return out

    def _remember(self, event):
        if event["type"] == "impression":
            self.impressions[event["search"]] = {p: rank for rank, p in enumerate(event["shown"],
                                                                                   1 + event.get("offset", 0))}
            while len(self.impressions) > self.max_events:
                self.impressions.popitem(last=False)
        self.seen.add((event["search"], event["type"], event.get("product", event.get("filter", ""))))

    def add(self, raw):
        """Validate, associate, de-duplicate and store one event. Returns (stored, reason)."""
        event = validate(raw, self.known)
        with self.lock:
            shown = self.impressions.get(event["search"])
            if event["type"] != "impression" and shown is None:
                raise Rejected("Událost nepatří k žádnému zobrazení.")
            if "product" in event:
                if event["product"] not in shown:
                    raise Rejected("Výrobek v tomto hledání nebyl zobrazen.")
                event["rank"] = shown[event["product"]]
            key = (event["search"], event["type"], event.get("product", event.get("filter", "")))
            if key in self.seen and event["type"] != "filter":
                return False, "duplicate"
            # Stamped here, never trusted from the browser. Minutes are enough for retention.
            event |= {"tenant": self.tenant, "generation": self.generation, "ranking": self.ranking,
                      "ts": int(self.clock() // 60 * 60)}
            self.events.append(event)
            self._remember(event)
            if len(self.events) > self.max_events:
                self.events = self.events[-self.max_events:]
                self._rewrite()
            else:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(event, ensure_ascii=False) + "\n")
                if self.path.stat().st_size > MAX_FILE_BYTES:
                    self.events = self.events[len(self.events) // 2:]
                    self._rewrite()
            return True, "stored"

    def _rewrite(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in self.events), encoding="utf-8")

    def clear(self):
        with self.lock:
            self.events, self.impressions, self.seen = [], OrderedDict(), set()
            self.path.unlink(missing_ok=True)

    def status(self):
        with self.lock:
            counts = defaultdict(int)
            for event in self.events:
                counts[event["type"]] += 1
            return {"enabled": True, "events": len(self.events), "by_type": dict(counts),
                    "max_events": self.max_events, "retention_days": RETENTION_DAYS, "tenant": self.tenant}


# ---------- offline aggregation and the bounded experimental ranking ----------

def aggregate(events, tenant="local"):
    """Per intent signature and product: position-weighted exposure, clicks, explicit feedback.

    Exposure uses an examination model 1/log2(rank+1), so a click at rank 8 counts more
    than one at rank 1. A product is clicked at most once per search. Only one tenant."""
    intents, stats = {}, defaultdict(lambda: {"impressions": 0, "exposure": 0.0, "clicks": 0,
                                               "useful": 0, "not_useful": 0})
    clicked = set()
    for event in events:
        if event.get("tenant", tenant) != tenant:
            continue
        if event["type"] == "impression":
            signature = intent_signature(event["intent"])
            intents[event["search"]] = signature
            for rank, product in enumerate(event["shown"], 1 + event.get("offset", 0)):
                row = stats[(signature, product)]
                row["impressions"] += 1
                row["exposure"] += 1 / math.log2(rank + 1)
        elif event["type"] in ("click", "feedback") and event["search"] in intents:
            row = stats[(intents[event["search"]], event["product"])]
            if event["type"] == "click" and (event["search"], event["product"]) not in clicked:
                clicked.add((event["search"], event["product"]))
                row["clicks"] += 1
            elif event["type"] == "feedback":
                row[event["value"]] += 1
    return {f"{sig}@{product}": row for (sig, product), row in stats.items()}


def boosts(table, min_impressions=MIN_IMPRESSIONS):
    """Signed preference in [-1, 1] per key; sparse rows are left out entirely."""
    by_intent = defaultdict(list)
    for key, row in table.items():
        by_intent[key.split("@")[0]].append(row)
    rate = {sig: (sum(r["clicks"] for r in rows) + 1) / (sum(r["exposure"] for r in rows) + 2)
            for sig, rows in by_intent.items()}
    out = {}
    for key, row in table.items():
        if row["impressions"] < min_impressions:
            continue
        expected = rate[key.split("@")[0]]
        # Smoothed position-corrected click rate relative to the intent's average.
        ctr = (row["clicks"] + expected * 5) / (row["exposure"] + 5)
        signal = math.tanh(math.log(ctr / expected))
        signal += FEEDBACK_WEIGHT * (row["useful"] - row["not_useful"]) / (row["impressions"] + 10)
        out[key] = max(-1.0, min(1.0, signal))
    return out


class Experiment:
    """Frozen, opt-in reordering inside the first page of verified products."""

    def __init__(self, preference, source=""):
        self.preference = dict(preference)
        digest = hashlib.sha256(json.dumps(self.preference, sort_keys=True).encode()).hexdigest()[:8]
        self.version = f"rules-0.6.4+fb-{digest}"
        self.source = source

    @classmethod
    def load(cls, path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("schema") != "ranking-experiment-1":
            raise ValueError("experiment: očekávám schema ranking-experiment-1")
        pref = data.get("preference")
        if not isinstance(pref, dict) or not all(isinstance(v, (int, float)) and -1 <= v <= 1 for v in pref.values()):
            raise ValueError("experiment: preference musí být čísla -1 až 1")
        return cls(pref, str(path))

    def reorder(self, items, intent):
        """Same items; every item ends at most MAX_SHIFT places from where it was, up or down.

        Each place is filled in turn. An item whose last allowed place has come is placed first
        (deadlines are distinct, so this never fails); otherwise the best preference among items
        allowed this far up wins, ties in the original order. Stable when nothing is known."""
        signature = intent_signature(intent)
        prefer = [self.preference.get(f"{signature}@{item['id']}", 0.0) for item in items]
        # A tie in position goes to the stronger preference, then to the original order.
        score = [(position - MAX_SHIFT * value, -value) for position, value in enumerate(prefer)]
        left, out = set(range(len(items))), []
        for place in range(len(items)):
            due = place - MAX_SHIFT
            if due in left:
                pick = due
            else:
                pick = min((i for i in left if i <= place + MAX_SHIFT), key=lambda i: (score[i], i))
            left.remove(pick)
            out.append(items[pick])
        return out


def intent_of(plan):
    """The same structured intent the widget reports: categories and requirement keys."""
    return {"categories": sorted(plan.categories),
            "requirements": sorted(r.label() for r in plan.requirements
                                   if r.kind not in ("unread", "negation", "relation", "complaint"))}


# ---------- synthetic replay: baseline against candidate, labelled simulated ----------

def simulate(index_products, sessions=600, seed=64, page=8):
    """Simulated visitors only. Each intent has one hidden 'liked' product; visitors look
    at rank r with probability 1/log2(r+1), click what they examine with a higher chance
    when it is the liked one, and sometimes say useful / not useful. Returns events."""
    rng = random.Random(seed)
    intents = {}
    for product in index_products:
        intents.setdefault(product["category"], []).append(product["id"])
    usable = {c: sorted(ids)[:page] for c, ids in intents.items() if len(ids) >= page}
    liked = {c: rng.choice(ids[2:]) for c, ids in usable.items()}  # never already at the top
    events = []
    for n in range(sessions):
        category = rng.choice(sorted(usable))
        shown = usable[category]
        search = f"{rng.getrandbits(64):016x}"
        events.append({"type": "impression", "search": search, "tenant": "local", "shown": list(shown),
                       "intent": {"categories": [category], "requirements": [f"category:{category}"]}})
        for rank, product in enumerate(shown, 1):
            if rng.random() > 1 / math.log2(rank + 1):
                continue
            if rng.random() < (0.55 if product == liked[category] else 0.08):
                events.append({"type": "click", "search": search, "product": product, "tenant": "local"})
                if rng.random() < 0.3:
                    events.append({"type": "feedback", "search": search, "product": product, "tenant": "local",
                                   "value": "useful" if product == liked[category] else "not_useful"})
                break
    return events, usable, liked


def replay(index_products, seed=64):
    """Train on one simulated half, measure on fresh simulated sessions: mean rank of the liked item."""
    train, usable, liked = simulate(index_products, seed=seed)
    experiment = Experiment(boosts(aggregate(train)))
    rows = []
    for category, shown in sorted(usable.items()):
        items = [{"id": i} for i in shown]
        intent = {"categories": [category], "requirements": [f"category:{category}"]}
        after = [i["id"] for i in experiment.reorder(items, intent)]
        rows.append({"intent": category, "baseline_rank": shown.index(liked[category]) + 1,
                     "candidate_rank": after.index(liked[category]) + 1,
                     "same_products": sorted(after) == sorted(shown),
                     "max_move": max(abs(shown.index(p) - after.index(p)) for p in shown)})
    table = aggregate(train)
    return {"simulated": True, "note": "Simulace, nikoli chování zákazníků. Kliky nejsou důkaz relevance.",
            "sessions": sum(1 for e in train if e["type"] == "impression"),
            "clicks": sum(1 for e in train if e["type"] == "click"),
            "rows_with_enough_data": sum(1 for r in table.values() if r["impressions"] >= MIN_IMPRESSIONS),
            "rows_sparse": sum(1 for r in table.values() if r["impressions"] < MIN_IMPRESSIONS),
            "baseline_mean_rank": round(sum(r["baseline_rank"] for r in rows) / len(rows), 3),
            "candidate_mean_rank": round(sum(r["candidate_rank"] for r in rows) / len(rows), 3),
            "max_move": max(r["max_move"] for r in rows), "all_same_products": all(r["same_products"] for r in rows),
            "intents": rows, "ranking": experiment.version}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Lokální události a offline experiment řazení (0.6.4)")
    sub = parser.add_subparsers(dest="command", required=True)
    rep = sub.add_parser("replay", help="simulovaná data: základ vs. kandidát")
    rep.add_argument("--db", type=Path, default=DATA / "synthetic-demo-v3.sqlite3")
    build = sub.add_parser("build", help="zmrazit agregát z lokálních událostí do souboru experimentu")
    build.add_argument("--events", type=Path, default=EVENTS)
    build.add_argument("--out", type=Path, required=True)
    build.add_argument("--min-impressions", type=int, default=MIN_IMPRESSIONS)
    clear = sub.add_parser("clear", help="smazat lokální události")
    clear.add_argument("--events", type=Path, default=EVENTS)
    args = parser.parse_args(argv)
    if args.command == "replay":
        from .search import Index
        report = replay(Index.open(args.db).products)
        print(json.dumps({k: v for k, v in report.items() if k != "intents"}, ensure_ascii=False, indent=1))
        return 0
    if args.command == "clear":
        Path(args.events).unlink(missing_ok=True)
        print("Lokální události smazány.")
        return 0
    if not Path(args.events).is_file():
        print(f"Žádné lokální události: {args.events}")
        return 2
    events = [json.loads(line) for line in Path(args.events).read_text(encoding="utf-8").splitlines() if line.strip()]
    preference = boosts(aggregate(events), args.min_impressions)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"schema": "ranking-experiment-1", "events": len(events),
                                    "min_impressions": args.min_impressions, "preference": preference},
                                   ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Experiment uložen: {args.out} ({len(preference)} hodnot z {len(events)} událostí)")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    raise SystemExit(main())
