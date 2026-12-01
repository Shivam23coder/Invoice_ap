def to_markdown(r) -> str:
    inv = r["invoice"]
    L = [f"# Decision: {r['decision']}", "",
         f"**File:** {r['file']}  |  **Vendor:** {inv['vendor_name']}  |  **Invoice:** {inv['invoice_number']}  |  "
         f"**Total:** {inv['total']}  |  **PO:** {r['po'] or 'none'}", "",
         f"**Next action:** {r['action']}", ""]
    if r["reasons"]:
        L += ["## Why"] + [f"- [{x['check']}] {x['message']}" for x in r["reasons"]] + [""]
    if r["also_flagged"]:
        L += ["## Also flagged"] + [f"- [{x['check']}] {x['message']}" for x in r["also_flagged"]] + [""]
    if r["conditions_notes"]:
        L += ["## Notes / conditions"] + [f"- [{x['check']}] {x['message']}" for x in r["conditions_notes"]] + [""]
    L += ["## Checks", "| Check | Status | Detail |", "|---|---|---|"]
    L += [f"| {c['id']} | {c['status']}{' > ' + c['route'] if c['route'] else ''} | {c['message']} |" for c in r["checks"]]
    L += ["", "## Pipeline trace"] + [f"{i}. **{s['step']}** ({s['ms']} ms): {s['summary']}" for i, s in enumerate(r["trace"], 1)]
    return "\n".join(L) + "\n"


def to_console(r, verbose=True) -> str:
    inv = r["invoice"]
    L = [f"=== {r['file']} -> {r['decision']} ===",
         f"vendor={inv['vendor_name']} | invoice={inv['invoice_number']} | date={inv['invoice_date']} | total={inv['total']} | po={r['po'] or 'none'}"]
    if verbose:
        L += ["-- trace --"] + [f"  {s['step']}: {s['summary']}" for s in r["trace"]]
    for title, key in (("why", "reasons"), ("also flagged", "also_flagged"), ("notes", "conditions_notes")):
        if r[key]:
            L.append(f"-- {title} --")
            L += [f"  [{x['check']}] {x['message']}" for x in r[key]]
    L.append(f"-> {r['action']}")
    return "\n".join(L)
