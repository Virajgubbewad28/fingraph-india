# FinGraph-India: Autonomous Multi-Agent Equity Research & Due Diligence Desk

**Autonomous Multi-Agent System for Equity Research and Due Diligence Using LangGraph and Market Telemetry.**

FinGraph-India is a production-grade quantitative research platform for NSE-listed equities. Inspired by dialectical multi-agent frameworks (*TradingAgents*), it separates **100% deterministic financial computation** (Pandas/NumPy) from **adversarial agent synthesis** (LangGraph), enforced by an automated audit gate and exported as a 5-page institutional PDF research report.

---

## Architecture Overview

```text
NSE Ticker Input
      |
      v
[Node 1] Data Collector & Deterministic Compute Engine
         |-- Live OHLCV Candles, SMA/EMA (5-200), RSI, MACD, ATR & Classic Pivots
         |-- 5-Year Ind-AS Financials, 3Y/5Y/10Y CAGR & 5-Yr Historical P/E + P/BV Medians
         |-- 9-Point Piotroski F-Score, 10-Point Due Diligence (Banking-Aware) & 0-100 DVM Score
      |
      |-- [Node 2] Bullish Researcher Agent (Growth, Cash Conversion & Valuation Catalysts)
      |-- [Node 3] Bearish & Forensic Auditor Agent (Trend Breakdown, DD Failures & Flows)
      |
      v
[Node 4] Chief Investment Arbiter (Dialectical Synthesis & Actionable Risk Plan)
      |
      v
[Node 5] Deterministic Audit Gate (Verifies Ground-Truth Anchors; 1x Reflection Retry)
      |
      v
Interactive Streamlit Terminal + 5-Page Branded Institutional PDF Report
```

---

## Key Capabilities

- **Institutional Terminal UI:** Emoji-free Streamlit workspace with Bright & Night modes (radial circular wipe transition), live NSE Market Pulse (NIFTY 50, NIFTY BANK, NIFTY IT, INDIA VIX), OHLC candlestick charts, Screener-style financial tables with inline trend sparklines, and dynamic company logos.
- **Deterministic Quantitative Scoring:**
  - **Composite FinGraph DVM Score (0-100):** Weighted Durability (45%), Valuation (30%), and Momentum (25%).
  - **10-Point Institutional Due Diligence Checklist:** Automated pass/fail evaluation with Banking/NBFC sector detection (N/A on manufacturing-only debt/OPM checks).
  - **9-Point Piotroski F-Score & Forensic Red Flags:** Earnings quality (CFO/PAT), leverage trends, interest coverage, and quarterly Promoter/FII/DII ownership flows.
- **5-Page Institutional PDF Report (fpdf2 + matplotlib):** Executive DVM gauges, Price-Volume chart, 6-panel Financial/Balance Sheet/Cashflow grid, SMA/EMA & Pivot Support/Resistance ladder, Due Diligence scorecard, Shareholding analytics, and Bull/Bear/Arbiter memo with dual-logo header branding.
- **Zero-Crash Failover:** Local JSON/CSV caching and graceful Data Unavailable handling across telemetry, fundamentals, and invalid tickers.

---

## Local Setup

```bash
git clone https://github.com/<YOUR_USERNAME>/fingraph-india.git
cd fingraph-india

python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Add your UPSTOX_ACCESS_TOKEN (and optional GOOGLE_API_KEY) inside .env

streamlit run app.py
```

## Run Automated QA Audit

```bash
python tests/qa_audit.py
```

---

## Project Structure

```text
fingraph_system/
├── app.py                              # Institutional Streamlit frontend
├── config.py                           # Secrets bridge (.env / st.secrets) & LLM failover engine
├── assets/logo.png                     # FinGraph brand mark
├── core/
│   ├── compute/metrics_engine.py       # Piotroski, 10-Point DD, CAGR, FII/DII & DVM engine
│   ├── data_engine/
│   │   ├── screener_scraper.py         # Single-pass fundamentals, CAGR & statutory extractor
│   │   ├── upstox_client.py            # OHLCV candles, SMA/EMA matrices & Pivot calculator
│   │   ├── market_pulse.py             # NSE index pulse & Recent Coverage scanner
│   │   └── logo_fetcher.py             # Dynamic NSE company logo fetcher & normalizer
│   ├── graph/                          # LangGraph ResearchState, 5 Nodes & Cyclic Workflow
│   ├── parser/pdf_processor.py         # Statutory filing fallback parser
│   └── report/pdf_generator.py         # 5-Page high-DPI institutional PDF builder
└── tests/qa_audit.py                   # Multi-sector deterministic QA & security audit suite
```

*Disclaimer: Built strictly for academic, educational, and quantitative research purposes. Not SEBI-registered investment advice.*
