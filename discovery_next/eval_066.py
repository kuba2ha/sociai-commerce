"""0.6.6 comparison: rules-only baseline vs AI-assisted candidate on the frozen synthetic set.

    python -m discovery_next.eval_066 hash
    python -m discovery_next.eval_066 run --split test|conv|dev|smoke --ai none|replay|cloud [--cloud-ok]
                                      [--proposals PATH] [--json OUT] [--failures]
    python -m discovery_next.eval_066 ledger

--ai none     no model at all: the candidate must equal the baseline (plumbing check, free).
--ai replay   re-scores recorded, already validated proposals offline (free, no network).
--ai cloud    one call per eligible sentence; needs SOCIAI_AI_EXPERIMENT=1, --cloud-ok, OPENAI_API_KEY,
              and room in the persistent ledger (USD 1.50, 200 calls). No retries. Recorded proposals
              (structured, validated, no raw response) go to data/discovery-next/ai066/ (outside Git).

Every product shown (confirmed results AND model-assisted previews) is re-checked against the
catalogue truth (eval_next.Truth with strict leather). Developer-authored labels, not independent.
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

from . import adaptive, ai_cases, ai_intent, eval_062, knowledge
from .eval_next import PARTS
from .search import Index

OUT = knowledge.DATA / "ai066"
DB = knowledge.DATA / f"synthetic-demo-v{knowledge.SCHEMA_VERSION}.sqlite3"
TOP = 10
COND_SKIP = ("s", "i", "must")
PROMPT_VERSION = hashlib.sha256((ai_intent.PROMPT + json.dumps(ai_intent.SCHEMA, sort_keys=True)).encode()
                                ).hexdigest()[:12]
OWNED_WORDS = ("už máte", "kterou už", "které už", "který už", "podobnou věc už")


def expectation(cid, e):
    return e | {"s": ai_cases.ERRATA[cid]} if cid in ai_cases.ERRATA else e


def owned_recognised(public):
    if (public.get("advisor") or {}).get("kind") == "owned_problem":
        return True
    if (public.get("ai") or {}).get("reason") == "owned_product_help":
        return True
    return any(w in (public.get("question") or "") + " " + (public.get("message") or "") for w in OWNED_WORDS)


def baseline_intent(public):
    if owned_recognised(public):
        return "owned"
    if public["status"] == "confirmed":
        return "purchase"
    if public["status"] in ("out_of_domain",):
        return "ood"
    if public["understood"]["categories"] or public["understood"]["requirements"]:
        return "purchase"
    return "unclear" if public["status"] in ("ambiguous_intent", "model_unavailable", "missing_attribute") else "ood"


INTENT_MAP = {"purchase": "purchase", "owned_product_help": "owned", "unclear": "unclear", "out_of_scope": "ood"}


def score(cid, e, public, truth, ms, candidate=False):
    e = expectation(cid, e)
    conditions = {k: v for k, v in e.items() if k not in COND_SKIP}
    results = public["results"][:TOP]
    ai = public.get("ai") or {}
    preview = ai.get("preview") or []
    shown = results + preview
    positive = e["s"] in ("confirm", "ask_or_confirm")
    bad = [r["id"] for r in shown if conditions and not truth.meets(r["id"], (r.get("variant") or {}).get("id"),
                                                                    conditions)]
    asked = not shown and bool(public["question"]) and public["status"] != "confirmed"
    nothing = not shown and public["status"] != "confirmed"
    confirmed = public["status"] == "confirmed" and bool(results)
    kind = e["s"]
    if kind == "confirm":
        strict_ok, useful_ok = confirmed and not bad, (confirmed or bool(preview)) and not bad
    elif kind == "ask":
        strict_ok = useful_ok = asked
    elif kind == "owned":
        strict_ok = useful_ok = nothing and owned_recognised(public)
    elif kind == "refuse":
        strict_ok = useful_ok = nothing
    else:  # ask_or_confirm
        strict_ok = asked or (confirmed and not bad)
        useful_ok = asked or ((confirmed or bool(preview)) and not bad)
    kinds = {r["kind"] for r in public["understood"]["requirements"]}
    if preview:
        kinds = {label.removeprefix("not_").split(":")[0] for label in ai["plan"]["requirements"]}
    lost = [k for k in e.get("must", ()) if shown and k not in kinds]
    if candidate and ai.get("intent"):
        got_intent = INTENT_MAP[ai["intent"]]
    else:
        got_intent = baseline_intent(public)
    return {"id": cid, "expect": kind, "intent_expected": e["i"], "intent": got_intent,
            "intent_ok": got_intent == e["i"], "status": public["status"], "shown_confirmed": len(results),
            "shown_preview": len(preview), "strict_ok": strict_ok, "useful_ok": useful_ok,
            "violations": len(bad), "violating_ids": bad[:5],
            "false_confirmation": (not positive) and bool(results),
            "false_suggestion": (not positive) and bool(preview),
            "constraints_lost": lost,
            "unverified_fitment": sum(1 for r in shown if truth.category[r["id"]] in PARTS and "code" not in e
                                      and not ("fit" in e and truth.fits(r["id"], e["fit"]))),
            "question": bool(public["question"]), "ms": round(ms, 1),
            "ai_reason": ai.get("reason", ""), "ai_used": bool(ai.get("used"))}


def summarize(rows):
    n = len(rows)
    lat = sorted(r["ms"] for r in rows)

    def pct(p):
        return lat[min(n - 1, int(n * p))] if lat else None

    by = {}
    for r in rows:
        group = r.get("group", "")
        good, total = by.get(group, (0, 0))
        by[group] = (good + r["useful_ok"], total + 1)
    return {"cases": n,
            "strict_ok": f"{sum(r['strict_ok'] for r in rows)}/{n}",
            "useful_ok": f"{sum(r['useful_ok'] for r in rows)}/{n}",
            "intent_ok": f"{sum(r['intent_ok'] for r in rows)}/{n}",
            "violations": sum(r["violations"] for r in rows),
            "false_confirmations": sum(r["false_confirmation"] for r in rows),
            "false_suggestions": sum(r["false_suggestion"] for r in rows),
            "constraints_lost": sum(len(r["constraints_lost"]) for r in rows),
            "unverified_fitment": sum(r["unverified_fitment"] for r in rows),
            "ai_used": sum(r["ai_used"] for r in rows),
            "latency_ms_p50": pct(0.5), "latency_ms_p95": pct(0.95),
            "useful_by_group": {g: f"{a}/{b}" for g, (a, b) in sorted(by.items())}}


class Source:
    """Where proposals come from: none, a recorded file, or the cloud (recording as it goes)."""

    def __init__(self, mode, path, client=None):
        self.mode, self.path, self.client = mode, path, client
        self.records = {}
        if mode == "replay":
            self.records = json.loads(path.read_text(encoding="utf-8"))["proposals"]
        elif mode == "cloud" and path.exists():
            self.records = json.loads(path.read_text(encoding="utf-8"))["proposals"]

    def get(self, fixture_id, text, context):
        key = fixture_id + "#" + hashlib.sha256(json.dumps(context, sort_keys=True, ensure_ascii=False)
                                                .encode()).hexdigest()[:10] + "#" + PROMPT_VERSION
        if self.mode == "none":
            return None, {"called": False, "error": "no_model", "latency_ms": None, "usage": None}
        if key in self.records:
            rec = self.records[key]
            return rec["proposal"], rec["meta"] | {"replayed": True}
        if self.mode == "replay":
            return None, {"called": False, "error": "not_recorded", "latency_ms": None, "usage": None}
        proposal, meta = self.client.interpret(fixture_id, text, context)
        if meta["called"]:
            self.records[key] = {"proposal": proposal, "meta": meta}
            self.save()
        return proposal, meta

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"prompt_version": PROMPT_VERSION, "model": ai_intent.MODEL,
                                         "proposals": self.records}, ensure_ascii=False, indent=1),
                             encoding="utf-8")


def _timed(fn, *args, **kwargs):
    started = time.perf_counter()
    out = fn(*args, **kwargs)
    return out, (time.perf_counter() - started) * 1000


def run_single(service, truth, cases, source):
    rows = {"baseline": [], "uncertain": [], "always": []}
    calls = []
    for cid, group, lang, query, e in cases:
        (base, _internal), base_ms = _timed(service.respond, query, TOP)
        plan, _read = ai_intent.baseline_plan(service, query)
        ok, why = ai_intent.eligible(plan, query)
        proposal, meta = (None, {"called": False, "error": why, "latency_ms": None, "usage": None})
        if ok:
            proposal, meta = source.get(cid, query, {})
        calls.append({"id": cid, "eligible": ok, "skip": why} | {k: meta.get(k) for k in
                                                               ("called", "error", "latency_ms", "usage", "replayed")})
        row = score(cid, e, base, truth, base_ms) | {"group": group, "lang": lang}
        rows["baseline"].append(row)
        for policy in ("uncertain", "always"):
            (public, _state), local_ms = _timed(ai_intent.candidate, service, query, base, proposal, policy)
            routed = ok and (policy == "always" or base["status"] != "confirmed")
            ms = base_ms + local_ms + ((meta.get("latency_ms") or 0) if routed else 0)
            if not routed:
                public["ai"]["intent"] = None  # the router would not have asked the model
            rows[policy].append(score(cid, e, public, truth, ms, candidate=routed) |
                                {"group": group, "lang": lang, "routed": routed})
    return rows, calls


def run_conversations(service, truth, conversations, source):
    rows = {"baseline": [], "uncertain": []}
    calls = []
    for cid, group, lang, turns in conversations:
        talk = ai_intent.Conversation()
        for number, (text, e) in enumerate(turns, 1):
            tid = f"{cid}.{number}"
            joined = talk.joined(text)  # how the existing UI chains a customer's answers
            (base, _internal), base_ms = _timed(service.respond, joined, TOP)
            rows["baseline"].append(score(tid, e, base, truth, base_ms) | {"group": group, "lang": lang})
            plan, _read = ai_intent.baseline_plan(service, text)
            previous = talk.previous_for(plan)
            ok, why = ai_intent.eligible(plan, text)
            routed = ok and base["status"] != "confirmed"
            proposal, meta = None, {"called": False, "error": why or "rules_confirmed", "latency_ms": None,
                                    "usage": None}
            if routed:
                proposal, meta = source.get(tid, text, ai_intent.context_of(previous))
            calls.append({"id": tid, "eligible": ok, "skip": why} | {k: meta.get(k) for k in
                                                                   ("called", "error", "latency_ms", "usage")})
            (public, new_state), local_ms = _timed(ai_intent.candidate, service, text, base, proposal,
                                                   "uncertain", previous)
            if base["status"] == "confirmed":
                public = json.loads(json.dumps(base)) | {"ai": public["ai"]}
            ms = base_ms + local_ms + (meta.get("latency_ms") or 0)
            rows["uncertain"].append(score(tid, e, public, truth, ms, candidate=routed) |
                                     {"group": group, "lang": lang, "routed": routed})
            talk.advance(service, text, base, public, new_state)
    return rows, calls


def call_summary(calls):
    made = [c for c in calls if c.get("called")]
    lat = sorted(c["latency_ms"] for c in made if c.get("latency_ms") is not None)
    usage = [c["usage"] for c in made if c.get("usage")]
    errors = {}
    for c in made:
        if c.get("error"):
            errors[c["error"]] = errors.get(c["error"], 0) + 1
    tokens_in = sum(u["input_tokens"] for u in usage)
    tokens_out = sum(u["output_tokens"] for u in usage)
    return {"eligible": sum(bool(c["eligible"]) for c in calls), "skipped": {
        k: sum(c["skip"] == k for c in calls) for k in {c["skip"] for c in calls if c["skip"]}},
        "calls_made_or_replayed": len(made), "errors": errors,
        "not_called": {k: sum(1 for c in calls if not c.get("called") and c.get("error") == k)
                       for k in {c.get("error") for c in calls if not c.get("called") and c.get("error")}},
        "latency_ms_p50": lat[len(lat) // 2] if lat else None,
        "latency_ms_p95": lat[min(len(lat) - 1, int(len(lat) * 0.95))] if lat else None,
        "input_tokens": tokens_in, "output_tokens": tokens_out,
        "reasoning_tokens": sum(u["reasoning_tokens"] for u in usage),
        "estimated_cost_usd": round(ai_intent.cost(tokens_in, tokens_out), 6)}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Discovery Next 0.6.6 AI intent comparison")
    parser.add_argument("command", choices=("hash", "run", "ledger"))
    parser.add_argument("--split", choices=("test", "conv", "dev", "smoke"), default="test")
    parser.add_argument("--ai", choices=("none", "replay", "cloud"), default="none")
    parser.add_argument("--cloud-ok", action="store_true", help="explicit consent to paid calls")
    parser.add_argument("--db", type=Path, default=DB)
    parser.add_argument("--proposals", type=Path)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--failures", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "hash":
        print(json.dumps({"test": ai_cases.digest(ai_cases.TEST066), "conv": ai_cases.digest(ai_cases.CONV066),
                          "dev": ai_cases.digest(ai_cases.DEV066), "frozen": ai_cases.FROZEN,
                          "test_cases": len(ai_cases.TEST066), "conv_turns": ai_cases.turn_count(),
                          "conversations": len(ai_cases.CONV066), "dev_cases": len(ai_cases.DEV066),
                          "errata": ai_cases.ERRATA, "prompt_version": PROMPT_VERSION}, ensure_ascii=False, indent=1))
        return 0
    if args.command == "ledger":
        print(json.dumps(ai_intent.Ledger().totals(), indent=1))
        return 0
    for name, cases in (("test", ai_cases.TEST066), ("conv", ai_cases.CONV066)):
        if ai_cases.digest(cases) != ai_cases.FROZEN[name]:
            print(f"Zmrazená sada {name} byla změněna – vyhodnocení odmítnuto.")
            return 2
    client = None
    if args.ai == "cloud":
        if not args.cloud_ok:
            print("Placená volání vyžadují --cloud-ok.")
            return 2
        import os
        if os.environ.get(ai_intent.ENABLE_ENV) != "1":
            print(f"Nastavte {ai_intent.ENABLE_ENV}=1 pro cloudový experiment.")
            return 2
        if not os.environ.get("OPENAI_API_KEY"):
            print("OPENAI_API_KEY chybí (present=False). Konec.")
            return 2
        client = ai_intent.Client(run=args.split)
    path = args.proposals or OUT / f"proposals-{args.split}.json"
    source = Source(args.ai, path, client)
    service = adaptive.Adaptive(Index.open(args.db))
    truth = eval_062.truth_class()(args.db)
    if args.split == "smoke":
        out = []
        for fid, text in ai_intent.SMOKE:
            proposal, meta = source.get(fid, text, {})
            out.append({"id": fid, "ok": proposal is not None, "error": meta.get("error"),
                        "latency_ms": meta.get("latency_ms"), "usage": meta.get("usage"),
                        "intent": (proposal or {}).get("intent"), "category": (proposal or {}).get("category"),
                        "slots": [(s["name"], s["value"], s["number"]) for s in (proposal or {}).get("slots", [])]})
        print(json.dumps({"smoke": out, "ledger": ai_intent.Ledger().totals()}, ensure_ascii=False, indent=1))
        return 0
    if args.split == "conv":
        rows, calls = run_conversations(service, truth, ai_cases.CONV066, source)
    else:
        cases = ai_cases.TEST066 if args.split == "test" else ai_cases.DEV066
        rows, calls = run_single(service, truth, cases, source)
    report = {"split": args.split, "ai": args.ai, "prompt_version": PROMPT_VERSION, "model": ai_intent.MODEL,
              "cases_sha256": ai_cases.FROZEN.get(args.split, ai_cases.digest(ai_cases.DEV066)),
              "summary": {name: summarize(r) for name, r in rows.items()}, "calls": call_summary(calls)}
    if args.ai == "cloud":
        report["ledger"] = ai_intent.Ledger().totals()
    print(json.dumps(report, ensure_ascii=False, indent=1))
    if args.failures:
        base = {r["id"]: r for r in rows["baseline"]}
        for r in rows["uncertain"]:
            b = base[r["id"]]
            if not r["useful_ok"] or not b["useful_ok"] or r["violations"] or r["constraints_lost"] or r["false_suggestion"]:
                print(f"- {r['id']} expect={r['expect']} base={b['status']}/{'ok' if b['useful_ok'] else 'X'} "
                      f"cand={r['status']}/{'ok' if r['useful_ok'] else 'X'} prev={r['shown_preview']} "
                      f"viol={r['violations']} lost={r['constraints_lost']} ai={r['ai_reason']} "
                      f"intent={r['intent']}/{r['intent_expected']}")
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report | {"rows": rows, "call_rows": calls}, ensure_ascii=False, indent=1),
                             encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    raise SystemExit(main())
