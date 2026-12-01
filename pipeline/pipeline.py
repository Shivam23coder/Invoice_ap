import json
from datetime import date
from pathlib import Path
from .models import Trace, Invoice, Check
from .ingest import ingest
from .extract import extract, derive
from .ledger import Ledger, norm_no
from . import checks as C
from .llm_extract import LLMExtractor, needs_llm, merge
from .po_match import resolve_po, check_po_terms
from .decide import decide


class Processor:
    def __init__(self, data_dir, ledger_path, as_of=None, llm="auto"):
        """llm: 'auto' (use the Groq API if GROQ_API_KEY is set), False (regex only), or any object with .extract()."""
        d = Path(data_dir)
        load = lambda n: json.loads((d / n).read_text(encoding="utf-8"))
        self.cfg, self.vendors, self.pos = load("config.json"), load("vendors.json"), load("purchase_orders.json")
        self.ledger = Ledger(ledger_path)
        self.as_of = as_of or date.today()
        if llm == "auto":
            self.llm, self.llm_status = LLMExtractor.from_env(self.cfg["llm"])
        elif llm:
            self.llm, self.llm_status = llm, "on (custom extractor)"
        else:
            self.llm, self.llm_status = None, "off (regex only)"

    def _call_llm(self, text, pdf_path):
        try:
            return self.llm.extract(text=text, pdf_path=pdf_path), None
        except Exception as e:   # never let the fallback crash the pipeline
            return None, f"{type(e).__name__}: {e}"

    def process(self, pdf_path, commit=True) -> dict:
        t, checks, pdf_path = Trace(), [], Path(pdf_path)

        ing = ingest(pdf_path, self.cfg)
        has_text = ing["has_text_layer"]
        t.step("1. ingest", f"{ing['pages']} page(s), {ing['chars']} chars, text layer: {'yes' if has_text else 'NO'}")

        vision = None   # LLM reading of a scan (no text layer)
        if not has_text and self.llm:
            vision, err = self._call_llm(None, pdf_path)
            t.step("2. LLM vision extract", "read the scanned PDF with the LLM" if vision else f"failed ({err})")
        checks.append(C.check_document(ing, vision_used=vision is not None))

        po_id, resolution, line_map = None, {}, []
        if not has_text and vision is None:
            inv = Invoice(source_file=pdf_path.name)
            t.step("2. extract", "skipped - nothing to read")
            t.step("3. validate", "skipped - document unreadable; routing to a person")
        else:
            inv = Invoice(source_file=pdf_path.name)
            if has_text:
                inv = extract(ing["text"], self.vendors, pdf_path.name)
                t.step("2a. regex extract", f"vendor={inv.vendor_name!r} no={inv.invoice_number!r} date={inv.invoice_date} "
                                            f"po={inv.po_reference!r} lines={len(inv.lines)} total={inv.total}", {"confidence": inv.conf})
                reasons = needs_llm(inv, self.cfg)
                data = None
                if not reasons:
                    t.step("2b. completeness check", "complete - LLM not needed")
                elif not self.llm:
                    t.step("2b. completeness check", f"incomplete ({'; '.join(reasons)}); LLM unavailable ({self.llm_status})")
                else:
                    data, err = self._call_llm(ing["text"], None)
                    if data is None:
                        t.step("2b. LLM fallback", f"incomplete ({'; '.join(reasons)}); LLM call failed ({err}); continuing with regex only")
                        checks.append(Check("LLM_FALLBACK", "INFO", message=f"LLM fallback failed ({err}); regex result used."))
                text_for_grounding = ing["text"]
            else:
                reasons, data, text_for_grounding = ["scanned document"], vision, None

            if data is not None:
                applied, conflicts, dropped = merge(inv, data, text_for_grounding, self.cfg, self.vendors)
                t.step("2b. LLM fallback", f"triggered by: {'; '.join(reasons)} | filled: {', '.join(applied) or 'nothing'}"
                                           f"{' | discarded (not in document): ' + '; '.join(dropped) if dropped else ''}"
                                           f"{' | CONFLICTS: ' + '; '.join(conflicts) if conflicts else ''}",
                       {"llm_output": data, "applied": applied, "dropped": dropped, "conflicts": conflicts})
                if applied:
                    how = "verified against the document text" if text_for_grounding is not None else "NOT verifiable (read from image)"
                    checks.append(Check("LLM_ASSISTED", "INFO", message=f"Regex was incomplete ({'; '.join(reasons)}). LLM supplied: {', '.join(applied)}; {how}."))
                    if text_for_grounding is None:
                        checks.append(Check("LLM_VISION_UNVERIFIED", "FLAG", "REVIEW", "All fields came from LLM vision on a scan; confirm them against the image."))
                    elif self.cfg["llm"]["force_review"]:
                        checks.append(Check("LLM_POLICY", "FLAG", "REVIEW", "Policy: any LLM-assisted extraction requires human confirmation."))
                for d_ in dropped:
                    checks.append(Check("LLM_DISCARDED", "INFO", message=f"Discarded LLM value: {d_}."))
                for c_ in conflicts:
                    checks.append(Check("EXTRACTOR_DISAGREEMENT", "FLAG", "REVIEW", f"Regex and LLM disagree - {c_}."))

            derive(inv, self.vendors, self.cfg["amount_rounding_tolerance"])
            t.step("2c. normalise", "derived: " + (", ".join(inv.derived) or "nothing") + (" | " + " ".join(inv.notes) if inv.notes else ""))
            checks += [Check("EXTRACTION_NOTE", "INFO", message=n) for n in inv.notes]

            v = [C.check_required(inv), C.check_confidence(inv, self.cfg), C.check_vendor(inv, self.vendors),
                 C.check_arithmetic(inv, self.cfg), C.check_tax_rate(inv, self.vendors, self.cfg),
                 C.check_dates(inv, self.cfg, self.as_of)]
            checks += v
            t.step("3. validate", self._tally(v), [vars(c) for c in v])

            d = C.check_duplicates(inv, self.ledger, self.cfg)
            checks.append(d)
            t.step("4. duplicate detection", f"{d.status}: {d.message}")

            po_id, pc, resolution = resolve_po(inv, self.pos, self.ledger, self.cfg)
            checks += pc
            t.step("5. PO resolution", pc[0].message, resolution)
            if po_id:
                tc, line_map = check_po_terms(inv, po_id, self.pos[po_id], self.ledger, self.cfg)
                checks += tc
                t.step("6. PO match (currency/date/balance/lines)", self._tally(tc), [vars(c) for c in tc])
            else:
                t.step("6. PO match", "skipped - no usable PO")
            checks.append(C.check_limit(inv, self.cfg))

        out = decide(checks)
        t.step("7. decision", f"{out['decision']} ({len([c for c in checks if c.status == 'FLAG'])} flag(s))")

        if commit:
            self.ledger.add({
                "file": pdf_path.name, "vendor_id": inv.vendor_id, "invoice_number": inv.invoice_number,
                "norm_no": norm_no(inv.invoice_number), "invoice_date": inv.invoice_date.isoformat() if inv.invoice_date else None,
                "total": inv.total, "net": inv.subtotal, "po": po_id or inv.po_reference, "decision": out["decision"],
                "processed_on": self.as_of.isoformat(),
                "lines": [{"po_line": m["po_line"], "qty": m["qty"]} for m in line_map]})
            t.step("8. ledger", "recorded" + (" (consumes PO balance)" if out["decision"] == "AUTO_APPROVE" else " (no PO balance consumed)"))

        return {"file": pdf_path.name, **out, "invoice": inv.to_dict(), "po": po_id, "po_resolution": resolution,
                "checks": [vars(c) for c in checks], "trace": t.steps}

    @staticmethod
    def _tally(cs):
        n = lambda s: sum(c.status == s for c in cs)
        return f"{n('PASS')} pass, {n('INFO')} info, {n('FLAG')} flagged, {n('SKIP')} skipped"
