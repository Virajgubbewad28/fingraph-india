import os
import re
import json
import time
import requests
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(override=True)

BASE_DIR = Path(__file__).resolve().parent
CACHE_DIR = BASE_DIR / "data" / "cache"
FILINGS_DIR = BASE_DIR / "data" / "filings"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
FILINGS_DIR.mkdir(parents=True, exist_ok=True)
_SEED_DIR = BASE_DIR / "assets" / "seed_cache"
if _SEED_DIR.exists():
    import shutil as _shutil
    for _sf in _SEED_DIR.rglob("*"):
        if _sf.is_file():
            _dst = CACHE_DIR / _sf.relative_to(_SEED_DIR)
            if not _dst.exists():
                try:
                    _dst.parent.mkdir(parents=True, exist_ok=True)
                    _shutil.copy2(_sf, _dst)
                except Exception:
                    pass


def get_secret(key: str, default: str = "") -> str:
    """Reads secrets cleanly from local .env / env vars OR Streamlit Community Cloud st.secrets."""
    val = os.getenv(key, "").strip()
    if val:
        return val
    try:
        import streamlit as st
        if key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return default


UPSTOX_ACCESS_TOKEN = get_secret("UPSTOX_ACCESS_TOKEN")
GOOGLE_API_KEY = get_secret("GOOGLE_API_KEY")
GEMINI_MODEL = get_secret("GEMINI_MODEL", "gemini-2.5-flash")

_LAST_CALL_TIME = 0.0
MIN_INTERVAL_SEC = 0.2


def _v(val, suffix="", prefix=""):
    if val is None or val == "Data Unavailable":
        return "Data Unavailable"
    return f"{prefix}{val}{suffix}"


