"""FastAPI backend exposing the invoice AP pipeline for the React workbench."""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import make_samples
from pipeline.pipeline import Processor
from pipeline.po_match import po_net
from pipeline.report import to_markdown

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_AS_OF = date(2026, 11, 29)


class ProcessOptions(BaseModel):
    use_llm: bool = False
    commit: bool = True
    as_of: Optional[str] = None


class POLineInput(BaseModel):
    desc: str
    qty: float
    unit_price: float


class POCreateRequest(BaseModel):
    po_id: str
    vendor_id: str
    date: str
    currency: str = "INR"
    lines: list[POLineInput]


def _parse_as_of(raw: Optional[str]) -> date:
    if not raw or raw == "demo":
        return DEFAULT_AS_OF
    if raw == "today":
        return date.today()
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid as_of date '{raw}'. Expected YYYY-MM-DD.") from exc


def _safe_name(filename: str) -> str:
    clean = Path(filename or "").name
    clean = re.sub(r"[^A-Za-z0-9._\- ]+", "_", clean).strip()
    if not clean or clean in {".", ".."}:
        raise HTTPException(status_code=400, detail="Invalid filename.")
    return clean


def _build_po_snapshot(pos: dict[str, Any], proc: Processor) -> list[dict[str, Any]]:
    snapshot = []
    for pid, po in pos.items():
        net = po_net(po)
        usage = proc.ledger.po_usage(pid)
        lines = []
        for idx, line in enumerate(po["lines"]):
            billed_qty = usage["qty"].get(idx, 0.0)
            lines.append({
                "index": idx,
                "desc": line["desc"],
                "qty": line["qty"],
                "unit_price": line["unit_price"],
                "line_total": line["qty"] * line["unit_price"],
                "billed_qty": billed_qty,
                "remaining_qty": max(0.0, line["qty"] - billed_qty),
            })
        snapshot.append({
            "po_id": pid,
            "vendor_id": po["vendor_id"],
            "vendor_name": proc.vendors.get(po["vendor_id"], {}).get("name", po["vendor_id"]),
            "date": po["date"],
            "status": po["status"],
            "currency": po["currency"],
            "net": net,
            "used_net": usage["net"],
            "remaining_net": max(0.0, net - usage["net"]),
            "invoices": usage["invoices"],
            "lines": lines,
        })
    return snapshot


