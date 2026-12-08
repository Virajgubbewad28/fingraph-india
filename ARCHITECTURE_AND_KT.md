# FinGraph-India — Architecture, Bug Report & AI Knowledge Transfer (KT)

> **Purpose:** Self-contained engineering handover for `Virajgubbewad28/fingraph-india`. Feed this file to any AI assistant in a fresh chat to resume development, debugging, or feature upgrades with full architectural context.
> **Last Updated:** December 8, 2026
> **Status:** Live on Streamlit Community Cloud with Google OIDC Auth, Neon PostgreSQL persistence, seeded NSE/logo cold-boot hydration, live Upstox telemetry, and single-pass UI callbacks/fragments.

---

## 1. Project Identity & Environments

| Layer | Details |
| :--- | :--- |
| **App Name** | FinGraph-India (Institutional-Grade Indian Equity Research Terminal) |
| **GitHub Repo** | `Virajgubbewad28/fingraph-india` (Public — **NEVER commit real secrets**) |
| **Local Workspace** | `/Users/viraj/fingraph_production` (macOS, Python `venv`) |
| **Live Production URL** | `https://fingraph-india.streamlit.app` |
| **Database** | Neon Serverless PostgreSQL (Pooled connection string, `sslmode=require`, Asia Pacific – Singapore) |
| **Authentication** | Native Streamlit OIDC (`st.login("google")` / `st.logout()` via `Authlib>=1.3.2`) + Guest Mode fallback |
| **Google Cloud Project** | `fingraph-india` -> Google Auth Platform -> Web Client `FinGraph-India Streamlit` (External / Published) |

---

## 2. System Architecture & Directory Map

~~~text
fingraph_production/
├── app.py                              # Main Streamlit app: sidebar, Market Pulse, LangGraph trigger, tabs, PDF export
├── config.py                           # BASE_DIR, CACHE_DIR, get_secret(), recursive cold-boot seed hydration
├── requirements.txt                    # Includes psycopg2-binary>=2.9.9 and Authlib>=1.3.2
├── assets/
│   ├── logo.{png,jpg,jpeg}             # Brand logo
│   └── seed_cache/                     # Committed cold-boot seed data hydrated into data/cache/ on startup
│       ├── nse_equity_master.csv       # Full NSE equity master (~2,000 stocks, SYMBOL + ISIN + NAME)
│       ├── *_ohlcv.csv                 # Pre-seeded OHLCV history (HAL, TCS, INFY, HDFCBANK, BEL, ITC, etc.)
│       └── logos/                      # Pre-seeded PNG/SVG logos (BEL, HAL, HDFCBANK, INFY, ITC, ONGC, RELIANCE, TCS)
├── core/
│   ├── db.py                           # Neon Postgres layer (user_watchlists + equity_reports_cache)
│   ├── watchlist.py                    # 3-tier Watchlist store (0ms RAM -> Neon Postgres -> local JSON)
│   ├── security.py                     # sanitize_ticker(), safe_cache_path(), check_rate_limit()
│   ├── data_engine/
│   │   ├── upstox_client.py            # Upstox historical/live OHLCV + technicals + 4-step ISIN fallback
│   │   ├── screener_scraper.py         # verify_nse_symbol() + 5Y P&L, Balance Sheet, Cash Flow, Shareholding
│   │   ├── logo_fetcher.py             # KNOWN_ISINS fast-path + jsDelivr logo fetch + Pillow margin trim
│   │   └── market_pulse.py             # Live NIFTY 50, NIFTY BANK, NIFTY IT, INDIA VIX strip
│   ├── compute/
│   │   └── metrics_engine.py           # Piotroski F-Score (0-9), 10-Point Due Diligence, DVM Rating, Composite Score
│   ├── graph/
│   │   ├── state.py                    # ResearchState TypedDict schema
│   │   ├── nodes.py                    # LangGraph agent nodes (Data -> Compute -> Bull/Bear -> Arbiter -> Audit Gate)
│   │   └── workflow.py                 # build_research_graph()
│   ├── parser/
│   │   └── pdf_processor.py            # Concall / statutory PDF text processing
│   └── report/
│       ├── pdf_generator.py            # 5-page institutional PDF report (lazy-loaded via _cached_pdf_bytes)
│       └── pdf_charts.py               # Chart figures embedded in PDF
└── ui/
    ├── landing_auth.py                 # Pre-login Landing Page + split Auth Card (Google OIDC + Guest Mode)
    ├── home_desk.py                    # Hero search, @st.fragment Sector Quick Picks, Watchlist strip, Coverage grid
    └── compare_view.py                 # Side-by-side equity comparison + quick presets
