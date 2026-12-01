"""Generates synthetic vendor invoices (3 layouts + a scanned image) and samples/manifest.json."""
import json
from datetime import date
from pathlib import Path
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).parent
VENDORS = json.loads((ROOT / "data/vendors.json").read_text(encoding="utf-8"))
RATE = 0.18

# (file, style, vendor, number, date, po, ref, lines[(desc, qty, price)], tax_mode, omit, expected, edge, what)
S = [
 ("01_happy_clean.pdf", "A", "V001", "INV-1001", date(2026,11,5), "PO-1001", None,
  [("A4 Paper Ream",500,250),("Printer Toner Cartridge",20,3000)], "sep", (), "AUTO_APPROVE", "baseline", "Clean invoice, explicit PO, numbers match exactly"),
 ("02_dup_exact_reformatted.pdf", "B", "V001", "inv-1001", date(2026,11,7), "PO-1001", None,
  [("A4 Paper Ream",500,250),("Printer Toner Cartridge",20,3000)], "sep", (), "REJECT", "C. duplicates", "Same invoice re-sent with lowercase number, different layout/date format"),
 ("03_dup_near_suffix.pdf", "A", "V001", "INV-1001R", date(2026,11,9), "PO-1001", None,
  [("A4 Paper Ream",500,250),("Printer Toner Cartridge",20,3000)], "sep", (), "ROUTE_TO_REVIEW", "C. duplicates", "Re-submission under a NEW number (suffix R): same amount, same PO"),
 ("04_price_variance.pdf", "A", "V001", "INV-1043", date(2026,11,10), "PO-1002", None,
  [("Ergonomic Office Chair",40,6700)], "sep", (), "ROUTE_TO_REVIEW", "baseline", "Unit price 3.1% above PO and total over tolerance"),
 ("05_split_1_of_4.pdf", "B", "V003", "INV-OR-201", date(2026,11,3), "PO-3003", None,
  [("Managed Support Hours",150,1000)], "sep", (), "AUTO_APPROVE", "A. split billing", "First partial invoice on a 400-hour PO"),
 ("06_split_2_of_4.pdf", "B", "V003", "INV-OR-202", date(2026,11,13), "PO-3003", None,
  [("Managed Support Hours",150,1000)], "sep", (), "AUTO_APPROVE", "A. split billing", "Second partial invoice, identical amount (must NOT be flagged as duplicate)"),
 ("07_split_3_of_4_overbill.pdf", "B", "V003", "INV-OR-203", date(2026,11,21), "PO-3003", None,
  [("Managed Support Hours",150,1000)], "sep", (), "ROUTE_TO_REVIEW", "A. split billing", "Cumulative billing would exceed PO (150h vs 100h left)"),
 ("08_split_4_of_4_final.pdf", "B", "V003", "INV-OR-204", date(2026,11,27), "PO-3003", None,
  [("Managed Support Hours",100,1000)], "sep", (), "AUTO_APPROVE", "A. split billing", "Final 100h exactly closes the PO (rejected #3 did not consume balance)"),
 ("09_implied_po_unique.pdf", "C", "V002", "NCS-7781", date(2026,11,20), None, "Cloud hosting Q4 2026",
  [("Cloud Hosting - Q4 2026",1,240000)], "embedded", (), "AUTO_APPROVE", "B. implied PO", "No PO number, GST embedded in total; one open Nimbus PO fits (closed Q3 PO ignored)"),
 ("10_implied_po_ambiguous.pdf", "A", "V005", "BF-3321", date(2026,11,26), None, None,
  [("Housekeeping Services",1,80000)], "sep", (), "ROUTE_TO_REVIEW", "B. implied PO", "No PO number; two open POs (Oct, Nov) fit identically - must not guess"),
 ("11_missing_number_and_date.pdf", "A", "V005", None, None, "PO-5001", None,
  [("Housekeeping Services - Oct 2026",1,80000)], "sep", ("number","date"), "REQUEST_INFO", "D. incomplete docs", "No invoice number, no date"),
 ("12_scanned_image.pdf", "SCAN", "V001", "INV-1099", date(2026,11,12), "PO-1001", None,
  [("A4 Paper Ream",10,250)], "sep", (), "ROUTE_TO_REVIEW", "D. incomplete docs", "Image-only scan: no text layer"),
]


