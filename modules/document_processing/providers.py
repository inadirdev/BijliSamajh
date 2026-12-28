"""Provider recognition and field aliases shared by native and scanned statements."""
import re
import unicodedata

NAMES = {"lesco":"LESCO", "mepco":"MEPCO", "iesco":"IESCO", "fesco":"FESCO",
         "k_electric":"K-Electric"}
CITIES = {"lesco":"lahore","mepco":"multan","iesco":"islamabad","fesco":"faisalabad"}


def clean(text):
    text = unicodedata.normalize("NFKC", text).translate(str.maketrans("–—‑", "---"))
    return re.sub(r"[^\S\n]+", " ", text)


def detect(text):
    text = clean(text).lower()
    matches = set()
    for key, city in CITIES.items():
        short = r"[\s.]*".join(key[:-1]) + r"[\s.]*[o0]"
        if re.search(rf"\b(?:{short}|{city}\s+electric(?:ity)?\s+(?:supply|power)\s+(?:company|co)\b)\b", text):
            matches.add(key)
    if re.search(r"\b(?:k\s*[- ]?\s*electric|kesc|karachi electric supply company|ke\.com\.pk|ke live)\b",text):
        matches.add("k_electric")
    return next(iter(matches)) if len(matches)==1 else None


def is_solar(text):
    return bool(re.search(r"\b(?:net[\s-]*(?:meter(?:ing)?|billing)|export(?:ed)?\s*(?:units|\(?kwh)|solar generation)\b",text,re.I))


COMMON = {
    "Billing month":r"bill\s*month|billing\s*month|month of billing",
    "Reading date":r"date of (?:meter )?reading|meter read date",
    "Previous reading":r"prev(?:ious)?\.? (?:meter )?rdg\.?|prev\.? read",
    "Current reading":r"(?:curr(?:ent)?|pres(?:ent)?)\.? (?:meter )?rdg\.?|present read",
    "Units consumed":r"billed units|units billed|consumed units|kwh consumed|consumption \(kwh\)",
    "Electricity charges":r"cost of electricity|variable charges",
    "Fuel price adjustment":r"fuel (?:cost|charges?) adj(?:ustment)?\.?|f\.?c\.?a\.?|total fpa",
    "Quarterly adjustment":r"qtr\.? tariff adj(?:ustment)?\.?|quarterly tariff adjustment",
    "Payable within due date":r"(?:amount )?payable (?:within|before|by|upto|up to) (?:the )?due date",
}
KE = {
    "Payable within due date":r"amount due(?: within due date)?|amount payable by due date|pay by due date",
    "Billing month":r"bill for(?: the month of)?",
    "Units consumed":r"units used|total consumption \(kwh\)",
    "Electricity charges":r"electricity consumption charges",
    "Total taxes":r"taxes (?:and|&) duties",
}
DISCO = {
    "FC surcharge":r"f\.?c\.? sur(?:charge|\.?)",
    "Electricity duty":r"elect\.? duty",
    "Bill adjustment":r"bill adjustment|bill adj\.",
    "Payable within due date":r"payable w/?in due date|within due date",
}


def canonical(text, provider):
    text = clean(text)
    if not provider:
        return text
    for aliases in (COMMON, KE if provider=="k_electric" else DISCO):
        for label, pattern in aliases.items():
            text = re.sub(rf"(?im)^ *({pattern})(?= *[:#=]|\s|$)",label,text)
    text = re.sub(r"(?im)^ *tariff +(?=[A-Z]-?\d)", "Tariff: ", text)
    return re.sub(r"(?im)^(Payable within due date|Amount payable|Amount due) *[:=]? *\(?(?:rs\.?|pkr)\)? *",r"\1: ",text)


def layout_text(words):
    """Rebuild nearby label/value pairs when PDF order separates columns."""
    rows = []
    for x,y,r,b,word in sorted(words,key=lambda w:(w[1],w[0])):
        if not word.strip():
            continue
        if not rows or y-rows[-1][0] > .55*(b-y):
            rows.append((y,[]))
        rows[-1][1].append((x,r,b-y,word.strip(" |")))
    for _,row in rows:
        parts = []
        end = None
        for x,r,h,word in sorted(row):
            if end is not None and x-end > 6*h:
                yield " ".join(parts)
                parts = []
            parts.append(word)
            end = r
        yield " ".join(parts)


def reconcile(bill,evidence,candidate,details):
    for key, detail in details.items():
        value = candidate.get(key)
        if value is None or evidence.get(key,{}).get("confidence")=="uncertain":
            continue
        if bill.get(key) is None:
            bill[key] = value
            evidence[key] = dict(detail,confidence="medium",reason="Matched a label in the reconstructed row.")
        elif value != bill[key] and key != "tariff_label":
            bill[key] = None
            evidence[key] = dict(confidence="uncertain",reason="Different values found. Check the original.")
    for key,value in candidate.get("charges",{}).items():
        if key not in bill.get("charge_conflicts",[]):
            charges = bill.setdefault("charges",{})
            if key in charges and float(charges[key]) != float(value):
                charges.pop(key)
                bill.setdefault("charge_conflicts",[]).append(key)
            else:
                charges[key] = value


def payable_cells(words):
    """Find a numeric cell aligned under an explicit current-payment heading."""
    rows = []
    for word in sorted(words,key=lambda w:(w[1],w[0])):
        x,y,r,b,token = word
        if not rows or y-rows[-1][0] > .6*(b-y):
            rows.append((y,[]))
        rows[-1][1].append(word)
    for index,(top,row) in enumerate(rows[:-1]):
        row.sort()
        for start in range(len(row)):
            for n in (5,4,3,2):
                cells = row[start:start+n]
                if len(cells)!=n:
                    continue
                heading = " ".join(w[4].strip(" :|").lower() for w in cells)
                if not re.fullmatch(r"(?:amount )?payable (?:within|before|by) due date|amount due|net payable",heading):
                    continue
                if any(w[4].lower() in ("after","late") for w in row[start+n:start+n+1]):
                    continue
                left,right = cells[0][0],cells[-1][2]
                h = max(w[3]-w[1] for w in cells)
                below,values = rows[index+1]
                if below-top > 4*h:
                    continue
                tokens = [w[4] for w in sorted(values) if left-h < (w[0]+w[2])/2 < right+h]
                raw = " ".join(tokens).strip()
                m = re.fullmatch(r"(?:rs\.? *|pkr *)?(\d{1,9}|\d{1,3}(?:,\d{3})+)(\.\d{1,2})?",raw,re.I)
                if m:
                    yield float((m[1]+(m[2] or "")).replace(",",""))
