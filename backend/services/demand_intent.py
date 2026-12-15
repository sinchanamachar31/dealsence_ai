"""Pure demand rules. Nothing here updates the legacy intent column or any AI ranking."""
import re
import unicodedata
from collections import Counter

from backend.services.demand_scoring import score_comment_text
from backend.services.instagram_ai_bridge import prepare_enriched_product
from backend.services.saved_matches import context_for

VERSION = "rules-1"
TAXONOMY = "interest-1"
MINIMUM = 3
THRESHOLD = .65
STRENGTH = {"purchase":1, "interest":.7, "price":.55, "recommendation":.5,
            "positive_experience":.35}
FAMILIES = {
    "nutrition": ("food","nutrition","oats","protein","protein snack","healthy eating","healthy snack",
                  "breakfast","ಆಹಾರ","ಓಟ್ಸ್","ಪ್ರೋಟೀನ್"),
    "skincare": ("beauty","skincare","skin care","serum","vitamin c","moisturizer","sunscreen","ಸೀರಮ್"),
    "fitness": ("fitness","workout","resistance bands","gym"),
    "technology": ("tech","electronics","laptop","headphones","gadgets"),
    "home": ("home decor","sustainable home","furniture","decor"),
}
STOP = set("the a for of and with vitamin healthy clean care home natural good this product new brand".split())


def normalize(value):
    return " ".join(re.sub(r"[^a-z0-9\u0c80-\u0cff]+"," ",
        unicodedata.normalize("NFKC",value).casefold().replace("’","'").replace("'","")).split())


def contains(text, term):
    return bool(term and " "+term+" " in " "+text+" ")


def vocabulary(brief):
    _,nlp = prepare_enriched_product(context_for(brief))
    name = normalize(brief["product_name"])
    category = normalize(brief["category"])
    terms = {normalize(x) for x in [*nlp["extracted_keywords"],*(brief["product_keywords"] or [])]}
    known = {term for values in FAMILIES.values() for term in values}
    # A distinctive leading token is a product-name proxy, never a verified registered brand.
    first = name.split()[0] if name else ""
    brand = first if len(first)>=4 and first not in STOP|known and not contains(category,first) else ""
    families = [key for key,values in FAMILIES.items() if any(contains(category,t) for t in values)]
    if not families:
        families = [key for key,values in FAMILIES.items() if any(contains(name,t) for t in values)]
    aliases = {x for key in families for x in FAMILIES[key]}
    safe = {t for t in terms if len(t)>3 and t not in STOP and (t in aliases or contains(category,t))}
    return dict(name=name, brand=brand, category=brief["category"],terms=sorted(aliases|safe|{category}),
                families=families)


def classify(raw, vocab):
    text = normalize(raw)
    kn = bool(re.search(r"[\u0c80-\u0cff]",text))
    lang = ("mixed" if re.search("[a-z]",text) else "kn") if kn else ("en" if re.search("[a-z]",text) else "unknown")
    def has(*terms):
        return any(contains(text,t) for t in terms)
    mention = next((x for x in (vocab["name"],vocab["brand"]) if contains(text,x)),None)
    relevance = "product" if mention else "category" if has(*vocab["terms"]) else "none"
    legacy = score_comment_text(text)[0]
    labels = []
    reason = None
    if re.search(r"https?://|www\.|follow for follow|dm me|free followers|earn money|click here",raw.casefold()):
        labels = ["spam"]
    elif len(raw)>1500 or not text:
        reason = "Unsupported or missing text"
    elif has("not","never","no","dont","wont","cant","cannot","didnt","isnt","ಬೇಡ","ಇಲ್ಲ","beda"):
        reason = "Negation changes meaning"
    elif relevance!="none" and any(key not in vocab["families"] and has(*values)
                                   for key,values in FAMILIES.items()):
        reason = "Competing product context"
    else:
        if (legacy=="purchase_intent" and re.search(
                r"\b(where (can i |to |do i )?(buy|get|order|purchase)|how (can i |to |do i )(buy|order|purchase)|"
                r"(i|we) (will|want to|would like to|need to) (buy|order|purchase)|ready to buy|buy now)\b",text)
                or has("ಎಲ್ಲಿ ಖರೀದಿಸಬಹುದು","ಎಲ್ಲಿ ಸಿಗುತ್ತದೆ","elli sigutte")):
            labels.append("purchase")
        if has("price","how much","cost","affordable","ಬೆಲೆ","ಎಷ್ಟು","bele","eshtu"):
            labels.append("price")
        if has("recommend","suggest","recommendation","ಶಿಫಾರಸು") and has("can","could","please","which","any","ಶಿಫಾರಸು"):
            labels.append("recommendation")
        if has("i want to try","i want this","interested in","i need this","would love to try","ಪ್ರಯತ್ನಿಸಲು","beku"):
            labels.append("interest")
        if has("irritated","caused a rash","tastes awful","made me sick","broke me out"):
            labels.append("negative_experience")
        if has("works for me","liked using","love using","tastes great","using this and like it","worked for me"):
            labels.append("positive_experience")
        if "negative_experience" in labels and len(labels)>1:
            reason = "Conflicting experience and intent"
        if not labels and has("nice","great video","good video","wow","love it","ಚೆನ್ನಾಗಿದೆ"):
            labels=["general"]
        if not labels:
            reason = "No supported intent pattern"
    if reason:
        labels=["uncertain"]
    intent=labels[0]
    confidence = .25 if reason else .95 if intent in ("purchase","spam") else .8
    return dict(intent=intent,secondary=labels[1:],category=vocab["category"],relevance=relevance,
                mention=mention,sentiment={"negative_experience":"negative","positive_experience":"positive"}.get(intent),
                language=lang,confidence=confidence,uncertainty=reason,method=VERSION+":"+intent)


def aggregate(rows):
    included=[r for r in rows if r["included"]]
    relevant=[r for r in included if r["relevance"]!="none" and r["intent"]!="general"]
    n=len(included)
    coverage=n/len(rows) if rows else 0
    support=min(1,len(relevant)/10)
    def weight(r):
        return r["confidence"]*r["quality"]*(1 if r["relevance"]=="product" else .7)
    total=sum(STRENGTH.get(r["intent"],0)*weight(r) for r in relevant)
    confidence=support*coverage*sum(weight(r) for r in relevant)/max(1,len(relevant))
    return dict(eligible=n,relevant=len(relevant),counts=dict(Counter(r["intent"] for r in relevant)),
                secondary_counts=dict(Counter(x for r in relevant for x in r["secondary"])),
                indicator=round(100*support*coverage*total/n,2) if len(relevant)>=MINIMUM else None,
                confidence=round(confidence,4),coverage=round(coverage,4),uncertainty=round(1-confidence,4),
                metrics=dict(scanned=len(rows),uncertain=sum(r["intent"]=="uncertain" for r in rows),
                             spam=sum(r["intent"]=="spam" for r in rows),
                             duplicates=sum(r["included"]==0 and r["intent"] not in ("uncertain","spam") for r in rows),
                             product=sum(r["relevance"]=="product" for r in relevant),
                             category=sum(r["relevance"]=="category" for r in relevant),
                             confidence_bands=dict(Counter("high" if r["confidence"]>=.9 else "moderate"
                                 if r["confidence"]>=THRESHOLD else "low" for r in rows))),
                window_start=min((r["observed_at"] for r in rows),default=None),
                window_end=max((r["observed_at"] for r in rows),default=None))
