from pathlib import Path
from fastapi.testclient import TestClient

import make_samples
from api.main import create_app


def _client(tmp_path: Path) -> TestClient:
    samples_dir = tmp_path / "samples"
    out_dir = tmp_path / "out"
    make_samples.main(samples_dir)
    app = create_app(
        data_dir=Path(__file__).resolve().parent.parent / "data",
        samples_dir=samples_dir,
        out_dir=out_dir,
        ledger_path=out_dir / "ledger.json",
    )
    return TestClient(app)


def test_health_and_initial_state(tmp_path: Path):
    client = _client(tmp_path)
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    state = client.get("/api/state").json()
    assert len(state["samples"]) == 13
    assert len(state["purchase_orders"]) == 7
    assert state["ledger"] == []


def test_run_demo_and_reports_and_pdf(tmp_path: Path):
    client = _client(tmp_path)
    demo = client.post("/api/demo/run", json={"use_llm": False})
    assert demo.status_code == 200
    payload = demo.json()
    assert payload["summary"] == {"matched": 13, "total": 13}
    assert len(payload["state"]["ledger"]) == 13

    rep = client.get("/api/reports/01_happy_clean.pdf")
    assert rep.status_code == 200
    assert rep.json()["result"]["decision"] == "AUTO_APPROVE"
    assert "# Decision: AUTO_APPROVE" in rep.json()["markdown"]

    pdf = client.get("/api/pdf/01_happy_clean.pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"


def test_step_by_step_split_billing_and_reset(tmp_path: Path):
    client = _client(tmp_path)
    for fname, expected in [
        ("05_split_1_of_4.pdf", "AUTO_APPROVE"),
        ("06_split_2_of_4.pdf", "AUTO_APPROVE"),
        ("07_split_3_of_4_overbill.pdf", "ROUTE_TO_REVIEW"),
        ("08_split_4_of_4_final.pdf", "AUTO_APPROVE"),
    ]:
        resp = client.post(f"/api/samples/{fname}/process", json={"use_llm": False})
        assert resp.status_code == 200
        assert resp.json()["result"]["decision"] == expected

    po3003 = next(p for p in client.get("/api/state").json()["purchase_orders"] if p["po_id"] == "PO-3003")
    assert po3003["used_net"] == 400000.0
    assert po3003["remaining_net"] == 0.0

    reset = client.post("/api/ledger/reset")
    assert reset.status_code == 200
    assert reset.json()["state"]["ledger"] == []


def test_upload_pdf_and_reject_invalid_upload(tmp_path: Path):
    client = _client(tmp_path)
    sample_bytes = (tmp_path / "samples" / "01_happy_clean.pdf").read_bytes()
    ok = client.post(
        "/api/process",
        files={"file": ("uploaded_clean.pdf", sample_bytes, "application/pdf")},
        data={"use_llm": "false", "commit": "true"},
    )
    assert ok.status_code == 200
    assert ok.json()["result"]["decision"] == "AUTO_APPROVE"
    assert client.get("/api/pdf/uploaded_clean.pdf").status_code == 200

    bad_ext = client.post("/api/process", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert bad_ext.status_code == 400

    bad_magic = client.post("/api/process", files={"file": ("fake.pdf", b"not a pdf", "application/pdf")})
    assert bad_magic.status_code == 400
