import argparse
import json
import shutil
import sys
from datetime import date
from pathlib import Path

from pipeline.pipeline import Processor
from pipeline.report import to_console, to_markdown

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

ROOT = Path(__file__).parent
AS_OF = date(2026, 11, 29)   # fixed so the demo is reproducible


def save(r, outdir):
    outdir.mkdir(exist_ok=True)
    stem = Path(r["file"]).stem
    (outdir / f"{stem}.json").write_text(json.dumps(r, indent=2, default=str), encoding="utf-8")
    (outdir / f"{stem}.md").write_text(to_markdown(r), encoding="utf-8")


def demo(verbose, use_llm=True):
    import make_samples
    make_samples.main()
    outdir = ROOT / "out"
    if outdir.exists():
        shutil.rmtree(outdir)
    proc = Processor(ROOT / "data", outdir / "ledger_demo.json", as_of=AS_OF, llm="auto" if use_llm else False)
    print(f"LLM fallback: {proc.llm_status}\n")
    manifest = json.loads((ROOT / "samples/manifest.json").read_text(encoding="utf-8"))
    rows, bad = [], 0
    for m in manifest:
        r = proc.process(ROOT / "samples" / m["file"])
        save(r, outdir)
        print(to_console(r, verbose)); print()
        exp = m["expected"] if "expected" in m else (m["expected_llm"] if proc.llm else m["expected_no_llm"])
        ok = r["decision"] == exp
        bad += not ok
        rows.append((m["file"], exp, r["decision"], "OK" if ok else "MISMATCH", m["edge_case"]))
    print("SUMMARY")
    print(f"{'file':<32}{'expected':<17}{'actual':<17}{'':<10}edge case")
    for r in rows:
        print(f"{r[0]:<32}{r[1]:<17}{r[2]:<17}{r[3]:<10}{r[4]}")
    print(f"\n{len(rows) - bad}/{len(rows)} as expected. Reports in {outdir}")
    return 1 if bad else 0


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Invoice PDF -> reasoned decision")
    ap.add_argument("pdf", nargs="?", help="invoice PDF to process")
    ap.add_argument("--demo", action="store_true", help="generate samples and run all of them in order")
    ap.add_argument("--quiet", action="store_true", help="omit the pipeline trace in console output")
    ap.add_argument("--no-llm", action="store_true", help="regex only, never call the LLM")
    ap.add_argument("--ledger", default=str(ROOT / "out/ledger.json"))
    a = ap.parse_args()
    if a.demo or not a.pdf:
        sys.exit(demo(not a.quiet, not a.no_llm))
    proc = Processor(ROOT / "data", a.ledger, llm=False if a.no_llm else "auto")
    print(f"LLM fallback: {proc.llm_status}")
    r = proc.process(a.pdf)
    save(r, ROOT / "out")
    print(to_console(r, not a.quiet))


if __name__ == "__main__":
    main()
