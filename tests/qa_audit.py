import compileall
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.graph.workflow import build_research_graph
from core.report.pdf_generator import generate_institutional_pdf

FAILURES = []


def check(cond: bool, msg: str):
    if cond:
        print(f"  [PASS] {msg}")
    else:
        print(f"  [FAIL] {msg}")
        FAILURES.append(msg)


print("=" * 72)
print("FINGRAPH-INDIA PRODUCTION CODE REVIEW & DETERMINISTIC QA AUDIT")
print("=" * 72)

# 1. Bytecode syntax verification
print("\n[1/4] Syntax & Import Compilation Check")
compiled = compileall.compile_dir(str(ROOT / "core"), quiet=1) and compileall.compile_file(str(ROOT / "app.py"), quiet=1) and compileall.compile_file(str(ROOT / "config.py"), quiet=1)
check(compiled, "All Python modules compile cleanly with zero syntax errors")

# 2. Static Security & Path Hygiene Scan
print("\n[2/4] Static Security & Hardcoded Path Scan")
secret_patterns = [
    (r"AIzaSy[0-9A-Za-z\-_]{20,}", "Hardcoded Google API key"),
    (r"eyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{20,}", "Hardcoded JWT / Upstox token"),
    (r"/Users/[A-Za-z0-9_]+/", "Hardcoded macOS user path"),
]
py_files = [ROOT / "app.py", ROOT / "config.py"] + list((ROOT / "core").rglob("*.py"))
secret_hits = []
for f in py_files:
    content = f.read_text(encoding="utf-8", errors="ignore")
    for pat, desc in secret_patterns:
        if re.search(pat, content):
            secret_hits.append(f"{f.relative_to(ROOT)}: {desc}")
check(len(secret_hits) == 0, f"Zero hardcoded secrets or local paths ({len(secret_hits)} found: {secret_hits})")

# Check for unused dead files
dead_files = [p.name for p in [ROOT / "core/data_engine/market_scanner.py", ROOT / "test_step1.py", ROOT / "test_step2.py", ROOT / "test_step3.py"] if p.exists()]
print(f"  [INFO] Legacy/unused files detected for cleanup before Git push: {dead_files or 'None'}")

# 3. Multi-Sector Deterministic Pipeline & PDF Stress Test
print("\n[3/4] Multi-Sector Deterministic Pipeline & PDF Generation Audit")
graph = build_research_graph()
test_cases = [
    ("TCS", "IT Services", True),
    ("HDFCBANK", "Banking", True),
    ("BEL", "Defence PSU", True),
    ("ITC", "FMCG", True),
    ("INVALIDXYZ999", "Invalid Ticker Failover", False),
]

for ticker, sector, expect_valid in test_cases:
    print(f"\n--- Auditing {ticker} ({sector}) ---")
    state = graph.invoke({"ticker": ticker})
    c = state["computed_metrics"]
    m = state["market_data"]
    memo = state.get("final_memo", "")

    if expect_valid:
        check(c["fundamentals_available"], f"{ticker}: Fundamentals loaded cleanly")
        fs = c["piotroski_f_score"]
        check(fs is not None and 0 <= fs <= 9, f"{ticker}: Piotroski F-Score in valid [0, 9] range ({fs}/9)")

        for pillar in ("durability_score", "valuation_score", "momentum_score", "composite_fingraph_score"):
            val = c.get(pillar)
            if val is not None:
                check(0.0 <= val <= 100.0, f"{ticker}: {pillar} within [0, 100] ({val})")

        if ticker == "HDFCBANK":
            check(c.get("is_banking") is True, "HDFCBANK: Correctly classified as Banking model")
            bank_na = [d["Ratio"] for d in c["due_diligence_checklist"] if d["Status"] == "N/A (Bank)"]
            check(len(bank_na) == 3, f"HDFCBANK: Manufacturing ratios marked N/A (Bank) ({bank_na})")

        check("999.0x" not in memo, f"{ticker}: No raw 999.0x sentinel leaked into final memo")
        check("upstox" not in memo.lower() and "screener" not in memo.lower(), f"{ticker}: Zero vendor branding leaked in final memo")
        check(state["audit_passed"], f"{ticker}: Deterministic Audit Gate PASSED")
    else:
        check(not c["fundamentals_available"], f"{ticker}: Gracefully flagged fundamentals unavailable without crashing")
        check(not m["telemetry_available"], f"{ticker}: Gracefully flagged telemetry unavailable without crashing")
        check("DATA INSUFFICIENT" in memo, f"{ticker}: Arbiter issued clean DATA INSUFFICIENT verdict")

    # Verify PDF generation never crashes (even on invalid ticker!)
    pdf_bytes = generate_institutional_pdf(state)
    check(pdf_bytes.startswith(b"%PDF-") and len(pdf_bytes) > 15000, f"{ticker}: Valid PDF generated ({len(pdf_bytes):,} bytes)")

# 4. Final Summary
print("\n" + "=" * 72)
if not FAILURES:
    print("QA AUDIT RESULT: 100% PASSED — PRODUCTION READY FOR GITHUB & CLOUD DEPLOY")
else:
    print(f"QA AUDIT RESULT: {len(FAILURES)} FAILURE(S) DETECTED:")
    for f_msg in FAILURES:
        print(f"  - {f_msg}")
print("=" * 72)
sys.exit(0 if not FAILURES else 1)