def build_lines(style, vid, no, d, po, ref, items, mode, omit):
    v = VENDORS[vid]
    sub = sum(q * p for _, q, p in items)
    tax = round(sub * RATE, 2)
    rows = [f"{desc:<34}{q:>8g}{p:>14,.2f}{q*p:>14,.2f}" for desc, q, p in items]
    dfmt = {"A": "%d-%b-%Y", "B": "%d/%m/%Y", "C": "%d %B %Y"}.get(style, "%d-%b-%Y")
    ds = d.strftime(dfmt) if d else None
    head = [v["name"].upper(), f"GSTIN: {v['gstin']}", "TAX INVOICE" if style != "C" else "INVOICE", ""]
    meta = {
        "A": [("Invoice No", no), ("Invoice Date", ds), ("PO Number", po)],
        "B": [("Inv #", no), ("Date", ds), ("Customer PO", po)],
        "C": [("Bill No", no), ("Date of Issue", ds), ("Your Ref", ref)],
        "SCAN": [("Invoice No", no), ("Invoice Date", ds), ("PO Number", po)],
    }[style]
    out = list(head)
    for k, val in meta:
        if val and not (("number" in omit and k in ("Invoice No", "Inv #", "Bill No")) or ("date" in omit and "ate" in k)):
            out.append(f"{k}: {val}")
    out += ["Bill To: Meridian Manufacturing Ltd", "", f"{'Description':<34}{'Qty':>8}{'Unit Price':>14}{'Amount':>14}"] + rows + [""]
    if mode == "embedded":
        out.append(f"Total (incl. GST){'':<5}{sub + tax:,.2f}")
    elif style == "B":
        out += [f"Taxable Value  {sub:,.2f}", f"IGST @ 18%  {tax:,.2f}", f"Amount Due  {sub + tax:,.2f}"]
    else:
        out += [f"Subtotal  {sub:,.2f}", f"GST @ 18%  {tax:,.2f}", f"Total  {sub + tax:,.2f}"]
    out += ["", "Payment terms: 30 days. Thank you for your business."]
    return out


def write_pdf(path, lines):
    c = canvas.Canvas(str(path), pagesize=A4)
    y = A4[1] - 60
    c.setFont("Courier", 9)
    for ln in lines:
        c.drawString(40, y, ln)
        y -= 14
    c.save()


def write_scan(path, lines):
    try:
        font = ImageFont.load_default(size=20)
    except TypeError:
        font = ImageFont.load_default()
    img = Image.new("RGB", (1500, 20 * len(lines) + 80), "white")
    dr = ImageDraw.Draw(img)
    for i, ln in enumerate(lines):
        dr.text((30, 30 + i * 26), ln, fill="black", font=font)
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.drawImage(ImageReader(img), 20, h - 20 - (w - 40) * img.height / img.width, w - 40, (w - 40) * img.height / img.width)
    c.save()


# Unusual layout: no "Invoice No:" label, date in prose, total labelled "Net payable", no qty/price columns.
RAW = ("13_unusual_layout.pdf", [
    "BRIGHTLINE FACILITIES", "GSTIN 27AABCB3456P1Z1",
    "Tax Invoice No. BL/2026/117 dated 12 Nov 2026", "Against your PO 5002",
    "Billed to: Meridian Manufacturing Ltd", "",
    "1) Housekeeping Services - Nov 2026 ............ Rs 80,000",
    "Taxable value: Rs 80,000", "GST 18% : Rs 14,400", "Net payable: Rs 94,400 /-", "",
    "Payment terms: 30 days."])


def main(out=ROOT / "samples"):
    out.mkdir(exist_ok=True)
    manifest = []
    for f, style, vid, no, d, po, ref, items, mode, omit, exp, edge, what in S:
        lines = build_lines(style, vid, no, d, po, ref, items, mode, omit)
        (write_scan if style == "SCAN" else write_pdf)(out / f, lines)
        manifest.append({"file": f, "expected": exp, "edge_case": edge, "what": what})
    write_pdf(out / RAW[0], RAW[1])
    manifest.append({"file": RAW[0], "expected_no_llm": "REQUEST_INFO", "expected_llm": "AUTO_APPROVE", "edge_case": "E. unusual layout (hybrid)",
                     "what": "Labels regex does not know. Regex alone cannot read number/date/total; LLM fallback must fill them, grounded in the text"})
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"wrote {len(manifest)} invoices to {out}")


if __name__ == "__main__":
    main()
