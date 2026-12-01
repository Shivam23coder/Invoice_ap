import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import make_samples
from pipeline.pipeline import Processor
from pipeline import checks as C
from pipeline.extract import extract, derive
from pipeline.models import Invoice, LineItem

AS_OF = date(2026, 11, 29)
CFG = json.loads((ROOT / "data/config.json").read_text())
VENDORS = json.loads((ROOT / "data/vendors.json").read_text())


def test_demo_manifest_in_order(tmp_path):
    """Order matters: the ledger carries state (split billing, duplicates)."""
    make_samples.main(tmp_path)
    proc = Processor(ROOT / "data", tmp_path / "ledger.json", as_of=AS_OF, llm=False)
    for m in json.loads((tmp_path / "manifest.json").read_text()):
        exp = m.get("expected") or m["expected_no_llm"]
        r = proc.process(tmp_path / m["file"])
        assert r["decision"] == exp, f"{m['file']}: {r['decision']} - {r['reasons']}"


def test_rejected_overbill_does_not_consume_po_balance(tmp_path):
    make_samples.main(tmp_path)
    proc = Processor(ROOT / "data", tmp_path / "ledger.json", as_of=AS_OF, llm=False)
    for f in ["05_split_1_of_4.pdf", "06_split_2_of_4.pdf", "07_split_3_of_4_overbill.pdf"]:
        proc.process(tmp_path / f)
    assert proc.ledger.po_usage("PO-3003")["net"] == 300000


def test_blocked_vendor_is_rejected():
    inv = Invoice("x", vendor_id="V004", vendor_name="Shadow Traders")
    c = C.check_vendor(inv, VENDORS)
    assert c.status == "FLAG" and c.route == "REJECT"


def test_arithmetic_mismatch_flagged():
    inv = Invoice("x", subtotal=1000, tax=180, total=1300,
                  lines=[LineItem("a", 1, 1000, 1000)])
    assert C.check_arithmetic(inv, CFG).status == "FLAG"


def test_embedded_tax_is_split_with_vendor_rate():
    text = "Nimbus Cloud Services\nInvoice No: X-1234\nDate: 2026-11-01\nTotal (incl. GST)   118.00\n"
    inv = extract(text, VENDORS)
    derive(inv, VENDORS)
    assert inv.tax_embedded and inv.subtotal == 100.0 and inv.tax == 18.0


def test_future_dated_invoice_flagged():
    inv = Invoice("x", invoice_date=date(2027, 1, 1))
    assert C.check_dates(inv, CFG, AS_OF).status == "FLAG"


# ----------------------------------------------------------------- hybrid / LLM fallback
from pipeline.llm_extract import LLMExtractor, merge, needs_llm, parse_json


class FakeLLM:
    def __init__(self, data=None, boom=False):
        self.data, self.boom, self.calls = data, boom, []

    def extract(self, text=None, pdf_path=None):
        self.calls.append("pdf" if pdf_path else "text")
        if self.boom:
            raise RuntimeError("api down")
        return self.data


GOOD_13 = {"vendor_name": "Brightline Facilities", "invoice_number": "BL/2026/117", "invoice_date": "2026-11-12",
           "po_reference": "PO 5002", "subtotal": 80000, "tax": 14400, "total": 94400, "tax_included_in_total": False,
           "line_items": [{"description": "Housekeeping Services - Nov 2026", "qty": 1, "unit_price": 80000, "amount": 80000}]}


def _proc(tmp_path, llm):
    make_samples.main(tmp_path)
    return Processor(ROOT / "data", tmp_path / "ledger.json", as_of=AS_OF, llm=llm)


def test_unusual_layout_regex_alone_cannot_but_llm_fallback_can(tmp_path):
    r = _proc(tmp_path, False).process(tmp_path / "13_unusual_layout.pdf", commit=False)
    assert r["decision"] == "REQUEST_INFO"
    fake = FakeLLM(GOOD_13)
    r = _proc(tmp_path, fake).process(tmp_path / "13_unusual_layout.pdf", commit=False)
    assert fake.calls == ["text"] and r["decision"] == "AUTO_APPROVE"
    assert r["invoice"]["sources"]["invoice_number"] == "llm"
    assert any(c["id"] == "LLM_ASSISTED" for c in r["checks"])


