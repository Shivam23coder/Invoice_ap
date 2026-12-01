import json
import re
from pathlib import Path


def norm_no(s):
    """INV-1001 / inv 1001 / INV1001 -> INV1001"""
    return re.sub(r"[^A-Z0-9]", "", s.upper()) if s else None


class Ledger:
    """Every invoice the process has seen. Only AUTO_APPROVE entries consume PO balance;
    all entries count for duplicate detection."""

    def __init__(self, path):
        self.path = Path(path)
        self.entries = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else []

    def add(self, entry):
        self.entries.append(entry)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.entries, indent=2), encoding="utf-8")

    def find_exact(self, vendor_id, n):
        return [e for e in self.entries if e["vendor_id"] == vendor_id and e["norm_no"] == n and n]

    def for_vendor(self, vendor_id):
        return [e for e in self.entries if e["vendor_id"] == vendor_id]

    def po_usage(self, po_id):
        net, qty, invs = 0.0, {}, []
        for e in self.entries:
            if e.get("po") == po_id and e["decision"] == "AUTO_APPROVE":
                net += e["net"] or 0.0
                invs.append(e["invoice_number"])
                for l in e.get("lines", []):
                    qty[l["po_line"]] = qty.get(l["po_line"], 0.0) + l["qty"]
        return {"net": net, "qty": qty, "invoices": invs}