~~~

---

## 3. Core Data Flows & Contracts

### 3.1 `ResearchState` Schema (`core/graph/state.py`)
~~~python
class ResearchState(TypedDict):
    ticker: str
    company_name: str
    market_data: Dict[str, Any]         # Upstox LTP, 200-EMA, 50-SMA, RSI, MACD, ATR, chart_series, telemetry_available
    financial_tables: Dict[str, Any]    # Screener 5Y P&L, Balance Sheet, Cash Flow, Shareholding
    computed_metrics: Dict[str, Any]    # Piotroski F-Score, CFO/PAT, D/E, 5Y Median PE, DVM, fundamentals_available
    statutory_context: Dict[str, Any]   # Filings, Credit Ratings, Pros/Cons, PDF Concall text
    bull_thesis: str
    bear_thesis: str
    final_memo: str
    audit_passed: bool
    audit_discrepancies: List[str]
    revision_count: int
~~~
*Important:* Telemetry lives under `final_state["market_data"]` (never `market_telemetry`).

### 3.2 Neon PostgreSQL Persistence (`core/db.py`)
Auto-creates two tables on first connection (`init_db()`):
1. **`user_watchlists`**: `(user_key TEXT PRIMARY KEY, symbols JSONB NOT NULL, updated_at TIMESTAMPTZ DEFAULT NOW())`
2. **`equity_reports_cache`**: `(ticker TEXT PRIMARY KEY, report_json JSONB NOT NULL, as_of_date TEXT, updated_at TIMESTAMPTZ DEFAULT NOW())`

**Safeguards Built Into `core/db.py`:**
- **NaN-Safe JSONB Sanitizer (`_sanitize_json`)**: Recursively converts `NaN`/`Inf` and NumPy scalars to `None`/native types (`allow_nan=False`) so Postgres JSONB never rejects `chart_series` moving-average `NaN`s.
- **Complete-Report Guardrail**: `db_save_report()` and `db_get_report()` require **both** `market_data.telemetry_available == True` **and** `computed_metrics.fundamentals_available == True` (4-hour cache TTL). Incomplete runs are never cached or served from Neon.
- **Graceful Local Fallback**: If `DATABASE_URL` is unset, `is_db_enabled()` returns `False` and the app falls back to local disk cache (`data/cache/`).

### 3.3 Watchlist 3-Tier Caching (`core/watchlist.py`)
- Keyed by `_clean_user_key(user_key)` -> Google email when logged in, `"guest"` in Guest Mode.
- **Tier 1 (0 ms):** `_WL_MEM_CACHE` in-memory dict (60s TTL) so sidebar/header renders do not hit Postgres on every rerun.
- **Tier 2 (Persistent):** Neon Postgres `user_watchlists`.
- **Tier 3 (Fallback):** `data/cache/watchlist.json`.
- Default watchlist for new users: `["TCS", "INFY", "HDFCBANK", "BEL"]` (max 20 tickers per user).

### 3.4 Cold-Boot Hydration (`config.py`)
Streamlit Community Cloud wipes local disk storage on sleep/redeploy. `config.py` runs a recursive `rglob("*")` copy from `assets/seed_cache/` into `CACHE_DIR` (`data/cache/`) on startup without overwriting newer files, hydrating `nse_equity_master.csv`, `*_ohlcv.csv`, and `logos/*.{png,svg}`.

### 3.5 ISIN & Telemetry Resolution Chain (`core/data_engine/upstox_client.py`)
To survive NSE blocking US-hosted Cloud IPs, `compute_technical_telemetry()` resolves ISIN and OHLCV in strict fallback order:
1. Explicit `isin` parameter (if passed).
2. `verify_nse_symbol(symbol)` reading the seeded 24h-cached `nse_equity_master.csv`.
3. `KNOWN_ISINS` dictionary in `core/data_engine/logo_fetcher.py`.
4. Live Upstox Instrument Search API (`GET https://api.upstox.com/v2/instruments/search?query=<SYM>&exchanges=NSE&segments=EQ`).
5. Historical + live quote via Upstox (`fetch_historical_candles`), falling back directly to local seeded `data/cache/{SYMBOL}_ohlcv.csv` if live API is unreachable.

