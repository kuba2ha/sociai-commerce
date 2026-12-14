"""What would an AI fallback silently drop from this request?

Model suggestions and interpretations carry a category or a use case, nothing
else. Before any of them answers, a stated property that the catalogue cannot
prove, an exclusion, or (in a described need) an unread word must be put back to
the customer. Exact model names and plain unrestricted questions pass through.
"""
import re
import discovery as d
import need_parser
import smart_search as smart
import semantic_suggestions as suggestions

PROPERTIES=tuple((label,re.compile(r"\b(?:"+pattern+r")\b")) for label,pattern in (
 ("výluka",r"bez|nechci|nikoli|nikoliv|krome|nesmi|neni|nejsou|ne|misto|namisto|jine?\w*\s+nez|mimo|vyjma|nemusi|nemam\s+rad\w*|nesnasim"),
 ("materiál",r"kozen\w*|kuze|kuzi|textil\w*|latkov\w*|karbon\w*|carbon\w*|kevlar\w*|aramid\w*|merino|vlnen\w*|sklolaminat\w*|membran\w*|gore(?:[\s-]?tex)?"),
 ("certifikace",r"certifik\w*|homolog\w*|atest\w*|ece|ce|en|norma|normy|normu|aaa|aa|level|urov(?:en|ne|ni)|trida|tridy|tridu"),
 ("určení",r"damsk\w*|pansk\w*|detsk\w*|unisex"),
 ("barva",r"cern[aeyou]\w*|bil[aeyou]\w*|seda|sede|sedou|sedy|cerven\w*|modr\w*|zelen\w*|zlut\w*|oranzov\w*|ruzov\w*|reflexn\w*"),
 ("vlastnost",r"tenk\w*|tlust\w*|lehk\w*|dotyk\w*|vyhriv\w*|vyhrev\w*|neprofouk\w*|tich\w*|hluk|hlucn\w*|huc\w*"),
 ("ochrana proti vodě",r"nepromok\w*|nepromoc\w*|vodotesn\w*|vodeodol\w*|vodoodol\w*|waterproof|promok\w*|promaca\w*"),
))
WATER="ochrana proti vodě"
# Conditions and filler that add no product requirement.
PHRASES=re.compile(r"\bco\s+(?:s\s+tim|na\s+(?:ne|to))\b|\bdlouh\w*\s+(?=vylet|cest|jizd|tur)")
UNDERSTOOD=re.compile(r"(?:vitr|vetr\w*|vetru|kosa|komfort\w*|pohodln\w*|citim|necitim|vybav\w*|hlav[auy]|spolujezdc\w*|interkom\w*)")

def _unread(text):
    s=PHRASES.sub(" ",text)
    for pattern in smart.PATTERNS.values():s=re.sub(pattern," ",s)
    for pattern in (need_parser.COLD_PROBLEM,need_parser.COLD_CONTEXT,need_parser.WET):s=pattern.sub(" ",s)
    for _,pattern in need_parser.BODY:s=re.sub(pattern," ",s)
    for pattern in need_parser.HEADS.values():s=re.sub(pattern," ",s)
    return {w for w in re.findall(r"[a-z]+",s) if w not in need_parser.CONTEXT and not smart.COMMON.fullmatch(w) and not UNDERSTOOD.fullmatch(w)}

def _need(text):
    return bool(suggestions.question_like(text) or smart.signals(text) or need_parser.body_parts(text)[0]
                or need_parser.COLD_PROBLEM.search(text) or need_parser.WET.search(text))

def unverified(query,carried=()):
    """[(label, words as typed)]. `carried` names labels the caller enforces."""
    text=d.norm(query)
    text=PHRASES.sub(" ",text)
    typed=re.findall(r"\w+",query)
    out=[];named=set()
    for label,pattern in PROPERTIES:
        words={w for m in pattern.finditer(text) for w in m[0].split()}
        if not words:continue
        named|=words
        if label not in carried:out.append((label,[w for w in typed if d.norm(w) in words]))
    if _need(text):
        unread=_unread(text)-named
        if unread:out.append(("nerozpoznáno",[w for w in typed if d.norm(w) in unread]))
    return out

def question(query):
    parts=", ".join(label+" („"+" ".join(words)+"“)" for label,words in unverified(query))
    return "Tuto část požadavku nemůžeme ověřit: "+parts+". Nevypustili jsme ji. Upřesněte ji prosím, nebo dotaz zadejte znovu bez ní."

def hold(query,result):
    """Clarification in place of an AI fallback on an unanswered request."""
    if result.get("results") or result.get("suggestions") or result.get("clarification"):return None
    if not unverified(query):return None
    return dict(result,clarification=question(query),suggestions=[],engine="need_clarify",ai_available=False,held=True)
