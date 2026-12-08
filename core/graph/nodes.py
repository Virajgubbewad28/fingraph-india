import json
from langchain_core.messages import SystemMessage, HumanMessage
from config import invoke_llm_safely
from core.graph.state import ResearchState
from core.data_engine.screener_scraper import fetch_screener_fundamentals
from core.data_engine.upstox_client import compute_technical_telemetry
from core.data_engine.logo_fetcher import fetch_company_logo
from core.compute.metrics_engine import compute_deterministic_metrics
from core.parser.pdf_processor import fetch_statutory_and_concall_context


def _fmt(val, suffix="", prefix=""):
    if val is None or val == "Data Unavailable":
        return "Data Unavailable"
    return f"{prefix}{val}{suffix}"


def data_collection_node(state: ResearchState) -> dict:
    """Node 1: Harvests live telemetry, fundamentals, 10-point Due Diligence & DVM scores safely."""
    ticker = state["ticker"].upper().strip()
    print(f"[Node 1/5] Harvesting telemetry, fundamentals & deterministic math for {ticker}...")

    screener_data = fetch_screener_fundamentals(ticker)
    isin = screener_data["nse_meta"].get("isin")
    company_name = screener_data["nse_meta"].get("name", ticker)

    market_data = compute_technical_telemetry(ticker, isin=isin)
    website_url = screener_data["nse_meta"].get("website")
    market_data["company_logo_path"] = fetch_company_logo(ticker, website_url=website_url)
    computed_metrics = compute_deterministic_metrics(screener_data, market_data=market_data)
    statutory_context = screener_data.get("statutory_context")
    if not statutory_context or not statutory_context.get("available"):
        statutory_context = fetch_statutory_and_concall_context(ticker)

    clean_tables = {
        "top_ratios": screener_data.get("top_ratios", {}),
        "cagr_tables": screener_data.get("cagr_tables", {}),
        "historical_valuation_api": screener_data.get("historical_valuation_api", {}),
        "profit_loss": screener_data.get("profit_loss", {}),
        "balance_sheet": screener_data.get("balance_sheet", {}),
        "cash_flow": screener_data.get("cash_flow", {}),
        "shareholding": screener_data.get("shareholding", {}),
    }

    return {
        "ticker": ticker,
        "company_name": company_name,
        "market_data": market_data,
        "financial_tables": clean_tables,
        "computed_metrics": computed_metrics,
        "statutory_context": statutory_context,
        "revision_count": 0,
    }


def bull_analyst_node(state: ResearchState) -> dict:
    """Node 2: Bullish Researcher builds an evidence-backed growth and valuation thesis."""
    print(f"[Node 2/5] Running Bullish Researcher Agent for {state['ticker']}...")

    system_prompt = (
        "You are a Senior Institutional Bullish Equity Researcher at an Indian investment desk. "
        "Build a rigorous, data-backed BUY/ACCUMULATE case for the target NSE stock.\n"
        "STRICT RULES:\n"
        "1. NEVER invent numbers. Use ONLY the exact values provided. If any metric is null/unavailable, state 'Data Unavailable'.\n"
        "2. Cite the Composite FinGraph DVM Score, Piotroski F-Score, 10-Point Due Diligence pass score, "
        "3Y/5Y/10Y Sales & Profit CAGR, Interest Coverage, ROCE/ROE, CFO/PAT, P/E & P/BV vs 5-Yr Medians, and FII/DII flows.\n"
        "3. Do NOT mention external vendor names like Upstox or Screener.\n"
        "4. Organize into 3 concise sections: (A) Fundamental & Due Diligence Fortress, (B) Valuation & CAGR Catalysts, (C) Institutional & Technical Support."
    )

    m_slim = {k: v for k, v in state["market_data"].items() if k != "chart_series"}
    user_payload = json.dumps({
        "company": state["company_name"],
        "ticker": state["ticker"],
        "market_telemetry": m_slim,
        "deterministic_metrics": state["computed_metrics"],
        "statutory_highlights": {
            "pros": state["statutory_context"].get("screener_pros", []),
        },
    }, indent=2)

    thesis = invoke_llm_safely([
        SystemMessage(content=system_prompt),
        HumanMessage(content=f"Construct the Bullish Research Thesis from this verified state:\n{user_payload}"),
    ])
    return {"bull_thesis": thesis}