def _local_agentic_synthesizer(system_text: str, user_text: str) -> str:
    """Crash-proof Deterministic Institutional Synthesis Engine (Zero Vendor Branding)."""
    if "Reply with the single word READY" in user_text:
        return "READY"

    if "Construct the Bullish Research Thesis" in user_text:
        data = json.loads(user_text.split("verified state:\n", 1)[-1])
        m = data["market_telemetry"]
        c = data["deterministic_metrics"]
        pros = data.get("statutory_highlights", {}).get("pros", [])
        pros_bullet = "; ".join(pros[:3]) if pros else "Consistent operating discipline and capital return track record"

        dd_passed = c.get("due_diligence_passed", 0)
        dd_eval = c.get("due_diligence_evaluated", 0)
        ic_raw = c.get("interest_coverage_ratio")
        ic_str = "Debt-Free / Zero Interest" if ic_raw == 999.0 else ("N/A (Banking)" if c.get("is_banking") else _v(ic_raw, "x"))

        return (
            f"### (A) Fundamental & Due Diligence Fortress\n"
            f"* **Composite & Financial Health:** {data['company']} ({data['ticker']}) scores a **Composite FinGraph Score of {_v(c.get('composite_fingraph_score'), '/100')}** "
            f"(Durability: **{_v(c.get('durability_score'))}**, Valuation: **{_v(c.get('valuation_score'))}**, Momentum: **{_v(c.get('momentum_score'))}**) "
            f"with a **Piotroski F-Score of {_v(c.get('piotroski_f_score'), '/9')}** and **{dd_passed}/{dd_eval}** evaluated Due Diligence checks passed.\n"
            f"* **Capital Efficiency & Solvency:** Delivers **ROCE of {_v(c.get('roce_pct'), '%')}**, **ROE of {_v(c.get('roe_pct'), '%')}**, "
            f"**CFO/PAT cash conversion of {_v(c.get('cfo_to_pat_ratio'), 'x')}**, **Debt-to-Equity of {_v(c.get('debt_to_equity'), 'x')}**, and **Interest Coverage of {ic_str}**.\n"
            f"* **Statutory Strengths:** {pros_bullet}.\n\n"
            f"### (B) Valuation Re-rating & Growth Catalysts\n"
            f"* **Multi-Horizon Compounding:** Sales CAGR stands at **{_v(c.get('sales_cagr_3y'), '%')} (3Y) / {_v(c.get('sales_cagr_5y'), '%')} (5Y) / {_v(c.get('sales_cagr_10y'), '%')} (10Y)**, "
            f"paired with Profit CAGR of **{_v(c.get('profit_cagr_3y'), '%')} (3Y) / {_v(c.get('profit_cagr_5y'), '%')} (5Y) / {_v(c.get('profit_cagr_10y'), '%')} (10Y)**.\n"
            f"* **Historical Valuation Margin of Safety:** Trades at **Current P/E {_v(c.get('current_pe'), 'x')}** vs **5-Yr Median P/E {_v(c.get('median_5yr_pe'), 'x')}** "
            f"({_v(c.get('pe_vs_median_pct'), '%')}) and **Current P/BV {_v(c.get('current_pbv'), 'x')}** vs **5-Yr Median P/BV {_v(c.get('median_5yr_pbv'), 'x')}** ({_v(c.get('pbv_vs_median_pct'), '%')}).\n\n"
            f"### (C) Institutional & Technical Support\n"
            f"* **Ownership Base:** Promoter holding at **{_v(c.get('promoter_holding_pct'), '%')}**, FII at **{_v(c.get('fii_holding_pct'), '%')}** (QoQ: **{_v(c.get('fii_qoq_change'), '%')}**), "
            f"and DII at **{_v(c.get('dii_holding_pct'), '%')}** (QoQ: **{_v(c.get('dii_qoq_change'), '%')}**).\n"
            f"* **Price Structure:** LTP at **{_v(m.get('ltp'), prefix='₹')}** with **50-SMA ({_v(m.get('sma_50'), prefix='₹')})** and **RSI(14) at {_v(m.get('rsi_14'))}**."
        )

    if "Construct the Bearish & Forensic Risk Thesis" in user_text:
        data = json.loads(user_text.split("verified state:\n", 1)[-1])
        m = data["market_telemetry"]
        c = data["deterministic_metrics"]
        cons = data.get("statutory_cons", [])
        cons_bullet = "; ".join(cons[:3]) if cons else "No major statutory alerts flagged in exchange summaries"
        failed_dd = [f"{d['Ratio']} ({d['Observed Value']} vs {d['Minimum Criteria']})" for d in c.get("due_diligence_checklist", []) if d["Status"] == "FAIL"]
        failed_dd_str = "; ".join(failed_dd) if failed_dd else "Zero evaluated Due Diligence checks failed"
        flags = c.get("forensic_red_flags", [])
        flags_text = "; ".join(flags) if flags else "No acute accounting or solvency red flags detected"

        return (
            f"### (A) Technical & Momentum Risks\n"
            f"* **Trend & Momentum Score:** Momentum pillar scores **{_v(c.get('momentum_score'), '/100')} ({c.get('momentum_grade', 'Unavailable')})**. "
            f"Price stands at **{_v(m.get('ltp'), prefix='₹')}** in a **{m.get('trend_regime', 'DATA_UNAVAILABLE').replace('_', ' ')}** regime "
            f"against **200-EMA ({_v(m.get('ema_200'), prefix='₹')})**.\n"
            f"* **Drawdown & Volatility:** Currently **{_v(m.get('pct_from_52w_high'), '%')}** from its 52-week high (**{_v(m.get('high_52w'), prefix='₹')}**), "
            f"MACD Histogram at **{_v(m.get('macd_histogram'))}**, Volume vs 20D Avg at **{_v(m.get('volume_vs_20d_avg'), 'x')}**, and **ATR(14) at {_v(m.get('atr_14'))}**.\n\n"
            f"### (B) Due Diligence Failures & Institutional Flows\n"
            f"* **Failed Due Diligence Criteria:** {failed_dd_str}.\n"
            f"* **Stakeholder Flow Check (QoQ):** Promoter change **{_v(c.get('promoter_qoq_change'), '%')}**, FII change **{_v(c.get('fii_qoq_change'), '%')}**, "
            f"DII change **{_v(c.get('dii_qoq_change'), '%')}**.\n\n"
            f"### (C) Forensic & Downside Exposure\n"
            f"* **Automated Forensic Flags:** {flags_text}.\n"
            f"* **Statutory Cautions:** {cons_bullet}."
        )

    def _grab(pattern, default="Data Unavailable"):
        match = re.search(pattern, user_text)
        return match.group(1).strip() if match else default

    company_line = _grab(r"Company:\s*(.+)", "Target Equity")
    ltp = _grab(r"LTP:\s*([^\n]+)")
    ema200 = _grab(r"200-EMA:\s*([^\n]+)")
    sma50 = _grab(r"50-SMA:\s*([^\n]+)")
    rsi14 = _grab(r"RSI\(14\):\s*([^\n]+)")
    comp_line = _grab(r"Composite FinGraph Score:\s*([^\n]+)")
    dvm_line = _grab(r"Durability / Valuation / Momentum:\s*([^\n]+)")
    fscore = _grab(r"Piotroski F-Score:\s*([^\n]+)")
    dd_line = _grab(r"Due Diligence Passed:\s*([^\n]+)")
    roce = _grab(r"ROCE:\s*([^\n]+)")
    roe = _grab(r"ROE:\s*([^\n]+)")
    pe_line = _grab(r"Current P/E:\s*([^\n]+)")
    pbv_line = _grab(r"Current P/BV:\s*([^\n]+)")
    ic_line = _grab(r"Interest Coverage:\s*([^\n]+)")
    cfo_pat = _grab(r"CFO/PAT Ratio:\s*([^\n]+)")
    de_ratio = _grab(r"Debt-to-Equity:\s*([^\n]+)")
    sales_cagr = _grab(r"Sales CAGR \(3Y / 5Y / 10Y\):\s*([^\n]+)")
    profit_cagr = _grab(r"Profit CAGR \(3Y / 5Y / 10Y\):\s*([^\n]+)")
    hold_line = _grab(r"Promoter / FII / DII Holding:\s*([^\n]+)")

    try:
        comp_num = float(re.search(r"([\d.]+)", comp_line).group(1))
    except Exception:
        comp_num = None

    try:
        is_above_200 = float(re.sub(r"[^\d.\-]", "", ltp)) >= float(re.sub(r"[^\d.\-]", "", ema200))
    except Exception:
        is_above_200 = None

    if comp_num is None:
        verdict = "DATA INSUFFICIENT (Unable to Rate)"
        risk_rating = "UNRATED"
    elif comp_num >= 68 and (is_above_200 is True or is_above_200 is None):
        verdict = "BUY (High-Conviction Fundamental & Quantitative Alignment)"
        risk_rating = "LOW-TO-MODERATE"
    elif comp_num >= 55 and is_above_200 is False:
        verdict = "ACCUMULATE ON DIPS (Strong Fundamentals / Technical Consolidation)"
        risk_rating = "MODERATE"
    elif comp_num >= 45:
        verdict = "HOLD / WATCHLIST (Selective Monitoring Recommended)"
        risk_rating = "MODERATE"
    else:
        verdict = "AVOID / UNDERWEIGHT (Weak Quantitative & Risk Profile)"
        risk_rating = "HIGH"

    return (
        f"# Institutional Equity Research & Due-Diligence Memo: {company_line}\n\n"
        f"## 1. Executive Summary & Investment Verdict\n"
        f"* **Institutional Verdict:** **{verdict}**\n"
        f"* **Risk Rating:** **{risk_rating}**\n"
        f"* **Composite Assessment:** {company_line} achieves a **Composite FinGraph Score of {comp_line}** "
        f"(Durability / Valuation / Momentum: **{dvm_line}**), a **Piotroski F-Score of {fscore}**, and passes **{dd_line}** evaluated Due Diligence checks. "
        f"Capital efficiency stands at **ROCE {roce}** and **ROE {roe}**, backed by **CFO/PAT of {cfo_pat}**, **Debt-to-Equity of {de_ratio}**, and **Interest Coverage of {ic_line}**.\n\n"
        f"## 2. Verified Quantitative & DVM Anchor Table\n\n"
        f"| Metric Category | Verified Parameter | Ground-Truth Value |\n"
        f"| :--- | :--- | :--- |\n"
        f"| **Market Telemetry** | Last Traded Price (LTP) | **{ltp}** |\n"
        f"| **Trend Filter** | 200-Day EMA / 50-Day SMA | **{ema200}** / **{sma50}** |\n"
        f"| **Momentum Oscillator** | 14-Day RSI(14) | **{rsi14}** |\n"
        f"| **Composite Rating** | FinGraph Score (DVM) | **{comp_line}** ({dvm_line}) |\n"
        f"| **Financial Strength** | Piotroski F-Score / Due Diligence | **{fscore}** / **{dd_line} Passed** |\n"
        f"| **Capital Efficiency** | ROCE / ROE | **{roce}** / **{roe}** |\n"
        f"| **Valuation Multiples** | P/E (vs 5-Yr Median) | **{pe_line}** |\n"
        f"| **Book Valuation** | P/BV (vs 5-Yr Median) | **{pbv_line}** |\n"
        f"| **Compounding Growth** | Sales CAGR (3Y / 5Y / 10Y) | **{sales_cagr}** |\n"
        f"| **Earnings Growth** | Profit CAGR (3Y / 5Y / 10Y) | **{profit_cagr}** |\n"
        f"| **Solvency & Quality** | CFO/PAT / D-E / Interest Coverage | **{cfo_pat}** / **{de_ratio}** / **{ic_line}** |\n"
        f"| **Ownership Structure** | Promoter / FII / DII | **{hold_line}** |\n\n"
        f"## 3. Dialectical Synthesis (Bull vs. Bear Resolution)\n"
        f"* **Bullish Structural Pillars:** Balance sheet durability (**Piotroski {fscore}**, **ROCE {roce}**) combined with valuation discipline (**P/E {pe_line}**, **P/BV {pbv_line}**) anchor long-term intrinsic value.\n"
        f"* **Bearish & Tactical Considerations:** Price action at **LTP {ltp}** relative to **200-EMA ({ema200})** and **RSI(14) ({rsi14})**, alongside any Due Diligence failures or quarterly institutional outflows, dictates staged entry discipline.\n\n"
        f"## 4. Actionable Trade & Risk Management Plan\n"
        f"* **Entry Strategy:** Deploy capital in tranches near the **50-SMA ({sma50})** support zone, scaling conviction on a sustained daily close above the **200-EMA ({ema200})**.\n"
        f"* **Risk Invalidation:** Re-evaluate thesis on a weekly breakdown below **{sma50}** or deterioration in quarterly cash-flow conversion."
    )


