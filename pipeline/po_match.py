import re
from datetime import date
from difflib import SequenceMatcher
from .models import Check, inr


def po_net(po):
    return sum(l["qty"] * l["unit_price"] for l in po["lines"])


def _tok(s):
    return set(re.findall(r"[a-z0-9]+", s.lower()))


def text_sim(a, b):
    ta, tb = _tok(a), _tok(b)
    if not ta or not tb:
        return 0.0
    ratio = SequenceMatcher(None, a.lower(), b.lower()).ratio()
    cont = len(ta & tb) / min(len(ta), len(tb)) if min(len(ta), len(tb)) >= 2 else 0.0
    return max(ratio, 0.95 * cont)


def _allowed(po, cfg):
    return min(cfg["po_amount_tolerance_pct"] / 100 * po_net(po), cfg["po_amount_tolerance_cap"])


def _amount_score(net, remaining, allowed):
    if net is None:
        return 0.5
    if net > remaining + allowed:
        return 0.0
    if abs(net - remaining) <= allowed:
        return 1.0
    return 0.5 + 0.4 * (net / remaining)      # partial billing of a larger PO


def resolve_po(inv, pos, ledger, cfg):
    """Returns (po_id | None, [checks], resolution dict)."""
    if inv.po_reference:
        pid, po = inv.po_reference, pos.get(inv.po_reference)
        if not po:
            return None, [Check("PO_RESOLUTION", "FLAG", "REQUEST_INFO",
                                f"Invoice cites {pid}, which does not exist in the procurement system. Ask the vendor to confirm the PO number.")], {"method": "explicit", "po_id": pid}
        if inv.vendor_id and po["vendor_id"] != inv.vendor_id:
            return None, [Check("PO_RESOLUTION", "FLAG", "REVIEW",
                                f"{pid} belongs to vendor {po['vendor_id']}, not {inv.vendor_id}. Possible misquote or fraud.")], {"method": "explicit", "po_id": pid}
        if po["status"] != "open":
            return None, [Check("PO_RESOLUTION", "FLAG", "REVIEW", f"{pid} is {po['status']}; cannot be billed against.")], {"method": "explicit", "po_id": pid}
        return pid, [Check("PO_RESOLUTION", "PASS", message=f"Explicit PO reference {pid} found, open, and belongs to this vendor.")], {"method": "explicit", "po_id": pid}

    # No PO on the document: try to infer from vendor's open POs.
    cands = []
    texts = [l.description for l in inv.lines] + ([inv.reference_text] if inv.reference_text else [])
    for pid, po in pos.items():
        if po["vendor_id"] != inv.vendor_id or po["status"] != "open":
            continue
        remaining = po_net(po) - ledger.po_usage(pid)["net"]
        if remaining <= 0.5:
            continue
        a = _amount_score(inv.subtotal, remaining, _allowed(po, cfg))
        po_texts = [l["desc"] for l in po["lines"]]
        t = max((text_sim(x, y) for x in texts for y in po_texts), default=0.3)
        cands.append({"po_id": pid, "amount_score": round(a, 2), "text_score": round(t, 2),
                      "score": round(0.5 * a + 0.5 * t, 2), "remaining": remaining})
    cands.sort(key=lambda c: -c["score"])
    res = {"method": "inferred", "candidates": cands}
    if not cands:
        return None, [Check("PO_RESOLUTION", "FLAG", "REQUEST_INFO",
                            "No PO reference on the invoice and no open PO with remaining balance for this vendor. "
                            "Ask vendor/buyer for the PO (or confirm this is a non-PO spend).", res)], res
    best, second = cands[0], (cands[1] if len(cands) > 1 else None)
    ip = cfg["inferred_po"]
    unique = second is None or best["score"] - second["score"] >= ip["min_margin"]
    if best["score"] >= ip["min_score"] and unique:
        res["po_id"] = best["po_id"]
        msg = (f"No PO on invoice. Inferred {best['po_id']} (score {best['score']}): only strong match among "
               f"{len(cands)} open PO(s) by amount and description.")
        if ip["auto_approve"]:
            return best["po_id"], [Check("PO_RESOLUTION", "INFO", message=msg, evidence=res)], res
        return best["po_id"], [Check("PO_RESOLUTION", "FLAG", "REVIEW", msg + " Policy requires human confirmation of inferred POs.", res)], res
    why = ("two or more open POs fit equally well" if second and not unique else "best match is too weak")
    listing = ", ".join(f"{c['po_id']} ({c['score']})" for c in cands[:3])
    return None, [Check("PO_RESOLUTION", "FLAG", "REVIEW",
                        f"No PO on invoice and it cannot be inferred safely: {why}. Candidates: {listing}. "
                        "Buyer must pick the PO.", res)], res


