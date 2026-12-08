import re
import pandas as pd


def _find_row(df: pd.DataFrame, keywords: list) -> pd.Series:
    """Matches exact row label first (case-insensitive), then falls back to substring match."""
    if df is None or df.empty:
        return pd.Series(dtype=float)
    for kw in keywords:
        kw_l = kw.lower().strip()
        for idx in df.index:
            if str(idx).lower().strip() == kw_l:
                return pd.to_numeric(df.loc[idx], errors="coerce").dropna()
    for kw in keywords:
        kw_l = kw.lower().strip()
        for idx in df.index:
            if kw_l in str(idx).lower():
                return pd.to_numeric(df.loc[idx], errors="coerce").dropna()
    return pd.Series(dtype=float)


def _extract_float(val):
    if val is None:
        return None
    s = re.sub(r"[^\d.\-]", "", str(val))
    try:
        return float(s) if s not in ("", "-", ".") else None
    except ValueError:
        return None


def _compute_cagr_from_series(series: pd.Series, years: int):
    if series is None or len(series) < years + 1:
        return None
    start_val = float(series.iloc[-(years + 1)])
    end_val = float(series.iloc[-1])
    if start_val <= 0 or end_val <= 0:
        return None
    return round((((end_val / start_val) ** (1.0 / years)) - 1.0) * 100.0, 2)


def _get_cagr(cagr_dict: dict, period_label: str, series: pd.Series, years: int):
    for k, v in cagr_dict.items():
        if period_label.lower() in k.lower():
            return round(float(v), 2)
    return _compute_cagr_from_series(series, years)


def _grade_score(score, good_thresh: float, bad_thresh: float) -> str:
    if score is None:
        return "Unavailable"
    if score >= good_thresh:
        return "Good"
    if score <= bad_thresh:
        return "Weak"
    return "Neutral"


