# Invoice processing: PDF to reasoned decision

```powershell
pip install -r requirements.txt
python run.py --demo              # generates 12 sample PDFs, runs them in order, prints trace + decision for each
python run.py samples\01_happy_clean.pdf   # one invoice (uses out\ledger.json as history)
python -m pytest -q

# optional: enable the LLM fallback (Groq)
pip install openai
$env:GROQ_API_KEY = "gsk_..."
python run.py --demo              # sample 13 now goes REQUEST_INFO -> AUTO_APPROVE
python run.py --demo --no-llm     # regex only
```
Every run writes `out\<invoice>.json` (machine-readable) and `out\<invoice>.md` (human report).

## Hybrid extraction (regex first, LLM only when needed)

```
PDF -> text layer -> regex extract -> completeness check -> [LLM fallback] -> validation -> decision
                         (fast, free)   (missing/low-conf/    (grounded,       (same rules for
                                         no lines?)            optional)         every source)
```
- **Completeness check** (`needs_llm`): LLM is called only if vendor/number/date/total is missing, confidence is low, or no line items parsed. Clean invoices never touch the API.
- **The LLM proposes, it never decides.** It fills only fields regex could not read. Each value is *grounded*: invoice numbers, PO refs and amounts must literally appear in the document text, otherwise they are discarded (`LLM_DISCARDED`). If regex and LLM disagree on a field regex was confident about, the invoice goes to review (`EXTRACTOR_DISAGREEMENT`).
- **Scans:** with no text layer the PDF itself is sent to the model (vision). Nothing can be grounded, so the invoice is always routed to review, pre-filled for the human.
- **Prompt-injection:** invoice text is passed as untrusted data in `<invoice>` tags, and because LLM output is only used as grounded field values, injected instructions cannot change a decision.
- **Fail-safe:** no API key, no package, or an API error just means regex-only behaviour; the pipeline never crashes. Policy flag `llm.force_review` makes every LLM-assisted invoice go to a human.
- Edge case **E (sample 13)**: unfamiliar labels ("Tax Invoice No. ... dated ...", "Net payable"). Regex-only: `REQUEST_INFO`. With the fallback: values recovered, validated, `AUTO_APPROVE`.

## Pipeline

| # | Step | What it does |
|---|------|--------------|
| 1 | ingest | PDF text layer via pypdf. No text layer -> scanned. OCR plug-in point is in `ingest.py`. |
| 2 | extract | Label-driven regex extraction (many label variants, date formats, line items, CGST/SGST/IGST). Vendor identified by GSTIN, then name/alias, then fuzzy. Per-field confidence. |
| 2b | normalise | Fills gaps by arithmetic and the vendor's tax rate (embedded GST), and records what was *derived* vs *read*. |
| 3 | validate | Required fields, confidence, vendor status, arithmetic, tax rate, date sanity. |
| 4 | duplicates | Exact (normalised number) and near-duplicate against the ledger. |
| 5 | PO resolution | Explicit PO, else inference from the vendor's open POs. |
| 6 | PO match | Currency, invoice-before-PO date, remaining balance with tolerance, per-line price and remaining quantity. |
| 7 | decide | Collects checks; the most severe route wins. |

Each check returns `PASS | INFO | FLAG | SKIP` plus a plain-English message with the numbers. A FLAG carries a route.

**Decisions:** `AUTO_APPROVE` (no flags), `REJECT` (blocked vendor, exact duplicate), `REQUEST_INFO` (vendor must supply something; outranks review), `ROUTE_TO_REVIEW` (a human must answer a specific question). Lower-precedence flags are still listed under "also flagged".

## Edge cases (see `samples/manifest.json`)

**A. Split billing against one PO (05-08).** Invoices are matched against *remaining* PO balance and remaining line quantity, not the PO total. Two identical INR 150k invoices are both approved (not duplicates); the third would over-bill (150h vs 100h left) and goes to review with the cumulative history quoted; the fourth, exactly the remaining 100h, closes the PO. A review-routed invoice does not consume balance.

**B. PO missing on the invoice (09, 10).** The process infers a PO from the vendor's *open* POs using amount fit and description similarity, but only acts if one candidate clearly wins (min score and margin in config). Case 09 resolves uniquely (a closed Q3 PO is ignored) and also has GST embedded in the total. Case 10 has two equally good POs (Oct/Nov housekeeping), so it refuses to guess and asks the buyer, listing the candidates.

**C. Duplicates, exact vs near (02, 03).** Exact: `inv-1001` equals `INV-1001` after normalising, so it is rejected despite different layout and date. Near: `INV-1001R` with the same amount and PO within days is a suspected resubmission, so it goes to review rather than being rejected outright (could be a legitimate credit/rebill). Sequential same-amount invoices (A case) are deliberately *not* flagged: the digit sequences differ.

**D. Incomplete or unreadable (11, 12).** Missing number/date -> `REQUEST_INFO` (vendor's job, not AP's). Image-only scan -> straight to a person with no guessing; downstream checks are skipped rather than run on empty data.

## Web UI (FastAPI + React)

```powershell
# 1. Start the FastAPI backend
uvicorn api.main:app --reload --port 8000

# 2. In a second terminal, start the React + Vite dev server (proxies /api -> :8000)
npm --prefix frontend install
npm --prefix frontend run dev
```

Or build the React bundle once and serve both UI and API from FastAPI at `http://127.0.0.1:8000`:

```powershell
npm --prefix frontend run build
uvicorn api.main:app --port 8000
```

## Policy knobs (`data/config.json`)
PO amount tolerance (2%, capped at INR 5,000), unit-price tolerance 2%, auto-approval limit INR 5,00,000, invoice max age, inferred-PO auto-approve switch and thresholds, near-duplicate window.

## Deliberate design choices and limits
- Regex is the fast, free, explainable default; the LLM is a guarded fallback (see above). Real-API behaviour is covered by tests only through a fake client, so try it with your key on a few real invoices.
- Matching is on pre-tax amounts, so tax treatment does not distort PO comparison.
- Only `AUTO_APPROVE` consumes PO balance. A human-approved review should write back to the ledger (not built).
- Dates like `07/11/2026` are read day-first and confidence is lowered when ambiguous.
- Not built: classic OCR (vision LLM covers scans), credit notes, multi-currency FX, 3-way match against goods receipts, bank-detail change checks.