def _load_manifest(samples_dir: Path) -> list[dict[str, Any]]:
    manifest_path = samples_dir / "manifest.json"
    if not manifest_path.exists():
        make_samples.main(samples_dir)
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def create_app(
    data_dir: Path | str | None = None,
    samples_dir: Path | str | None = None,
    out_dir: Path | str | None = None,
    ledger_path: Path | str | None = None,
) -> FastAPI:
    d_dir = Path(data_dir) if data_dir else ROOT / "data"
    s_dir = Path(samples_dir) if samples_dir else ROOT / "samples"
    o_dir = Path(out_dir) if out_dir else ROOT / "out"
    l_path = Path(ledger_path) if ledger_path else o_dir / "ledger.json"
    uploads_dir = o_dir / "uploads"

    app = FastAPI(title="Invoice AP Processing API", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "https://invoice-ap-frontend.onrender.com"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def make_processor(use_llm: bool = False, as_of: date = DEFAULT_AS_OF) -> Processor:
        return Processor(d_dir, l_path, as_of=as_of, llm="auto" if use_llm else False)

    def save_report(result: dict[str, Any]) -> str:
        o_dir.mkdir(parents=True, exist_ok=True)
        stem = Path(result["file"]).stem
        md = to_markdown(result)
        (o_dir / f"{stem}.json").write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
        (o_dir / f"{stem}.md").write_text(md, encoding="utf-8")
        return md

    def build_state(proc: Processor) -> dict[str, Any]:
        manifest = _load_manifest(s_dir)
        latest_by_file: dict[str, dict[str, Any]] = {}
        for entry in proc.ledger.entries:
            latest_by_file[entry["file"]] = entry

        samples = []
        for item in manifest:
            fname = item["file"]
            entry = latest_by_file.get(fname)
            expected = item.get("expected") or (item.get("expected_llm") if proc.llm else item.get("expected_no_llm"))
            samples.append({
                **item,
                "expected_effective": expected,
                "processed": entry is not None,
                "actual_decision": entry["decision"] if entry else None,
            })

        counts: dict[str, int] = {"AUTO_APPROVE": 0, "ROUTE_TO_REVIEW": 0, "REQUEST_INFO": 0, "REJECT": 0}
        for entry in proc.ledger.entries:
            dec = entry.get("decision")
            if dec in counts:
                counts[dec] += 1

        return {
            "llm_status": proc.llm_status,
            "llm_available": proc.llm is not None,
            "default_as_of": DEFAULT_AS_OF.isoformat(),
            "config": proc.cfg,
            "vendors": proc.vendors,
            "purchase_orders": _build_po_snapshot(proc.pos, proc),
            "ledger": proc.ledger.entries,
            "ledger_counts": counts,
            "samples": samples,
        }

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        proc = make_processor(use_llm=True)
        return {"status": "ok", "llm_status": proc.llm_status, "default_as_of": DEFAULT_AS_OF.isoformat()}

    @app.get("/api/state")
    def get_state(use_llm: bool = False) -> dict[str, Any]:
        proc = make_processor(use_llm=use_llm)
        return build_state(proc)

    @app.post("/api/purchase-orders")
    def create_purchase_order(payload: POCreateRequest) -> dict[str, Any]:
        po_id = payload.po_id.strip().upper()
        if not po_id:
            raise HTTPException(status_code=400, detail="PO ID is required.")
        try:
            date.fromisoformat(payload.date)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid date '{payload.date}'. Expected YYYY-MM-DD.") from exc
        if not payload.lines:
            raise HTTPException(status_code=400, detail="At least one line item is required.")
        for line in payload.lines:
            if not line.desc.strip() or line.qty <= 0 or line.unit_price < 0:
                raise HTTPException(status_code=400, detail="Each line item needs a description, qty > 0, and unit_price >= 0.")

        vendors = json.loads((d_dir / "vendors.json").read_text(encoding="utf-8"))
        if payload.vendor_id not in vendors:
            raise HTTPException(status_code=400, detail=f"Unknown vendor '{payload.vendor_id}'.")

        pos_path = d_dir / "purchase_orders.json"
        pos = json.loads(pos_path.read_text(encoding="utf-8"))
        if po_id in pos:
            raise HTTPException(status_code=409, detail=f"PO '{po_id}' already exists and cannot be edited once placed.")

        pos[po_id] = {
            "vendor_id": payload.vendor_id,
            "date": payload.date,
            "status": "open",
            "currency": payload.currency.strip().upper() or "INR",
            "lines": [
                {"desc": line.desc.strip(), "qty": line.qty, "unit_price": line.unit_price}
                for line in payload.lines
            ],
        }
        pos_path.write_text(json.dumps(pos, indent=2) + "\n", encoding="utf-8")
        proc = make_processor(use_llm=False)
        return {"po_id": po_id, "purchase_order": pos[po_id], "state": build_state(proc)}

    @app.post("/api/process")
    async def process_upload(
        file: UploadFile = File(...),
        use_llm: bool = Form(False),
        commit: bool = Form(True),
        as_of: Optional[str] = Form(None),
    ) -> dict[str, Any]:
        safe = _safe_name(file.filename or "")
        if not safe.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="Only .pdf files are supported.")
        raw = await file.read()
        if not raw.startswith(b"%PDF"):
            raise HTTPException(status_code=400, detail="Uploaded file does not have a valid PDF header.")

        uploads_dir.mkdir(parents=True, exist_ok=True)
        dest = uploads_dir / safe
        dest.write_bytes(raw)

        proc = make_processor(use_llm=use_llm, as_of=_parse_as_of(as_of))
        result = proc.process(dest, commit=commit)
        md = save_report(result) if commit else to_markdown(result)
        return {"result": result, "markdown": md, "state": build_state(proc)}

    @app.post("/api/samples/{filename}/process")
    def process_sample(filename: str, opts: ProcessOptions | None = None) -> dict[str, Any]:
        opts = opts or ProcessOptions()
        safe = _safe_name(filename)
        _load_manifest(s_dir)
        pdf_path = s_dir / safe
        if not pdf_path.exists():
            raise HTTPException(status_code=404, detail=f"Sample '{safe}' not found.")

        proc = make_processor(use_llm=opts.use_llm, as_of=_parse_as_of(opts.as_of))
        result = proc.process(pdf_path, commit=opts.commit)
        md = save_report(result) if opts.commit else to_markdown(result)
        return {"result": result, "markdown": md, "state": build_state(proc)}

    @app.post("/api/demo/run")
    def run_demo(opts: ProcessOptions | None = None) -> dict[str, Any]:
        opts = opts or ProcessOptions()
        manifest = _load_manifest(s_dir)
        l_path.parent.mkdir(parents=True, exist_ok=True)
        l_path.write_text("[]", encoding="utf-8")

        proc = make_processor(use_llm=opts.use_llm, as_of=_parse_as_of(opts.as_of))
        results: list[dict[str, Any]] = []
        matched = 0
        for item in manifest:
            res = proc.process(s_dir / item["file"], commit=True)
            md = save_report(res)
            expected = item.get("expected") or (item.get("expected_llm") if proc.llm else item.get("expected_no_llm"))
            if res["decision"] == expected:
                matched += 1
            results.append({
                "expected": expected,
                "edge_case": item["edge_case"],
                "what": item["what"],
                "matched": res["decision"] == expected,
                "result": res,
                "markdown": md,
            })

        return {
            "results": results,
            "summary": {"matched": matched, "total": len(results)},
            "state": build_state(proc),
        }

    @app.post("/api/ledger/reset")
    def reset_ledger() -> dict[str, Any]:
        l_path.parent.mkdir(parents=True, exist_ok=True)
        l_path.write_text("[]", encoding="utf-8")
        if o_dir.exists():
            for p in o_dir.iterdir():
                if p.is_file() and p.suffix in {".json", ".md"} and p != l_path and p.name != "ledger_demo.json":
                    p.unlink(missing_ok=True)
        proc = make_processor(use_llm=False)
        return {"state": build_state(proc)}

    @app.get("/api/reports/{stem}")
    def get_report(stem: str) -> dict[str, Any]:
        safe = _safe_name(stem)
        safe_stem = safe[:-4] if safe.lower().endswith(".pdf") else safe
        json_path = o_dir / f"{safe_stem}.json"
        if not json_path.exists():
            raise HTTPException(status_code=404, detail=f"No report found for '{safe_stem}'.")
        result = json.loads(json_path.read_text(encoding="utf-8"))
        md_path = o_dir / f"{safe_stem}.md"
        md = md_path.read_text(encoding="utf-8") if md_path.exists() else to_markdown(result)
        return {"result": result, "markdown": md}

    @app.get("/api/pdf/{filename}")
    def get_pdf(filename: str) -> FileResponse:
        safe = _safe_name(filename)
        for folder in (uploads_dir, s_dir):
            candidate = folder / safe
            if candidate.is_file():
                return FileResponse(
                    candidate,
                    media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{safe}"'},
                )
        raise HTTPException(status_code=404, detail=f"PDF '{safe}' not found.")

    dist_dir = ROOT / "frontend" / "dist"
    if dist_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(dist_dir), html=True), name="frontend")

    return app


app = create_app()
