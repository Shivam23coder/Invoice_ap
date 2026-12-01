import re
from datetime import datetime
from difflib import SequenceMatcher
from .models import Invoice, LineItem

S = r"[ \t]*"
NUM = r"[A-Za-z0-9][A-Za-z0-9\-/_.]{2,24}"
AMT = r"(?:INR|Rs\.?|\u20b9)?[ \t]*[\d,]+(?:\.\d{1,2})?"
DATE = r"\d{1,4}[\-/\.]\d{1,2}[\-/\.]\d{2,4}|\d{1,2}[ \-][A-Za-z]{3,9}[ \-,]+\d{4}"

LABELS = {
    "invoice_number": [rf"invoice{S}(?:no\.?|number|#)", rf"inv{S}(?:no\.?|#)", rf"bill{S}(?:no\.?|number)", rf"document{S}(?:no\.?|number)"],
    "invoice_date": [rf"invoice{S}date", rf"date{S}of{S}issue", rf"bill{S}date", r"date"],
    "reference": [rf"your{S}ref(?:erence)?", r"reference", r"ref", r"subject", r"narration"],
    "subtotal": [rf"sub{S}-?{S}total", rf"taxable{S}(?:value|amount)", rf"net{S}amount"],
    "total": [rf"grand{S}total", rf"total{S}(?:payable|due|amount)?(?:{S}\([^)\n]*\))?", rf"amount{S}(?:due|payable)", rf"balance{S}due"],
}
DATE_FORMATS = ["%d-%b-%Y", "%d %b %Y", "%d %B %Y", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d"]
TAX_LINE = re.compile(r"^[ \t]*(?![^\n]*\binvoice\b)(?:IGST|CGST|SGST|GST|VAT|TAX)\b(?P<mid>.*?)(?P<amt>[\d,]+(?:\.\d{1,2})?)[ \t]*$", re.I | re.M)
LINE_ITEM = re.compile(r"^(?P<desc>[A-Za-z].*?)[ \t]+(?P<qty>\d+(?:\.\d+)?)[ \t]+(?P<price>[\d,]+\.\d{2})[ \t]+(?P<amt>[\d,]+\.\d{2})[ \t]*$", re.M)
PO_REF = re.compile(r"\b(?:P\.?O\.?|purchase[ \t]+order)[\s\-#:]*(?:no\.?|number)?[\s\-#:]*(\d{3,})\b", re.I)


def _labeled(text, key, value_re):
    for lab in LABELS[key]:
        m = re.search(rf"^{S}(?P<lab>{lab}){S}[:#\-]?{S}(?P<v>{value_re}){S}$", text, re.I | re.M)
        if m:
            return m.group("v").strip(), m.group("lab")
    return None, ""


def _amt(s):
    return float(re.sub(r"[^\d.]", "", s))


def _date(s):
    s = re.sub(r"\s+", " ", s.strip().replace(",", ""))
    for f in DATE_FORMATS:
        try:
            return datetime.strptime(s, f).date(), f
        except ValueError:
            pass
    return None, None


def identify_vendor(text, vendors):
    low = text.lower()
    for vid, v in vendors.items():
        if v.get("gstin") and v["gstin"].lower() in low:
            return vid, v["name"], 1.0
    for vid, v in vendors.items():
        for n in [v["name"], *v.get("aliases", [])]:
            if n.lower() in low:
                return vid, v["name"], 0.9
    first = next((l.strip() for l in text.splitlines() if l.strip()), None)
    if first:
        for vid, v in vendors.items():
            if SequenceMatcher(None, first.lower(), v["name"].lower()).ratio() >= 0.8:
                return vid, v["name"], 0.7
    return None, first, 0.3


def extract(text, vendors, source_file="") -> Invoice:
    inv = Invoice(source_file=source_file)
    inv.vendor_id, inv.vendor_name, inv.conf["vendor"] = identify_vendor(text, vendors)

    v, _ = _labeled(text, "invoice_number", NUM)
    if v:
        inv.invoice_number, inv.conf["invoice_number"] = v, 0.95

    v, _ = _labeled(text, "invoice_date", DATE)
    if v:
        d, fmt = _date(v)
        if d:
            inv.invoice_date = d
            ambiguous = fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y") and d.day <= 12
            inv.conf["invoice_date"] = 0.85 if ambiguous else 0.95
            if ambiguous:
                inv.notes.append(f"Date '{v}' read as day-first (DD/MM); could be misread if sender uses MM/DD.")

    m = PO_REF.search(text)
    if m:
        inv.po_reference = f"PO-{m.group(1)}"
        inv.conf["po_reference"] = 0.9

    v, _ = _labeled(text, "reference", r".+?")
    if v and not PO_REF.search(v):
        inv.reference_text = v

    v, _ = _labeled(text, "subtotal", AMT)
    if v:
        inv.subtotal, inv.conf["subtotal"] = _amt(v), 0.95

    v, lab = _labeled(text, "total", AMT)
    if v:
        inv.total, inv.conf["total"] = _amt(v), 0.95
        inv.tax_embedded = "incl" in lab.lower()

    taxes = [_amt(t.group("amt")) for t in TAX_LINE.finditer(text)]
    if taxes:
        inv.tax, inv.conf["tax"] = round(sum(taxes), 2), 0.9

    if re.search(r"\bUSD\b|\$", text):
        inv.currency = "USD"

    for m in LINE_ITEM.finditer(text):
        d = m.group("desc").strip()
        if re.match(r"(sub\s*-?total|total|grand|gst|igst|cgst|sgst|tax|amount|balance)", d, re.I):
            continue
        inv.lines.append(LineItem(d, float(m.group("qty")), _amt(m.group("price")), _amt(m.group("amt"))))
    return inv


def derive(inv: Invoice, vendors, tol=1.0):
    """Fill gaps using arithmetic and the vendor's known tax rate; record what was derived."""
    rate = vendors.get(inv.vendor_id, {}).get("tax_rate")
    if inv.total is None:
        return
    if inv.subtotal is None and inv.tax is not None:
        inv.subtotal, inv.conf["subtotal"] = round(inv.total - inv.tax, 2), 0.9
        inv.derived.append("subtotal")
    elif inv.subtotal is None and rate is not None:
        inv.subtotal = round(inv.total / (1 + rate), 2)
        inv.tax = round(inv.total - inv.subtotal, 2)
        inv.conf["subtotal"] = inv.conf["tax"] = 0.8
        inv.derived += ["subtotal", "tax"]
        why = "total states GST is included" if inv.tax_embedded else "no tax line found; assumed included"
        inv.notes.append(f"Tax not shown separately ({why}); split using vendor rate {rate:.0%}.")
    elif inv.tax is None and inv.subtotal is not None:
        inv.tax = round(inv.total - inv.subtotal, 2)
        inv.derived.append("tax")
