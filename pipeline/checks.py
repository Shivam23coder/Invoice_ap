from datetime import timedelta
from difflib import SequenceMatcher
import re
from .models import Check, inr
from .ledger import norm_no


def check_document(ing, vision_used=False):
    if not ing["has_text_layer"]:
        if vision_used:
            return Check("DOCUMENT_READABLE", "FLAG", "REVIEW",
                         "Scanned image with no text layer; fields were read by LLM vision and cannot be verified "
                         "against document text. A person must confirm them.", {"chars": ing["chars"], "pages": ing["pages"]})
        return Check("DOCUMENT_READABLE", "FLAG", "REVIEW",
                     "No machine-readable text (scanned image) and no LLM/OCR available. A person must key this "
                     "invoice or request a digital copy.", {"chars": ing["chars"], "pages": ing["pages"]})
    return Check("DOCUMENT_READABLE", "PASS", message=f"{ing['chars']} characters of text on {ing['pages']} page(s).")


def check_required(inv):
    req = [("vendor", inv.vendor_name), ("invoice number", inv.invoice_number),
           ("invoice date", inv.invoice_date), ("total amount", inv.total)]
    missing = [n for n, v in req if v is None]
    if missing:
        return Check("REQUIRED_FIELDS", "FLAG", "REQUEST_INFO",
                     f"Missing critical field(s): {', '.join(missing)}. Cannot be processed until the vendor re-sends.",
                     {"missing": missing})
    return Check("REQUIRED_FIELDS", "PASS", message="Vendor, invoice number, date and total all present.")


def check_confidence(inv, cfg):
    crit = ["vendor", "invoice_number", "invoice_date", "total"]
    low = {k: v for k, v in inv.conf.items() if k in crit and v < cfg["min_field_confidence"]}
    if low:
        return Check("EXTRACTION_CONFIDENCE", "FLAG", "REVIEW",
                     f"Low extraction confidence on: {', '.join(f'{k} ({v:.2f})' for k, v in low.items())}.", {"low": low})
    return Check("EXTRACTION_CONFIDENCE", "PASS", message="All critical fields extracted with adequate confidence.")


def check_vendor(inv, vendors):
    v = vendors.get(inv.vendor_id)
    if not v:
        return Check("VENDOR", "FLAG", "REVIEW", f"Vendor '{inv.vendor_name}' not found in vendor master.")
    if v["status"] == "blocked":
        return Check("VENDOR", "FLAG", "REJECT", f"{v['name']} is blocked in the vendor master. Do not pay.", {"vendor_id": inv.vendor_id})
    if v["status"] != "approved":
        return Check("VENDOR", "FLAG", "REVIEW", f"{v['name']} has status '{v['status']}', not approved.")
    return Check("VENDOR", "PASS", message=f"{v['name']} ({inv.vendor_id}) is an approved vendor.")


def check_arithmetic(inv, cfg):
    tol, probs = cfg["amount_rounding_tolerance"], []
    if inv.lines and inv.subtotal is not None:
        s = sum(l.amount for l in inv.lines)
        if abs(s - inv.subtotal) > tol:
            probs.append(f"line items sum to {inr(s)} but subtotal is {inr(inv.subtotal)}")
    for l in inv.lines:
        if abs(l.qty * l.unit_price - l.amount) > tol:
            probs.append(f"'{l.description}': {l.qty:g} x {l.unit_price:,.2f} != {l.amount:,.2f}")
    if None not in (inv.subtotal, inv.tax, inv.total) and abs(inv.subtotal + inv.tax - inv.total) > tol:
        probs.append(f"subtotal + tax = {inr(inv.subtotal + inv.tax)} but total is {inr(inv.total)}")
    if probs:
        return Check("ARITHMETIC", "FLAG", "REVIEW", "Numbers do not add up: " + "; ".join(probs) + ".", {"problems": probs})
    return Check("ARITHMETIC", "PASS", message="Line items, subtotal, tax and total reconcile.")


