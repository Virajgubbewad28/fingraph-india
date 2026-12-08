# FinGraph-India — Project Knowledge Transfer (KT) & Engineering Spec

## 1. Academic & Project Metadata
- **Project Title:** Autonomous Multi-Agent System for Equity Research and Due Diligence Using LangGraph and Market Telemetry
- **Approved Base Paper:** *TradingAgents: Multi-Agents LLM Financial Trading Framework* (arXiv:2412.20138v7, UCLA / MIT / Tauric Research)
- **Environment:** macOS (Apple Silicon) | Python 3.14 (`venv`) | Zero-Cost Stack
- **Core Design Invariant:** **100% Deterministic Quantitative Compute.** All financial ratios, scores, technical indicators, and audit verifications execute strictly in Python/Pandas—never inside an LLM prompt.

---

## 2. Current Production File Map (Completed & Verified)

| File Path | Status | Responsibility & Key Engineering Notes |
| :--- | :--- | :--- |
| `.env` | Active (Git-Ignored) | Holds `GOOGLE_API_KEY` and `UPSTOX_ACCESS_TOKEN` (expires 3:30 AM IST daily). |
| `config.py` | Verified | Hybrid Direct-REST Gemini client (`requests`, bypasses `httpx2` macOS socket hang) + Deterministic Institutional Failover Engine. |
| `core/data_engine/screener_scraper.py` | Verified | Resolves official NSE ISIN via `nsearchives.nseindia.com/content/equities/EQUITY_L.csv`; scrapes Screener HTML via `lxml`; hits hidden `/api/company/{id}/chart/` endpoint for 5-Yr Median P/E & PBV. |
| `core/data_engine/upstox_client.py` | Verified | Fetches 400-day daily OHLCV candles from Upstox API v2 using `NSE_EQ|{ISIN}`; computes RSI(14), SMA(20/50), EMA(200), Bollinger Bands, MACD, ATR(14), and Volume Ratio in Pandas. |
| `core/data_engine/market_scanner.py` | Verified | Chartink CSRF-token session scraper scanning NSE for tight 5/20/50/100/200 SMA consolidation candidates. |
| `core/compute/metrics_engine.py` | Verified | Deterministic 9-point Piotroski F-Score, CFO/PAT earnings quality, Debt-to-Equity, 5-Yr Median P/E discount, Promoter holding change, and automated Forensic Red Flags. |
| `core/parser/pdf_processor.py` | Verified | `pdfplumber` local PDF text extractor (`data/filings/{TICKER}.pdf`) + Screener statutory pros, cons, credit ratings, and filing links. |
| `core/graph/state.py` | Verified | Typed `ResearchState` schema shared across all LangGraph nodes. |
| `core/graph/nodes.py` | Verified | 5 nodes: `data_collector` -> `bull_analyst` -> `bear_forensic` -> `arbiter_synthesizer` -> `audit_gate` (Regex ground-truth anchor verification). |
| `core/graph/workflow.py` | Verified | Compiled cyclic `StateGraph` with conditional reflection loop (`route_after_audit`, max 1 self-correction retry). |
| `app.py` | Running (v1) | Streamlit UI with sidebar controls, PDF uploader, Chartink scanner, metric ribbon, and 4 report tabs. |

---

## 3. Pending Production Milestones (Phase 2 & 3)
1. **Frontend Overhaul (`app.py`):** Custom UI layout, interactive charts, and user-specified enhancements *(awaiting exact UI specs)*.
2. **Data Resilience & Caching (`data/cache/`):**
   - Return full historical OHLCV DataFrame from `upstox_client.py` for candlestick/EMA plotting.
   - Auto-cache Upstox & Screener payloads to disk so the deployed app never breaks if the daily Upstox token expires or Screener throttles requests.
   - Banking/NBFC edge-case handling in `metrics_engine.py` (where Screener uses `Financing Profit` / `Deposits` instead of `OPM %` / `Sales`).
3. **Trendlyne-Grade PDF Report Engine (`core/report/pdf_generator.py`):**
   - High-DPI embedded charts (Price + 50-SMA + 200-EMA + Bollinger Bands; 5-Yr Revenue/PAT/OPM; Shareholding + Piotroski Scorecard).
   - Institutional header, verdict badge, 52W price gauge, Bull vs. Bear callout boxes, audited anchor table, and downloadable `.pdf` button in `app.py`.