def compute_deterministic_metrics(screener_data: dict, market_data: dict = None) -> dict:
    """
    Computes Piotroski F-Score, 10-Point Due Diligence Checklist, 3Y/5Y/10Y CAGR,
    FII/DII Flows, Interest Coverage, P/BV vs Median, and 0-100 DVM Composite Score.
    Never crashes when any data source is missing.
    """
    market_data = market_data or {}
    fund_available = screener_data.get("available", False)
    raw_dfs = screener_data.get("raw_dfs", {})
    pnl = raw_dfs.get("pnl", pd.DataFrame())
    bs = raw_dfs.get("bs", pd.DataFrame())
    cf = raw_dfs.get("cf", pd.DataFrame())
    sh = raw_dfs.get("sh", pd.DataFrame())
    top_ratios = screener_data.get("top_ratios", {})
    val_api = screener_data.get("historical_valuation_api", {})
    cagr_tables = screener_data.get("cagr_tables", {})

    pnl_annual = (
        pnl[[c for c in pnl.columns if "TTM" not in str(c).upper()]]
        if isinstance(pnl, pd.DataFrame) and not pnl.empty
        else pd.DataFrame()
    )

    is_banking = (
        any("financing profit" in str(i).lower() or "financing margin" in str(i).lower() for i in pnl_annual.index)
        or any("deposits" in str(i).lower() for i in bs.index)
    )
    sales_row = _find_row(pnl_annual, ["Sales", "Revenue", "Interest Earned"])
    op_row = _find_row(pnl_annual, ["Operating Profit", "Financing Profit"])
    opm_row = _find_row(pnl_annual, ["OPM %", "Financing Margin"])
    interest_row = _find_row(pnl_annual, ["Interest"])
    pat_row = _find_row(pnl_annual, ["Net Profit"])
    eps_row = _find_row(pnl_annual, ["EPS in Rs"])

    borrowings_row = _find_row(bs, ["Borrowings"])
    reserves_row = _find_row(bs, ["Reserves"])
    eq_cap_row = _find_row(bs, ["Equity Capital"])
    total_assets_row = _find_row(bs, ["Total Assets"])

    cfo_row = _find_row(cf, ["Cash from Operating Activity"])
    promoter_row = _find_row(sh, ["Promoters"])
    fii_row = _find_row(sh, ["FIIs"])
    dii_row = _find_row(sh, ["DIIs"])

    # --- CORE FUNDAMENTAL VALUES (Safe None if unavailable) ---
    sales_curr = float(sales_row.iloc[-1]) if len(sales_row) >= 1 else None
    sales_prev = float(sales_row.iloc[-2]) if len(sales_row) >= 2 else None
    op_curr = float(op_row.iloc[-1]) if len(op_row) >= 1 else None
    opm_curr = float(opm_row.iloc[-1]) if len(opm_row) >= 1 else None
    opm_prev = float(opm_row.iloc[-2]) if len(opm_row) >= 2 else None
    interest_curr = float(interest_row.iloc[-1]) if len(interest_row) >= 1 else None
    pat_curr = float(pat_row.iloc[-1]) if len(pat_row) >= 1 else None
    pat_prev = float(pat_row.iloc[-2]) if len(pat_row) >= 2 else None
    cfo_curr = float(cfo_row.iloc[-1]) if len(cfo_row) >= 1 else None

    assets_curr = float(total_assets_row.iloc[-1]) if len(total_assets_row) >= 1 else None
    assets_prev = float(total_assets_row.iloc[-2]) if len(total_assets_row) >= 2 else None
    reserves_curr = float(reserves_row.iloc[-1]) if len(reserves_row) >= 1 else None
    reserves_prev = float(reserves_row.iloc[-2]) if len(reserves_row) >= 2 else None
    debt_curr = float(borrowings_row.iloc[-1]) if len(borrowings_row) >= 1 else None
    debt_prev = float(borrowings_row.iloc[-2]) if len(borrowings_row) >= 2 else None
    eq_cap_curr = float(eq_cap_row.iloc[-1]) if len(eq_cap_row) >= 1 else None
    eq_cap_prev = float(eq_cap_row.iloc[-2]) if len(eq_cap_row) >= 2 else None

    total_equity = None
    if eq_cap_curr is not None and reserves_curr is not None:
        total_equity = eq_cap_curr + reserves_curr

    debt_to_equity = (
        round(debt_curr / total_equity, 2)
        if (debt_curr is not None and total_equity is not None and total_equity > 0)
        else None
    )
    cfo_to_pat = (
        round(cfo_curr / pat_curr, 2)
        if (cfo_curr is not None and pat_curr is not None and pat_curr > 0)
        else None
    )

    # --- INTEREST COVERAGE & PAT/INTEREST ---
    interest_coverage = None
    pat_to_interest = None
    if interest_curr is not None:
        if interest_curr <= 0:
            interest_coverage = 999.0 if (op_curr is not None and op_curr > 0) else 0.0
            pat_to_interest = 999.0 if (pat_curr is not None and pat_curr > 0) else 0.0
        else:
            if op_curr is not None:
                interest_coverage = round(op_curr / interest_curr, 2)
            if pat_curr is not None:
                pat_to_interest = round(pat_curr / interest_curr, 2)

    # --- 3Y / 5Y / 10Y SALES & PROFIT CAGR ---
    sg_map = cagr_tables.get("sales_growth", {})
    pg_map = cagr_tables.get("profit_growth", {})
    sales_cagr_3y = _get_cagr(sg_map, "3 Years", sales_row, 3)
    sales_cagr_5y = _get_cagr(sg_map, "5 Years", sales_row, 5)
    sales_cagr_10y = _get_cagr(sg_map, "10 Years", sales_row, 10)
    profit_cagr_3y = _get_cagr(pg_map, "3 Years", pat_row, 3)
    profit_cagr_5y = _get_cagr(pg_map, "5 Years", pat_row, 5)
    profit_cagr_10y = _get_cagr(pg_map, "10 Years", pat_row, 10)

    # --- VALUATION: P/E & P/BV VS 5-YEAR HISTORICAL MEDIANS ---
    current_pe = top_ratios.get("Stock P/E")
    roce_pct = top_ratios.get("ROCE")
    roe_pct = top_ratios.get("ROE")
    book_value = top_ratios.get("Book Value")
    curr_price = market_data.get("ltp") or top_ratios.get("Current Price")

    median_pe = None
    median_pbv = None
    api_pbv = None
    for k, v in val_api.items():
        kl = k.lower()
        if "median pe" in kl:
            median_pe = _extract_float(v)
        elif "median pbv" in kl:
            median_pbv = _extract_float(v)
        elif "price to bv" in kl or "pbv" == kl:
            api_pbv = _extract_float(v)

    current_pbv = api_pbv
    if current_pbv is None and curr_price and book_value and book_value > 0:
        current_pbv = round(float(curr_price) / float(book_value), 2)

    pe_vs_median_pct = (
        round(((current_pe - median_pe) / median_pe) * 100.0, 2)
        if (current_pe and median_pe and median_pe > 0)
        else None
    )
    pbv_vs_median_pct = (
        round(((current_pbv - median_pbv) / median_pbv) * 100.0, 2)
        if (current_pbv and median_pbv and median_pbv > 0)
        else None
    )

    # --- PROMOTER, FII & DII QUARTERLY FLOWS ---
    def _holding_stats(row: pd.Series):
        if len(row) == 0:
            return None, None, None
        curr = round(float(row.iloc[-1]), 2)
        qoq = round(float(row.iloc[-1]) - float(row.iloc[-2]), 2) if len(row) >= 2 else None
        yoy = round(float(row.iloc[-1]) - float(row.iloc[-min(4, len(row))]), 2) if len(row) >= 2 else None
        return curr, qoq, yoy

    prom_curr, prom_qoq, prom_yoy = _holding_stats(promoter_row)
    fii_curr, fii_qoq, fii_yoy = _holding_stats(fii_row)
    dii_curr, dii_qoq, dii_yoy = _holding_stats(dii_row)

    # --- PIOTROSKI F-SCORE (9-POINT DETERMINISTIC) ---
    f_score = 0
    f_score_breakdown = []
    forensic_flags = []
    bull_highlights = []

    if fund_available:
        roa_curr = (pat_curr / assets_curr) * 100 if (pat_curr is not None and assets_curr and assets_curr > 0) else None
        roa_prev = (pat_prev / assets_prev) * 100 if (pat_prev is not None and assets_prev and assets_prev > 0) else None

        if pat_curr is not None and pat_curr > 0:
            f_score += 1
            f_score_breakdown.append("PASS: Positive Net Profit")
        elif pat_curr is not None:
            forensic_flags.append(f"Net loss recorded in latest fiscal year ({pat_curr} Cr)")

        if cfo_curr is not None and cfo_curr > 0:
            f_score += 1
            f_score_breakdown.append("PASS: Positive Operating Cash Flow (CFO)")
        elif cfo_curr is not None:
            forensic_flags.append(f"Negative Operating Cash Flow ({cfo_curr} Cr)")

        if roa_curr is not None and roa_prev is not None and roa_curr >= roa_prev:
            f_score += 1
            f_score_breakdown.append(f"PASS: ROA improved/stable ({roa_prev:.2f}% -> {roa_curr:.2f}%)")

        if cfo_to_pat is not None and cfo_to_pat >= 1.0:
            f_score += 1
            f_score_breakdown.append(f"PASS: High Earnings Quality (CFO/PAT = {cfo_to_pat}x)")
            bull_highlights.append(f"Strong cash conversion with CFO/PAT ratio of {cfo_to_pat}x")
        elif cfo_to_pat is not None and cfo_to_pat < 0.70:
            forensic_flags.append(f"Low cash conversion: CFO/PAT is {cfo_to_pat}x (accrual divergence risk)")

        if debt_curr is not None and debt_prev is not None and assets_curr and assets_prev:
            if (debt_curr / assets_curr) <= (debt_prev / assets_prev):
                f_score += 1
                f_score_breakdown.append("PASS: Leverage ratio decreased or stayed flat YoY")
            elif debt_to_equity is not None and debt_to_equity > 1.0:
                forensic_flags.append(f"Elevated Debt-to-Equity ({debt_to_equity}x) with rising borrowings")

        if debt_to_equity is not None and debt_to_equity < 0.5:
            f_score += 1
            f_score_breakdown.append(f"PASS: Conservative balance sheet (D/E = {debt_to_equity}x)")
            bull_highlights.append(f"Low financial leverage with Debt-to-Equity of {debt_to_equity}x")

        if eq_cap_curr is not None and eq_cap_prev is not None and eq_cap_curr <= eq_cap_prev:
            f_score += 1
            f_score_breakdown.append("PASS: No equity dilution in latest fiscal year")

        if opm_curr is not None and opm_prev is not None:
            if opm_curr >= opm_prev:
                f_score += 1
                f_score_breakdown.append(f"PASS: Operating Margin stable/expanded ({opm_prev}% -> {opm_curr}%)")
            else:
                forensic_flags.append(f"Operating Margin contracted YoY ({opm_prev}% -> {opm_curr}%)")

        if sales_curr is not None and sales_prev is not None and assets_curr and assets_prev:
            if (sales_curr / assets_curr) >= (sales_prev / assets_prev):
                f_score += 1
                f_score_breakdown.append("PASS: Asset turnover efficiency improved/stable YoY")

        if pe_vs_median_pct is not None:
            if pe_vs_median_pct < -10:
                bull_highlights.append(
                    f"Trading at {abs(pe_vs_median_pct)}% discount to 5-Yr Median P/E ({current_pe}x vs {median_pe}x)"
                )
            elif pe_vs_median_pct > 25:
                forensic_flags.append(
                    f"Valuation stretch: {pe_vs_median_pct}% premium to 5-Yr Median P/E ({current_pe}x vs {median_pe}x)"
                )

        if pbv_vs_median_pct is not None and pbv_vs_median_pct < -10:
            bull_highlights.append(
                f"Trading at {abs(pbv_vs_median_pct)}% discount to 5-Yr Median P/BV ({current_pbv}x vs {median_pbv}x)"
            )

        if interest_coverage is not None and interest_coverage < 3.0:
            forensic_flags.append(f"Tight Interest Coverage Ratio at {interest_coverage}x")

        if prom_yoy is not None and prom_yoy < -1.0:
            forensic_flags.append(f"Promoter holding declined by {abs(prom_yoy)}% over recent quarters")

        if fii_qoq is not None and dii_qoq is not None:
            if fii_qoq > 0 and dii_qoq > 0:
                bull_highlights.append(f"Institutional accumulation: FII (+{fii_qoq}%) and DII (+{dii_qoq}%) both increased QoQ")
            elif fii_qoq < -0.5 and dii_qoq < -0.5:
                forensic_flags.append(f"Dual institutional selling: FII ({fii_qoq}%) and DII ({dii_qoq}%) trimmed QoQ")

    # =========================================================================
    # 10-POINT INSTITUTIONAL DUE DILIGENCE CHECKLIST (Per User Spec)
    # =========================================================================
    dd_checks = []

    def _add_dd(ratio: str, criteria: str, observed: str, status: str):
        dd_checks.append({
            "Ratio": ratio,
            "Minimum Criteria": criteria,
            "Observed Value": observed,
            "Status": status,  # PASS | FAIL | DATA UNAVAILABLE
        })

    # 1. OPM > 20%
    if is_banking:
        _add_dd("OPM", "> 20%", f"Financing Margin: {opm_curr:.1f}%" if opm_curr is not None else "N/A", "N/A (Bank)")
    elif opm_curr is None:
        _add_dd("OPM", "> 20%", "Data Unavailable", "DATA UNAVAILABLE")
    else:
        _add_dd("OPM", "> 20%", f"{opm_curr:.1f}%", "PASS" if opm_curr > 20.0 else "FAIL")

    # 2. EPS Stable (positive & non-collapsing over last 3 fiscal years)
    if len(eps_row) < 2:
        _add_dd("EPS", "Stable", "Data Unavailable", "DATA UNAVAILABLE")
    else:
        recent_eps = eps_row.tail(3).tolist()
        eps_latest = recent_eps[-1]
        eps_peak = max(recent_eps)
        all_positive = all(e > 0 for e in recent_eps)
        stable_band = (eps_latest >= 0.90 * eps_peak) if eps_peak > 0 else False
        eps_str = " -> ".join(f"{e:.1f}" for e in recent_eps)
        _add_dd("EPS", "Stable", f"₹{eps_str}", "PASS" if (all_positive and stable_band) else "FAIL")

    # 3. D/E Less than 1
    if is_banking:
        _add_dd("D/E", "Less than 1", "Deposits/Leverage Banking Model", "N/A (Bank)")
    elif debt_to_equity is None:
        _add_dd("D/E", "Less than 1", "Data Unavailable", "DATA UNAVAILABLE")
    else:
        _add_dd("D/E", "Less than 1", f"{debt_to_equity}x", "PASS" if debt_to_equity < 1.0 else "FAIL")

    # 4. ROE > 15%
    if roe_pct is None:
        _add_dd("ROE", "> 15%", "Data Unavailable", "DATA UNAVAILABLE")
    else:
        _add_dd("ROE", "> 15%", f"{roe_pct}%", "PASS" if roe_pct > 15.0 else "FAIL")

    # 5. ROCE > 15%
    if roce_pct is None:
        _add_dd("ROCE", "> 15%", "Data Unavailable", "DATA UNAVAILABLE")
    else:
        _add_dd("ROCE", "> 15%", f"{roce_pct}%", "PASS" if roce_pct > 15.0 else "FAIL")

    # 6. Net Profit >= 2x of Interest
    if is_banking:
        _add_dd("Net Profit vs Interest", ">= 2x of Interest", "Deposit Interest (Banking Model)", "N/A (Bank)")
    elif pat_curr is None or interest_curr is None:
        _add_dd("Net Profit vs Interest", ">= 2x of Interest", "Data Unavailable", "DATA UNAVAILABLE")
    elif interest_curr <= 0:
        _add_dd("Net Profit vs Interest", ">= 2x of Interest", f"Zero Interest (PAT: ₹{pat_curr:,.0f} Cr)", "PASS" if pat_curr > 0 else "FAIL")
    else:
        ratio_str = f"{pat_to_interest}x (PAT ₹{pat_curr:,.0f} / Int ₹{interest_curr:,.0f} Cr)"
        _add_dd("Net Profit vs Interest", ">= 2x of Interest", ratio_str, "PASS" if pat_curr >= 2.0 * interest_curr else "FAIL")

    # 7. Promoter, FII, DII Holding (No decrease QoQ)
    if prom_qoq is None and fii_qoq is None and dii_qoq is None:
        _add_dd("Promoter, FII & DII Holding", "No decrease in Promoter, FII, DII", "Data Unavailable", "DATA UNAVAILABLE")
    else:
        parts = []
        checks = []
        if prom_qoq is not None:
            parts.append(f"Prom: {prom_qoq:+.2f}%")
            checks.append(prom_qoq >= 0)
        if fii_qoq is not None:
            parts.append(f"FII: {fii_qoq:+.2f}%")
            checks.append(fii_qoq >= 0)
        if dii_qoq is not None:
            parts.append(f"DII: {dii_qoq:+.2f}%")
            checks.append(dii_qoq >= 0)
        _add_dd("Promoter, FII & DII Holding", "No decrease in Promoter, FII, DII", " | ".join(parts), "PASS" if all(checks) else "FAIL")

    # 8. Cash Flow Positive
    if cfo_curr is None:
        _add_dd("Cash Flow (CFO)", "Positive", "Data Unavailable", "DATA UNAVAILABLE")
    else:
        _add_dd("Cash Flow (CFO)", "Positive", f"₹{cfo_curr:,.0f} Cr", "PASS" if cfo_curr > 0 else "FAIL")

    # 9. Balance Sheet Increasing (Total Assets / Reserves YoY)
    if assets_curr is None or assets_prev is None:
        _add_dd("Balance Sheet", "Increasing", "Data Unavailable", "DATA UNAVAILABLE")
    else:
        bs_growing = assets_curr > assets_prev
        pct_bs = round(((assets_curr - assets_prev) / assets_prev) * 100.0, 2) if assets_prev > 0 else 0.0
        _add_dd("Balance Sheet", "Increasing", f"Assets ₹{assets_prev:,.0f} -> ₹{assets_curr:,.0f} Cr ({pct_bs:+.1f}%)", "PASS" if bs_growing else "FAIL")

    # 10. 10-Year Sales & Profit Growth > 10%
    if sales_cagr_10y is None or profit_cagr_10y is None:
        obs_10y = (
            f"Sales 10Y: {sales_cagr_10y if sales_cagr_10y is not None else 'N/A'}% | "
            f"Profit 10Y: {profit_cagr_10y if profit_cagr_10y is not None else 'N/A'}%"
        )
        _add_dd("10-Yr Sales & Profit Growth", "> 10% CAGR", obs_10y, "DATA UNAVAILABLE")
    else:
        passed_10y = (sales_cagr_10y > 10.0) and (profit_cagr_10y > 10.0)
        _add_dd("10-Yr Sales & Profit Growth", "> 10% CAGR", f"Sales: {sales_cagr_10y}% | Profit: {profit_cagr_10y}%", "PASS" if passed_10y else "FAIL")

    dd_passed = sum(1 for item in dd_checks if item["Status"] == "PASS")
    dd_evaluated = sum(1 for item in dd_checks if item["Status"] in ("PASS", "FAIL"))

    # =========================================================================
    # TRENDLYNE-STYLE DVM SCORING ENGINE (0 - 100 COMPOSITE FINGRAPH SCORE)
    # =========================================================================
    # A. Durability Score (0-100): Financial quality, growth, cash flow & balance sheet
    durability_score = None
    if fund_available:
        d_pts = 0.0
        d_pts += (f_score / 9.0) * 35.0
        d_pts += ((dd_passed / dd_evaluated) * 30.0) if dd_evaluated > 0 else 15.0
        if roce_pct is not None:
            d_pts += min(15.0, max(0.0, (roce_pct / 25.0) * 15.0))
        else:
            d_pts += 7.5
        if debt_to_equity is not None:
            d_pts += 10.0 if debt_to_equity < 0.3 else (6.0 if debt_to_equity < 1.0 else 2.0)
        else:
            d_pts += 5.0
        if cfo_to_pat is not None:
            d_pts += 10.0 if cfo_to_pat >= 1.0 else (6.0 if cfo_to_pat >= 0.7 else 2.0)
        else:
            d_pts += 5.0
        durability_score = round(min(100.0, max(0.0, d_pts)), 1)

    # B. Valuation Score (0-100): P/E & P/BV relative to 5-Year Historical Medians
    valuation_score = None
    val_components = []
    if pe_vs_median_pct is not None:
        # -40% discount -> ~90, 0% fair -> 55, +40% premium -> ~15
        pe_score = min(100.0, max(0.0, 55.0 - (pe_vs_median_pct * 0.9)))
        val_components.append(pe_score)
    elif current_pe is not None and current_pe > 0:
        val_components.append(75.0 if current_pe < 20 else (50.0 if current_pe < 35 else 25.0))

    if pbv_vs_median_pct is not None:
        pbv_score = min(100.0, max(0.0, 55.0 - (pbv_vs_median_pct * 0.9)))
        val_components.append(pbv_score)

    if val_components:
        valuation_score = round(sum(val_components) / len(val_components), 1)

    # C. Momentum Score (0-100): Technical trend, RSI, MACD & 52W positioning
    momentum_score = None
    if market_data.get("telemetry_available"):
        m_pts = 0.0
        ltp = market_data.get("ltp")
        ema200 = market_data.get("ema_200")
        sma50 = market_data.get("sma_50")
        rsi = market_data.get("rsi_14")
        macd_h = market_data.get("macd_histogram")
        pct_52h = market_data.get("pct_from_52w_high")

        if ltp and ema200:
            m_pts += 30.0 if ltp >= ema200 else 10.0
        if ltp and sma50:
            m_pts += 20.0 if ltp >= sma50 else 5.0
        if rsi is not None:
            if 50 <= rsi <= 70:
                m_pts += 20.0
            elif 40 <= rsi < 50 or 70 < rsi <= 80:
                m_pts += 12.0
            else:
                m_pts += 5.0
        if macd_h is not None:
            m_pts += 15.0 if macd_h > 0 else 4.0
        if pct_52h is not None:
            # 0% from high -> 15 pts; -30% from high -> ~3 pts
            m_pts += min(15.0, max(0.0, 15.0 + (pct_52h * 0.4)))
        momentum_score = round(min(100.0, max(0.0, m_pts)), 1)

    # Composite Weighted FinGraph Score (45% Durability, 30% Valuation, 25% Momentum)
    weighted_sum = 0.0
    total_weight = 0.0
    for sc, w in [(durability_score, 0.45), (valuation_score, 0.30), (momentum_score, 0.25)]:
        if sc is not None:
            weighted_sum += sc * w
            total_weight += w
    composite_score = round(weighted_sum / total_weight, 1) if total_weight > 0 else None

    d_grade = _grade_score(durability_score, 55.0, 35.0)
    v_grade = _grade_score(valuation_score, 50.0, 30.0)
    m_grade = _grade_score(momentum_score, 59.0, 30.0)

    def _code(g):
        return {"Good": "G", "Neutral": "M", "Weak": "B"}.get(g, "-")

    dvm_code = f"{_code(d_grade)}{_code(v_grade)}{_code(m_grade)}"

    return {
        "fundamentals_available": fund_available,
        "is_banking": is_banking,
        "piotroski_f_score": f_score if fund_available else None,
        "piotroski_max": 9,
        "f_score_breakdown": f_score_breakdown,
        "due_diligence_checklist": dd_checks,
        "due_diligence_passed": dd_passed,
        "due_diligence_evaluated": dd_evaluated,
        "due_diligence_total": len(dd_checks),
        "durability_score": durability_score,
        "durability_grade": d_grade,
        "valuation_score": valuation_score,
        "valuation_grade": v_grade,
        "momentum_score": momentum_score,
        "momentum_grade": m_grade,
        "composite_fingraph_score": composite_score,
        "dvm_code": dvm_code,
        "cfo_to_pat_ratio": cfo_to_pat,
        "debt_to_equity": debt_to_equity,
        "interest_coverage_ratio": interest_coverage,
        "pat_to_interest_ratio": pat_to_interest,
        "sales_cagr_3y": sales_cagr_3y,
        "sales_cagr_5y": sales_cagr_5y,
        "sales_cagr_10y": sales_cagr_10y,
        "profit_cagr_3y": profit_cagr_3y,
        "profit_cagr_5y": profit_cagr_5y,
        "profit_cagr_10y": profit_cagr_10y,
        "latest_sales_cr": sales_curr,
        "latest_pat_cr": pat_curr,
        "latest_cfo_cr": cfo_curr,
        "latest_opm_pct": opm_curr,
        "roce_pct": roce_pct,
        "roe_pct": roe_pct,
        "current_pe": current_pe,
        "median_5yr_pe": median_pe,
        "pe_vs_median_pct": pe_vs_median_pct,
        "current_pbv": current_pbv,
        "median_5yr_pbv": median_pbv,
        "pbv_vs_median_pct": pbv_vs_median_pct,
        "promoter_holding_pct": prom_curr,
        "promoter_qoq_change": prom_qoq,
        "promoter_change_pct": prom_yoy,
        "fii_holding_pct": fii_curr,
        "fii_qoq_change": fii_qoq,
        "dii_holding_pct": dii_curr,
        "dii_qoq_change": dii_qoq,
        "bull_quantitative_highlights": bull_highlights,
        "forensic_red_flags": forensic_flags,
    }