def check_tax_rate(inv, vendors, cfg):
    rate = vendors.get(inv.vendor_id, {}).get("tax_rate")
    if "tax" in inv.derived or rate is None or not inv.subtotal or inv.tax is None:
        return Check("TAX_RATE", "SKIP", message="Tax was derived from the vendor rate or cannot be checked.")
    implied = inv.tax / inv.subtotal
    if abs(implied - rate) > cfg["tax_rate_tolerance"]:
        return Check("TAX_RATE", "FLAG", "REVIEW",
                     f"Implied tax rate {implied:.1%} differs from vendor's registered rate {rate:.0%}.")
    return Check("TAX_RATE", "PASS", message=f"Tax rate {implied:.1%} matches vendor rate.")


def check_dates(inv, cfg, as_of):
    if not inv.invoice_date:
        return Check("DATE_SANITY", "SKIP", message="No invoice date.")
    if inv.invoice_date > as_of:
        return Check("DATE_SANITY", "FLAG", "REVIEW", f"Invoice dated {inv.invoice_date}, which is in the future.")
    if inv.invoice_date < as_of - timedelta(days=cfg["max_invoice_age_days"]):
        return Check("DATE_SANITY", "FLAG", "REVIEW", f"Invoice is older than {cfg['max_invoice_age_days']} days (stale).")
    return Check("DATE_SANITY", "PASS", message="Invoice date is plausible.")


def check_duplicates(inv, ledger, cfg):
    if not inv.vendor_id or not inv.invoice_number:
        return Check("DUPLICATE", "SKIP", message="Needs vendor and invoice number.")
    n = norm_no(inv.invoice_number)
    exact = ledger.find_exact(inv.vendor_id, n)
    if exact:
        e = exact[0]
        return Check("DUPLICATE", "FLAG", "REJECT",
                     f"Same vendor and invoice number as {e['invoice_number']} already processed on {e['processed_on']} "
                     f"(decision: {e['decision']}). Case/spacing/punctuation ignored. Not payable twice.",
                     {"matches": [e["invoice_number"] for e in exact]})
    nd, near = cfg["near_duplicate"], []
    digits = re.sub(r"\D", "", n)
    for e in ledger.for_vendor(inv.vendor_id):
        if not (e["total"] and inv.total) or abs(e["total"] - inv.total) / e["total"] * 100 > nd["amount_pct"]:
            continue
        reasons = []
        edig = re.sub(r"\D", "", e["norm_no"] or "")
        if len(digits) >= nd["min_digits"] and digits == edig:
            reasons.append("same digits in invoice number")
        if inv.po_reference and e.get("po") == inv.po_reference and e.get("invoice_date") and inv.invoice_date \
                and abs((inv.invoice_date - __import__("datetime").date.fromisoformat(e["invoice_date"])).days) <= nd["same_po_days"]:
            reasons.append(f"same PO and amount within {nd['same_po_days']} days")
        if reasons:
            near.append({"invoice": e["invoice_number"], "reasons": reasons})
    if near:
        return Check("DUPLICATE", "FLAG", "REVIEW",
                     "Suspected duplicate/resubmission of " + ", ".join(f"{x['invoice']} ({'; '.join(x['reasons'])})" for x in near)
                     + ". Same vendor, same amount, different invoice number.", {"near": near})
    return Check("DUPLICATE", "PASS", message="No exact or near-duplicate in processed history.")


def check_limit(inv, cfg):
    if inv.total is not None and inv.total > cfg["auto_approval_limit"]:
        return Check("AUTH_LIMIT", "FLAG", "REVIEW",
                     f"Total {inr(inv.total)} exceeds auto-approval limit {inr(cfg['auto_approval_limit'])}; needs a human approver.")
    return Check("AUTH_LIMIT", "PASS", message="Within auto-approval limit.")