def bear_forensic_node(state: ResearchState) -> dict:
    """Node 3: Bearish & Forensic Researcher exposes technical, due-diligence, and governance risks."""
    print(f"[Node 3/5] Running Bearish & Forensic Auditor Agent for {state['ticker']}...")

    system_prompt = (
        "You are a Senior Forensic Equity Analyst & Risk Auditor at an Indian institutional desk. "
        "Expose every failed Due Diligence check, technical breakdown, institutional outflow, and valuation risk.\n"
        "STRICT RULES:\n"
        "1. Use ONLY exact values provided. If any feed is unavailable, explicitly flag 'Data Unavailable' without inventing figures.\n"
        "2. Highlight every FAILED item from the 10-Point Due Diligence Checklist, Promoter/FII/DII QoQ selling, "
        "weak Momentum score, price below 200-EMA, negative MACD, or sluggish 3Y/5Y/10Y growth.\n"
        "3. Do NOT mention external vendor names like Upstox or Screener.\n"
        "4. Organize into 3 concise sections: (A) Technical & Momentum Risks, (B) Due Diligence Failures & Institutional Outflows, (C) Forensic & Downside Exposure."
    )

    m_slim = {k: v for k, v in state["market_data"].items() if k != "chart_series"}
    user_payload = json.dumps({
        "company": state["company_name"],
        "ticker": state["ticker"],
        "market_telemetry": m_slim,
        "deterministic_metrics": state["computed_metrics"],
        "statutory_cons": state["statutory_context"].get("screener_cons", []),
    }, indent=2)

    thesis = invoke_llm_safely([
        SystemMessage(content=system_prompt),
        HumanMessage(content=f"Construct the Bearish & Forensic Risk Thesis from this verified state:\n{user_payload}"),
    ])
    return {"bear_thesis": thesis}


