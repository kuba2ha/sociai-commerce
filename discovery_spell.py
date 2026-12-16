"""Conservative Czech typo recovery for the local presentation catalogue.
Never fuzzy-match numeric model codes or rewrite explicit constraints.
"""
import re
from functools import lru_cache

# Canonical query terms, including common inflections and natural-language intents.
TERMS=set("""helma helmu helmy helem prilba prilbu prilby vyklopna vyklopnou vyklopne vyklapeci preklapeci integralni otevrena otevrenou modularni bunda bundu bundy rukavice rukavicemi kalhoty termopradlo termotriko funkcni pradlo boty obuv kukla kuklu kukly nakrcnik interkom interkomy obleceni teple teplou tepla zima zimni zimnich chladu chladne chladnem zateplena zateplenou zateplene bryle brylemi dioptricke dioptrickymi velikost velikosti skladem neskladem desticky brzdove filtr olejovy retez retezova sada padaky drzak plexi baterie dily nechci krome nikoli nikoliv maximalne minimalne alespon nejvyse nejmene pocasi motorku motorce motorky""".split())
PROTECTED=set("""do od pod nad max min ne bez nechci krome nikoli nikoliv a v s z pro na za mi je se jsem chci hledam potrebuji neco co si kc czk korun tisic tisice tisicu gram gramu kilogram kg cm mm ece p j xs xl xxl xxxl""".split())

@lru_cache(maxsize=16384)
def distance(a,b):
    # Optimal string alignment: adjacent transpositions count as one edit.
    prev2=None
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        curr=[i]
        for j,y in enumerate(b,1):
            val=min(prev[j]+1,curr[j-1]+1,prev[j-1]+(x!=y))
            if i>1 and j>1 and x==b[j-2] and a[i-2]==y:
                val=min(val,prev2[j-2]+1)
            curr.append(val)
        prev2,prev=prev,curr
    return prev[-1]

# Czech and Slovak negate adjectives with a "ne" prefix: "nekožené" is the opposite of "kožené".
NEGATING_PREFIX='ne'

def keeps_polarity(word,candidate,radius):
    """A repair may never add or remove a negation (0.6.6 stabilization).

    "nekozene" is not "kozene", "promokave" is not "nepromokave", and "nkozene" is as close
    to "nekozene" as to "kozene": its polarity is unknown, so it is not repaired at all."""
    if word.startswith(NEGATING_PREFIX)!=candidate.startswith(NEGATING_PREFIX):return False
    if candidate.startswith(NEGATING_PREFIX):
        return distance(word,candidate[len(NEGATING_PREFIX):])>radius
    return distance(word,NEGATING_PREFIX+candidate)>radius

@lru_cache(maxsize=16)
def vocabulary(names,brands):
    exact_brands={w for b in brands for w in re.findall(r'[a-z]+',b) if len(w)>=3}
    brand_words={w for w in exact_brands if len(w)>=4}
    words=TERMS|exact_brands|{w for n in names for w in re.findall(r'[a-z]+',n) if len(w)>=4}
    return tuple(sorted(words)),frozenset(brand_words)

@lru_cache(maxsize=8192)
def corrected_word(word,words,brands):
    if len(word)<3 or word in PROTECTED or word in words:return word
    # Keep prefixes usable in live search. Don't guess until the input is unambiguous.
    if any(w.startswith(word) for w in words):return word
    # Three-letter typos only recover a unique known brand; avoid arbitrary short-word guesses.
    if len(word)==3:
        near=[b for b in brands if distance(word,b)==1 and keeps_polarity(word,b,1)]
        return near[0] if len(near)==1 else word
    radius=2 if len(word)>=7 else 1
    matches=[]
    for candidate in words:
        if abs(len(candidate)-len(word))>radius:continue
        d=distance(word,candidate)
        if d<=radius and keeps_polarity(word,candidate,radius):matches.append((d,0 if candidate in TERMS or candidate in brands else 1,candidate))
    if not matches:
        # A misspelled incomplete brand, e.g. scrop -> Scorpion. Only one
        # matching brand, and only a single edit to its leading characters.
        if len(word)>=4:
            near=[b for b in brands if keeps_polarity(word,b,1) and any(distance(word,b[:n])==1 for n in (len(word)-1,len(word),len(word)+1) if 3<=n<=len(b))]
            if len(near)==1:return near[0]
        return word
    matches.sort()
    best=matches[0]
    tied=[x[2] for x in matches if x[:2]==best[:2]]
    # Czech inflections of one root may tie: choose a common form only for known families.
    if len(tied)>1:
        families=(('helma','helmu','helmy','helem'),('prilba','prilbu','prilby'),('bunda','bundu','bundy'),('teple','teplou','tepla'),('vyklopna','vyklopnou','vyklopne'),('zateplena','zateplenou','zateplene'),('bryle','brylemi'),('kukla','kuklu','kukly'))
        for family in families:
            if all(w in family for w in tied):return next(w for w in family if w in tied)
        return word
    return best[2]

def correct(query,names,brands):
    return correct_prepared(query,vocabulary(tuple(sorted(set(names))),tuple(sorted(set(brands)))))

def correct_prepared(query,vocab):
    words,brand_words=vocab
    corrections=[]
    def repl(m):
        w=m[0]
        if not w.isalpha():return w
        new=corrected_word(w,words,brand_words)
        if w!=new:corrections.append({'from':w,'to':new})
        return new
    # Whole alphanumeric words only: don't mutate parts of an SKU.
    return re.sub(r'\b[a-z0-9]+\b',repl,query),corrections