---

## 4. Cloud Secrets & Google OAuth Setup Reference

### 4.1 Streamlit Cloud Secrets Schema (`Settings -> Secrets`)
*(Store real values ONLY in Streamlit Cloud Secrets or gitignored `.streamlit/secrets.toml`.)*

~~~toml
GOOGLE_API_KEY = "<YOUR_GEMINI_API_KEY>"
UPSTOX_ACCESS_TOKEN = "<YOUR_UPSTOX_ACCESS_TOKEN>"
DATABASE_URL = "postgresql://<user>:<pass>@<neon-pooler-host>/neondb?sslmode=require"

[auth]
redirect_uri = "https://fingraph-india.streamlit.app/oauth2callback"
cookie_secret = "<RANDOM_32_CHAR_URLSAFE_SECRET>"

[auth.google]
client_id = "<YOUR_CLIENT_ID>.apps.googleusercontent.com"
client_secret = "<YOUR_CLIENT_SECRET>"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"
~~~

### 4.2 Google Cloud OAuth Checklist
- **Authorized JavaScript origins:** Either empty or bare domain `https://fingraph-india.streamlit.app` (no path or trailing slash).
- **Authorized redirect URIs:**
  - `https://fingraph-india.streamlit.app/oauth2callback`
  - `http://localhost:8501/oauth2callback` (local dev)
- **Audience:** External, status set to **In production** (Publish app).
- **Note:** `server_metadata_url` is always the fixed Google OpenID endpoint `https://accounts.google.com/.well-known/openid-configuration`.

---

## 5. Bug Report & Resolved Root Causes

| # | Symptom Observed | Root Cause | Permanent Fix Implemented | Files Changed |
| :- | :--- | :--- | :--- | :--- |
| **1** | **20-30s cold-boot freeze** with faded Auth card ghosted on screen before Home Desk appeared | `data/cache/logos/` was not seeded into `assets/seed_cache/`; `logo_fetcher._resolve_isin()` called `verify_nse_symbol()` before `KNOWN_ISINS`, triggering 6 sequential blocking HTTP calls on US Cloud servers | Seeded logos into `assets/seed_cache/logos/`; upgraded `config.py` hydration to `rglob("*")`; checked `KNOWN_ISINS` first (0 ms) in `logo_fetcher.py` | `config.py`, `core/data_engine/logo_fetcher.py`, `assets/seed_cache/logos/` |
| **2** | **`HAL` (and other tickers) showed `Data Unavailable`** for LTP, 200-EMA, RSI, and Momentum on Cloud | NSE blocked `EQUITY_L.csv` downloads from US Cloud IPs; `upstox_client.py` aborted early on `isin=None` before checking `KNOWN_ISINS` or seeded `HAL_ohlcv.csv` | Seeded `assets/seed_cache/nse_equity_master.csv` (~2,000 NSE stocks); added `KNOWN_ISINS` + Upstox `/v2/instruments/search` + local CSV fallback in `upstox_client.py` | `assets/seed_cache/nse_equity_master.csv`, `core/data_engine/upstox_client.py` |
| **3** | **Broken `Data Unavailable` report stuck in Neon for 4 hours** | `core/db.py` previously cached reports if either telemetry or fundamentals existed (`or` condition) | Tightened `db_save_report()` and `db_get_report()` to require `telemetry_available and fundamentals_available`; automatically bypassed stale `HAL` row | `core/db.py` |
| **4** | **Postgres JSONB crash risk on `chart_series` / wrong state key** | Moving average series contain `NaN` (invalid in Postgres JSONB); initial `db.py` checked `market_telemetry` instead of `market_data` | Added recursive `_sanitize_json()` (`NaN`/`Inf` -> `None`, `allow_nan=False`) and aligned `as_of_date` extraction with `market_data` | `core/db.py` |
| **5** | **Google Sign-Out logged user right back in** | Sidebar Sign Out only popped `auth_mode` from `st.session_state` without calling `st.logout()`, so `_try_google_oauth()` still saw `st.user.is_logged_in == True` | Popped `user_email` and invoked `st.logout()` when `auth_mode == "google"` | `app.py` |
| **6** | **Google Cloud rejected callback URI** (`Invalid Origin: URIs must not contain a path`) | Callback URL `/oauth2callback` was pasted into Authorized JavaScript origins instead of Authorized redirect URIs | Moved `https://fingraph-india.streamlit.app/oauth2callback` to Authorized redirect URIs | Google Cloud Console |
| **7** | **Sluggish 1-3s UI lag on every click** | ~20 `if st.button(...): ... st.rerun()` blocks caused double full-script reruns (~1,400 lines) over India <-> US Cloud round-trip | Converted sidebar nav, sidebar search (`on_change`), watchlist buttons, theme toggle, compare presets, and landing/auth buttons to single-pass `on_click` callbacks (`_trigger_analysis(..., rerun=False)` / `st.rerun(scope="app")`); wrapped Sector Quick Picks and Financial Statements in `@st.fragment` | `app.py`, `ui/home_desk.py`, `ui/compare_view.py`, `ui/landing_auth.py` |