def test_llm_not_called_when_regex_is_complete(tmp_path):
    fake = FakeLLM(GOOD_13)
    r = _proc(tmp_path, fake).process(tmp_path / "01_happy_clean.pdf", commit=False)
    assert fake.calls == [] and r["decision"] == "AUTO_APPROVE"


def test_hallucinated_values_are_discarded_not_trusted(tmp_path):
    """Sample 11 has no invoice number/date. A hallucinating LLM must not be able to invent them."""
    fake = FakeLLM({"invoice_number": "INV-9999", "invoice_date": "2026-11-10", "total": 94400})
    r = _proc(tmp_path, fake).process(tmp_path / "11_missing_number_and_date.pdf", commit=False)
    assert fake.calls == ["text"]
    assert r["decision"] == "REQUEST_INFO"
    assert r["invoice"]["invoice_number"] is None
    assert any(c["id"] == "LLM_DISCARDED" for c in r["checks"])


def test_llm_failure_falls_back_to_regex_only(tmp_path):
    r = _proc(tmp_path, FakeLLM(boom=True)).process(tmp_path / "13_unusual_layout.pdf", commit=False)
    assert r["decision"] == "REQUEST_INFO"
    assert any(c["id"] == "LLM_FALLBACK" for c in r["checks"])


def test_scan_read_by_vision_is_always_routed_to_review(tmp_path):
    fake = FakeLLM({"vendor_name": "Acme Office Supplies Pvt Ltd", "invoice_number": "INV-1099",
                    "invoice_date": "2026-11-12", "po_reference": "PO-1001", "subtotal": 2500, "tax": 450, "total": 2950,
                    "line_items": [{"description": "A4 Paper Ream", "qty": 10, "unit_price": 250, "amount": 2500}]})
    r = _proc(tmp_path, fake).process(tmp_path / "12_scanned_image.pdf", commit=False)
    assert fake.calls == ["pdf"] and r["decision"] == "ROUTE_TO_REVIEW"
    assert r["invoice"]["invoice_number"] == "INV-1099"          # pre-filled for the reviewer
    assert any(c["id"] == "LLM_VISION_UNVERIFIED" for c in r["checks"])


def test_regex_llm_disagreement_is_flagged():
    inv = Invoice("x", invoice_number="A-111", conf={"invoice_number": 0.95})
    _, conflicts, _ = merge(inv, {"invoice_number": "B-222"}, "Invoice No: A-111 and B-222", {**CFG}, VENDORS)
    assert conflicts and inv.invoice_number == "A-111"


def test_needs_llm_reasons():
    assert needs_llm(Invoice("x"), CFG)
    ok = Invoice("x", vendor_id="V001", invoice_number="N1", invoice_date=date(2026, 1, 1), total=1.0,
                 lines=[LineItem("a", 1, 1, 1)], conf={"invoice_number": .95, "invoice_date": .95, "total": .95})
    assert needs_llm(ok, CFG) == []


def test_llm_extractor_builds_request_and_parses_fenced_json():
    class Resp:  # mimics OpenAI/Groq chat.completions response
        choices = [type("C", (), {"message": type("M", (), {"content": "```json\n{\"total\": 5}\n```"})()})()]
    class Client:
        class chat:
            class completions:
                seen = {}
                @staticmethod
                def create(**kw):
                    Client.chat.completions.seen = kw
                    return Resp()
    ex = LLMExtractor(client=Client())
    assert ex.extract(text="Invoice No: X") == {"total": 5}
    kw = Client.chat.completions.seen
    assert kw["model"] == "openai/gpt-oss-120b" and kw["temperature"] == 0
    assert "UNTRUSTED" in kw["messages"][0]["content"] and "<invoice>" in kw["messages"][1]["content"]
    assert parse_json('noise {"a": 1} noise') == {"a": 1}


def test_llm_extractor_from_env_uses_groq_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    ex, status = LLMExtractor.from_env(CFG["llm"])
    assert ex is None and "GROQ_API_KEY" in status

    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_dummy")
    ex, status = LLMExtractor.from_env(CFG["llm"])
    assert ex is not None and "openai/gpt-oss-120b" in status and ex.base_url == "https://api.groq.com/openai/v1"