def arbiter_synthesizer_node(state: ResearchState) -> dict:
    """Node 4: Chief Investment Arbiter resolves the debate into an institutional research memo."""
    rev = state.get("revision_count", 0)
    print(f"[Node 4/5] Running Chief Investment Arbiter Node (Revision {rev})...")

    correction_note = ""
    if state.get("audit_discrepancies"):
        correction_note = (
            "\n\nAUDIT CORRECTION REQUIRED: Ensure these exact verified values appear verbatim:\n"
            + "\n".join(f"- {d}" for d in state["audit_discrepancies"])
        )

    m = state["market_data"]
    c = state["computed_metrics"]

    ic_raw = c.get("interest_coverage_ratio")
    ic_disp_anchor = "Debt-Free" if ic_raw == 999.0 else ("N/A (Bank)" if c.get("is_banking") else _fmt(ic_raw, "x"))

    mandatory_anchor_block = (
        f"MANDATORY VERIFIED METRICS (USE EXACT VALUES; DO NOT MENTION VENDOR NAMES):\n"
        f"- LTP: {_fmt(m.get('ltp'))}\n"
        f"- 200-EMA: {_fmt(m.get('ema_200'))}\n"
        f"- 50-SMA: {_fmt(m.get('sma_50'))}\n"
        f"- RSI(14): {_fmt(m.get('rsi_14'))}\n"
        f"- Composite FinGraph Score: {_fmt(c.get('composite_fingraph_score'), '/100')} (DVM: {c.get('dvm_code', '---')})\n"
        f"- Durability / Valuation / Momentum: {_fmt(c.get('durability_score'))} / {_fmt(c.get('valuation_score'))} / {_fmt(c.get('momentum_score'))}\n"
        f"- Piotroski F-Score: {_fmt(c.get('piotroski_f_score'), '/9')}\n"
        f"- Due Diligence Passed: {c.get('due_diligence_passed', 0)}/{c.get('due_diligence_evaluated', 0)}\n"
        f"- ROCE: {_fmt(c.get('roce_pct'), '%')}\n"
        f"- ROE: {_fmt(c.get('roe_pct'), '%')}\n"
        f"- Current P/E: {_fmt(c.get('current_pe'), 'x')} (5-Yr Median P/E: {_fmt(c.get('median_5yr_pe'), 'x')})\n"
        f"- Current P/BV: {_fmt(c.get('current_pbv'), 'x')} (5-Yr Median P/BV: {_fmt(c.get('median_5yr_pbv'), 'x')})\n"
        f"- Interest Coverage: {ic_disp_anchor}\n"
        f"- CFO/PAT Ratio: {_fmt(c.get('cfo_to_pat_ratio'), 'x')}\n"
        f"- Debt-to-Equity: {_fmt(c.get('debt_to_equity'), 'x')}\n"
        f"- Sales CAGR (3Y / 5Y / 10Y): {_fmt(c.get('sales_cagr_3y'), '%')} / {_fmt(c.get('sales_cagr_5y'), '%')} / {_fmt(c.get('sales_cagr_10y'), '%')}\n"
        f"- Profit CAGR (3Y / 5Y / 10Y): {_fmt(c.get('profit_cagr_3y'), '%')} / {_fmt(c.get('profit_cagr_5y'), '%')} / {_fmt(c.get('profit_cagr_10y'), '%')}\n"
        f"- Promoter / FII / DII Holding: {_fmt(c.get('promoter_holding_pct'), '%')} / {_fmt(c.get('fii_holding_pct'), '%')} / {_fmt(c.get('dii_holding_pct'), '%')}"
    )

    system_prompt = (
        "You are the Chief Investment Officer (Arbiter) at an Indian institutional equity research desk. "
        "Synthesize the Bullish and Bearish arguments into an executive Institutional Equity Research & Due-Diligence Memo.\n"
        "NEVER mention internal data vendors (Upstox, Screener). Include:\n"
        "1. Executive Summary & Verdict (BUY / ACCUMULATE ON DIPS / HOLD / AVOID) with Risk Rating\n"
        "2. Verified Quantitative & DVM Anchor Table (Markdown table citing all mandatory metrics)\n"
        "3. Dialectical Synthesis (Bull Quality & Value vs. Bear Due Diligence & Momentum Risks)\n"
        "4. Actionable Trade & Risk Management Plan"
        + correction_note
    )

    user_content = (
        f"Company: {state['company_name']} ({state['ticker']})\n\n"
        f"{mandatory_anchor_block}\n\n"
        f"--- BULLISH RESEARCHER THESIS ---\n{state['bull_thesis']}\n\n"
        f"--- BEARISH FORENSIC THESIS ---\n{state['bear_thesis']}"
    )

    memo = invoke_llm_safely([
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_content),
    ])

    return {
        "final_memo": memo,
        "revision_count": rev + 1,
    }


def deterministic_audit_node(state: ResearchState) -> dict:
    """Node 5: Silent Deterministic Audit Gate verifying available ground-truth anchors."""
    print("[Node 5/5] Running Deterministic Audit Gate...")
    memo = state.get("final_memo", "")
    m = state["market_data"]
    c = state["computed_metrics"]

    raw_anchors = {
        "LTP": m.get("ltp"),
        "200-EMA": m.get("ema_200"),
        "RSI(14)": m.get("rsi_14"),
        "Piotroski F-Score": f"{c['piotroski_f_score']}/9" if c.get("piotroski_f_score") is not None else None,
        "Composite Score": c.get("composite_fingraph_score"),
        "ROCE": c.get("roce_pct"),
        "Current P/E": c.get("current_pe"),
    }

    memo_normalized = memo.replace(",", "")
    discrepancies = []

    for label, val in raw_anchors.items():
        if val is None or val == "Data Unavailable":
            continue
        val_str = str(val)
        alt_str = str(int(val)) if isinstance(val, float) and val.is_integer() else val_str
        if val_str not in memo_normalized and alt_str not in memo_normalized:
            discrepancies.append(f"Missing anchor for {label}: expected '{val}'")

    audit_passed = len(discrepancies) == 0
    return {
        "audit_passed": audit_passed,
        "audit_discrepancies": discrepancies,
    }