---

## 6. Verified Production Baseline (Dec 8, 2026)

- **Google OIDC Login/Logout:** Live in sidebar (`<email> • Sign Out`).
- **Live Telemetry (`HAL`):** Confirmed `As of 2026-12-08`, LTP `Rs. 5,487 (+0.77%)`, 200-EMA `Rs. 4,702.19`, 50-SMA `Rs. 4,918.79`, RSI `73.81`, FinGraph Score `75/100` (`D: 89.2`, `V: 40.0`, `M: 91.4`), Piotroski `7/9`, Due Diligence `9/10`, `AUDIT GATE: VERIFIED`.
- **Neon Watchlist Persistence:** Syncs Watchlist additions/removals under authenticated Google `user_key`.
- **UI Responsiveness:** Sector filter chips and Financial Statement tabs switch locally via `@st.fragment` with zero full-page dim.

---

## 7. Pending Smoke Tests & Recommended Next Roadmap

1. **Immediate Verification Checklist:**
   - Click **Export PDF Report** on Cloud to confirm the lazy 5-page PDF renders and downloads cleanly on Linux.
   - Search an uncached mid-cap NSE ticker (e.g., `SBIN`, `RELIANCE`, `TRENT`) to confirm end-to-end Upstox + Screener + Gemini + Neon caching.
   - Open Neon Console -> **Tables** to verify rows in `user_watchlists` and `equity_reports_cache`.
2. **Future Engineering Upgrades:**
   - **Connection Pooling:** Replace per-call `psycopg2.connect()` in `core/db.py` with a `@st.cache_resource` `psycopg2.pool.SimpleConnectionPool`.
   - **Charts Fragment:** Wrap interactive controls inside `Charts & Technicals` in `@st.fragment` if timeframe/indicator toggles are added.
   - **Upstox Token Lifecycle:** Upstox access tokens expire daily (3:30 AM IST); consider adding a UI badge for `CACHED` vs `LIVE` quotes or an automated token refresh workflow.
   - **Cloud Recent Coverage Feed:** Query `equity_reports_cache` in Neon to display a live "Recently Analyzed Across Cloud" feed on the Home Desk.

---

## 8. Handover Instructions for Future AI Assistants

When assisting with this repository in a new session:
1. **Inspect before patching:** Always read the exact target lines with Python/terminal snippets before editing `app.py` or `ui/*.py`.
2. **Preserve single-pass performance:** Do **not** reintroduce `if st.button(...): ... st.rerun()` patterns; use `on_click` / `on_change` callbacks or `@st.fragment` (and `st.rerun(scope="app")` only when exiting a fragment into full-app navigation).
3. **Respect Neon JSONB rules:** Any new fields added to `ResearchState` must pass through `core/db.py`'s `_sanitize_json()` and must not break the `telemetry_available and fundamentals_available` cache guard.
4. **Never commit secrets:** Keep `.streamlit/secrets.toml` and `.env` gitignored; remind the user to update Streamlit Cloud Secrets manually when adding new env vars.
5. **Compile-check before pushing:** Run `python -m py_compile <modified_files>` before every `git commit && git push origin main`.