def check_po_terms(inv, pid, po, ledger, cfg):
    checks = []
    if inv.currency != po["currency"]:
        checks.append(Check("CURRENCY", "FLAG", "REVIEW", f"Invoice currency {inv.currency} differs from PO currency {po['currency']}."))
    if inv.invoice_date and inv.invoice_date < date.fromisoformat(po["date"]):
        checks.append(Check("PO_DATE", "FLAG", "REVIEW", f"Invoice dated {inv.invoice_date} is before {pid} was raised ({po['date']}); possible retroactive PO."))

    # Header-level balance
    net, used = po_net(po), ledger.po_usage(pid)
    remaining, allowed = net - used["net"], _allowed(po, cfg)
    ev = {"po": pid, "po_net": net, "already_invoiced": used["net"], "prior_invoices": used["invoices"],
          "remaining_before": remaining, "invoice_net": inv.subtotal, "tolerance": allowed}
    if inv.subtotal is None:
        checks.append(Check("PO_BALANCE", "SKIP", message="No subtotal to compare."))
    else:
        over = inv.subtotal - remaining
        prior = f" ({inr(used['net'])} already invoiced on {', '.join(used['invoices'])})" if used["invoices"] else ""
        if over <= 0.5:
            after = remaining - inv.subtotal
            msg = (f"Partial billing: {inr(inv.subtotal)} of {inr(remaining)} remaining{prior}. Balance after approval: {inr(after)}."
                   if after > 0.5 else
                   f"Invoice {inr(inv.subtotal)} fully consumes the remaining PO balance{prior}; PO will be fully billed.")
            checks.append(Check("PO_BALANCE", "INFO" if after > 0.5 else "PASS", message=msg, evidence=ev))
        elif over <= allowed:
            checks.append(Check("PO_BALANCE", "INFO", message=f"Exceeds remaining PO balance by {inr(over)}, within tolerance of {inr(allowed)}.", evidence=ev))
        else:
            checks.append(Check("PO_BALANCE", "FLAG", "REVIEW",
                                f"Invoice {inr(inv.subtotal)} exceeds remaining {pid} balance of {inr(remaining)}{prior} by {inr(over)} "
                                f"(tolerance {inr(allowed)}). Buyer to amend PO or dispute.", ev))

    # Line-level
    line_map = []
    if not inv.lines:
        checks.append(Check("PO_LINES", "SKIP", message="No line items parsed; only header-level matching performed."))
        return checks, line_map
    probs, running = [], dict(used["qty"])
    for i, il in enumerate(inv.lines):
        scored = [(text_sim(il.description, pl["desc"]), j) for j, pl in enumerate(po["lines"])]
        s, j = max(scored)
        if s < 0.6:
            probs.append(f"'{il.description}' is not on {pid}")
            continue
        pl = po["lines"][j]
        var = (il.unit_price - pl["unit_price"]) / pl["unit_price"] * 100
        if var > cfg["unit_price_tolerance_pct"]:
            probs.append(f"'{il.description}' unit price {il.unit_price:,.2f} vs PO {pl['unit_price']:,.2f} ({var:+.1f}%, tolerance {cfg['unit_price_tolerance_pct']}%)")
        left = pl["qty"] - running.get(j, 0.0)
        if il.qty > left + 1e-9:
            probs.append(f"'{il.description}' qty {il.qty:g} exceeds remaining ordered qty {left:g} (ordered {pl['qty']:g})")
        running[j] = running.get(j, 0.0) + il.qty
        line_map.append({"invoice_line": i, "po_line": j, "qty": il.qty})
    if probs:
        checks.append(Check("PO_LINES", "FLAG", "REVIEW", "Line-level mismatch: " + "; ".join(probs) + ".", {"problems": probs}))
    else:
        checks.append(Check("PO_LINES", "PASS", message=f"{len(line_map)} line(s) match PO items; unit prices within tolerance; quantities within what is still unbilled."))
    return checks, line_map
