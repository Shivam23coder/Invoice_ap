from __future__ import annotations
import time
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Optional


@dataclass
class LineItem:
    description: str
    qty: float
    unit_price: float
    amount: float


@dataclass
class Invoice:
    source_file: str
    vendor_id: Optional[str] = None
    vendor_name: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[date] = None
    po_reference: Optional[str] = None      # only set if the document literally cites a PO
    reference_text: Optional[str] = None    # free-text "Your Ref" / subject line
    currency: str = "INR"
    subtotal: Optional[float] = None
    tax: Optional[float] = None
    total: Optional[float] = None
    lines: list = field(default_factory=list)
    tax_embedded: bool = False
    derived: list = field(default_factory=list)   # fields computed rather than read
    conf: dict = field(default_factory=dict)      # per-field extraction confidence
    sources: dict = field(default_factory=dict)   # field -> 'llm' | 'llm_vision' (absent = regex)
    notes: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "vendor_id": self.vendor_id, "vendor_name": self.vendor_name,
            "invoice_number": self.invoice_number,
            "invoice_date": self.invoice_date.isoformat() if self.invoice_date else None,
            "po_reference": self.po_reference, "reference_text": self.reference_text,
            "currency": self.currency, "subtotal": self.subtotal, "tax": self.tax,
            "total": self.total, "tax_embedded": self.tax_embedded,
            "derived_fields": self.derived, "confidence": self.conf, "sources": self.sources, "notes": self.notes,
            "lines": [vars(l) for l in self.lines],
        }


@dataclass
class Check:
    """One validation result. status: PASS | INFO | FLAG | SKIP.
    A FLAG carries the route it pushes the invoice toward: REJECT | REQUEST_INFO | REVIEW."""
    id: str
    status: str
    route: str = ""
    message: str = ""
    evidence: dict = field(default_factory=dict)


class Trace:
    def __init__(self):
        self.steps: list[dict[str, Any]] = []
        self._t = time.perf_counter()

    def step(self, name: str, summary: str, detail: Any = None):
        now = time.perf_counter()
        self.steps.append({"step": name, "summary": summary, "detail": detail,
                           "ms": round((now - self._t) * 1000, 1)})
        self._t = now


def inr(x: float) -> str:
    return f"INR {x:,.2f}"