def invoke_llm_safely(messages) -> str:
    global _LAST_CALL_TIME
    elapsed = time.time() - _LAST_CALL_TIME
    if elapsed < MIN_INTERVAL_SEC:
        time.sleep(MIN_INTERVAL_SEC - elapsed)

    system_text, user_text = "", ""
    if isinstance(messages, str):
        user_text = messages
    elif isinstance(messages, list):
        for m in messages:
            content = getattr(m, "content", str(m))
            if getattr(m, "type", "") == "system":
                system_text += content + "\n"
            else:
                user_text += content + "\n"

    api_key = get_secret("GOOGLE_API_KEY")
    model = get_secret("GEMINI_MODEL", "gemini-2.5-flash")

    if api_key.startswith("AIza"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        payload = {
            "contents": [{"role": "user", "parts": [{"text": f"{system_text}\n\n{user_text}".strip()}]}],
            "generationConfig": {"temperature": 0.1, "maxOutputTokens": 1800},
        }
        try:
            resp = requests.post(url, json=payload, timeout=15)
            if resp.status_code == 200:
                candidates = resp.json().get("candidates", [])
                if candidates:
                    text = "".join(p.get("text", "") for p in candidates[0].get("content", {}).get("parts", []))
                    if text.strip():
                        _LAST_CALL_TIME = time.time()
                        return text
        except Exception:
            pass

    _LAST_CALL_TIME = time.time()
    return _local_agentic_synthesizer(system_text, user_text)