4. **Full Code Review & QA Pass:** Line-by-line audit of every `.py` file, zero hardcoded paths/secrets, deterministic edge-case tests across IT, Banking, FMCG, and Small-Cap stocks, cleanup of `test_step*.py` into `tests/`.
5. **GitHub & Streamlit Community Cloud Deployment:** `.gitignore`, pinned `requirements.txt`, architecture `README.md`, secrets setup, and live URL verification.

---

## 4. Phase 2A Changelog (Completed)
- **Frontend Cleanups:** Removed PDF uploader, Chartink scanner, Inference Mode/Base Paper info card, subtitle caption, vendor branding (`Upstox`/`Screener`), and Audit Gate UI banner.
- **Deterministic Upgrades:** Added 10-Point Due Diligence Checklist (OPM >20%, Stable EPS, D/E <1, ROE >15%, ROCE >15%, Net Profit >=2x Interest, No QoQ decrease in Promoter/FII/DII, Positive CFO, Increasing Balance Sheet, 10Y Sales & Profit CAGR >10%), 3Y/5Y/10Y CAGR, FII/DII QoQ flows, Interest Coverage, P/BV vs 5-Yr Median PBV, and Trendlyne-style 0–100 DVM Composite FinGraph Score.
- **Zero-Crash Failover:** Local JSON/CSV caching and clean `"Data Unavailable"` responses across telemetry, fundamentals, and statutory modules.

---

## 5. End-of-Day Handover Log (Completed — Ready for Final QA & Deployment)

### Completed Today
1. **5-Node LangGraph Pipeline & Zero-Crash Failover (`config.py`, `core/graph/nodes.py`):**
   - Bypassed `httpx2` timeout hangs via Direct-REST + Deterministic Institutional Failover Engine.
   - Stripped all vendor branding (`Upstox`/`Screener`) from UI, memos, and PDF outputs.
2. **Expanded Deterministic Quant Engine (`core/compute/metrics_engine.py`, `core/data_engine/upstox_client.py`):**
   - Implemented 10-Point Institutional Due Diligence Checklist, 9-Point Piotroski F-Score, Trendlyne-style 0–100 DVM (Durability / Valuation / Momentum) Composite Score, 3Y/5Y/10Y Sales & Profit CAGR, FII/DII QoQ flows, Interest Coverage, P/BV vs 5-Yr Median, SMA/EMA (5/10/20/50/100/200) matrices, and Classic Pivot Levels (`R3`–`S3`).
   - Added OHLC candlestick series + local CSV/JSON disk caching (`data/cache/`).
3. **5-Page Institutional PDF Report (`core/report/pdf_generator.py`):**
   - Embedded high-DPI DVM zone bars, Price-Volume chart, 52W slider, 6-panel Financial/Balance Sheet/Cashflow grid, 5-Yr summary table, fixed Pivot Ladder (zero clipping/overlap), 10-Point Due Diligence table, Shareholding breakdown, and Bull/Bear/Arbiter memo.
   - Dual-logo header: FinGraph logo (`assets/logo.png`) + dynamically fetched & normalized company logo (`data/cache/logos/{SYMBOL}.png`).
4. **Institutional Frontend Overhaul (`app.py`, `core/data_engine/market_pulse.py`, `core/data_engine/logo_fetcher.py`):**
   - 100% emoji-free UI with Royal Blue accent palette, slim sidebar rail, permanently visible reopen button, and single-click Moon/Sun circular radial wipe theme toggle (Bright & Night modes).
   - Hybrid Home Desk: Live NSE Market Pulse (`NIFTY 50`, `NIFTY BANK`, `NIFTY IT`, `INDIA VIX`), centered logo/search bar, sector quick-picks, and Recent Coverage Desk with company logos.
   - Screener-style HTML financial tables with inline sparklines, OHLC Plotly candlesticks, single top-right PDF Export button, and fixed Bright Mode Plotly contrast (`theme=None`).

### Tomorrow's Final Sprint Checklist
1. Verify Bright Mode Plotly charts (`Candlestick`, `Revenue/Profit`, `CAGR`) render with crisp dark labels.
2. **Full Production Code Review & Deterministic QA Audit:** Audit every `.py` file line-by-line, stress-test Banking (`HDFCBANK`), IT (`TCS`/`INFY`), Defence (`BEL`), FMCG (`ITC`), and invalid tickers for zero crashes and 100% numerical integrity.
3. **Repository Hygiene:** Move/clean temporary `test_step*.py` scripts, freeze `requirements.txt`, verify `.gitignore` blocks `.env` and `data/cache/`, and write institutional `README.md`.
4. **GitHub Push & Streamlit Community Cloud Deployment:** Push clean repo and deploy live URL with encrypted Secrets.
