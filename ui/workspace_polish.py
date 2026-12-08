import html
import re
import streamlit as st


def _html(markup: str) -> None:
    clean = "\n".join(line.lstrip() for line in markup.splitlines() if line.strip())
    st.markdown(clean, unsafe_allow_html=True)


def _extract_verdict(memo: str, comp_score) -> tuple:
    upper = (memo or "").upper()
    for lbl, tone in [
        ("STRONG BUY", "green"),
        ("ACCUMULATE ON DIPS", "blue"),
        ("ACCUMULATE", "blue"),
        ("BUY", "green"),
        ("HOLD", "amber"),
        ("AVOID", "red"),
        ("SELL", "red"),
        ("DATA INSUFFICIENT", "slate"),
    ]:
        if lbl in upper:
            return lbl, tone
    if comp_score is None:
        return "DATA PENDING", "slate"
    if comp_score >= 75:
        return "ACCUMULATE", "blue"
    if comp_score >= 60:
        return "CONSTRUCTIVE", "green"
    if comp_score >= 45:
        return "HOLD / WATCH", "amber"
    return "CAUTIOUS", "red"


def _tone_colors(tone: str, T: dict) -> tuple:
    if tone == "green":
        return T["green_bg"], T["green"]
    if tone == "red":
        return T["red_bg"], T["red"]
    if tone == "amber":
        return T["amber_bg"], T["amber"]
    if tone == "blue":
        return T["accent_soft"], T["accent"]
    return T["panel_alt"], T["text_muted"]


def render_memo_tearsheet_header(res: dict, m: dict, c: dict, top_r: dict, T: dict, fmt_fn) -> None:
    """Stitch Screen 5: Verdict/Risk/Audit Gate header bar + 4-row Quantitative Anchor Grid."""
    verdict, v_tone = _extract_verdict(res.get("final_memo", ""), c.get("composite_fingraph_score"))
    v_bg, v_fg = _tone_colors(v_tone, T)

    flags = c.get("forensic_red_flags") or []
    m_risk = re.search(r"Risk Rating\s*:\s*([A-Z\-\s]+)", res.get("final_memo", ""), re.IGNORECASE)
    if m_risk:
        risk_lbl = m_risk.group(1).strip().upper().split("\n")[0][:24]
        r_tone = "red" if "HIGH" in risk_lbl else ("amber" if "MODERATE" in risk_lbl else "green")
    else:
        risk_lbl, r_tone = ("HIGH", "red") if len(flags) >= 2 else (("MODERATE", "amber") if len(flags) == 1 or (c.get("momentum_score") or 50) < 55 else ("LOW-MODERATE", "green"))
    r_bg, r_fg = _tone_colors(r_tone, T)

    audit_ok = bool(res.get("audit_passed", True))
    a_bg, a_fg = _tone_colors("green" if audit_ok else "amber", T)
    a_lbl = "AUDIT GATE: VERIFIED" if audit_ok else "AUDIT GATE: REVIEW"

    mcap = fmt_fn((top_r or {}).get("Market Cap"), " Cr", "₹")
    ltp = fmt_fn(m.get("ltp"), prefix="₹")
    sma50 = fmt_fn(m.get("sma_50"), prefix="₹")
    ema200 = fmt_fn(m.get("ema_200"), prefix="₹")
    comp = fmt_fn(c.get("composite_fingraph_score"), "/100")
    dvm = f"D:{fmt_fn(c.get('durability_score'))} | V:{fmt_fn(c.get('valuation_score'))} | M:{fmt_fn(c.get('momentum_score'))}"
    fs = fmt_fn(c.get("piotroski_f_score"), "/9")
    dd_p, dd_e = c.get("due_diligence_passed", 0), c.get("due_diligence_evaluated", 0)
    roce_roe = f"ROCE {fmt_fn(c.get('roce_pct'), '%')} • ROE {fmt_fn(c.get('roe_pct'), '%')}"
    pe_vs = f"{fmt_fn(c.get('current_pe'), 'x')} vs {fmt_fn(c.get('median_5yr_pe'), 'x')} ({fmt_fn(c.get('pe_vs_median_pct'), '%')})"
    cagr = f"5Y Sales {fmt_fn(c.get('sales_cagr_5y'), '%')} • 5Y PAT {fmt_fn(c.get('profit_cagr_5y'), '%')}"
    own = f"Promoter {fmt_fn(c.get('promoter_holding_pct'), '%')} • DII {fmt_fn(c.get('dii_holding_pct'), '%')}"

    rows = [
        ("Market Telemetry", f"LTP {ltp} • MCap {mcap}", "Trend Filter", f"50-SMA {sma50} • 200-EMA {ema200}"),
        ("Composite DVM", f"{comp} ({dvm})", "Piotroski / DD", f"F-Score {fs} • DD {dd_p}/{dd_e}"),
        ("ROCE / ROE", roce_roe, "P/E vs 5Y Median", pe_vs),
        ("Sales & Profit CAGR", cagr, "Ownership Flows", own),
    ]
    tbody = "".join(
        f'<tr style="border-top:1px solid {T["border"]};">'
        f'<td style="padding:8px 14px;background:{T["panel_alt"]};font-size:0.76rem;color:{T["text_muted"]};width:18%;">{html.escape(k1)}</td>'
        f'<td class="mono" style="padding:8px 14px;font-size:0.79rem;color:{T["text"]};width:32%;">{html.escape(v1)}</td>'
        f'<td style="padding:8px 14px;background:{T["panel_alt"]};font-size:0.76rem;color:{T["text_muted"]};width:18%;">{html.escape(k2)}</td>'
        f'<td class="mono" style="padding:8px 14px;font-size:0.79rem;color:{T["text"]};width:32%;">{html.escape(v2)}</td></tr>'
        for k1, v1, k2, v2 in rows
    )

    _html(
        f"""
        <div class="fg-card" style="padding:0;overflow:hidden;margin:10px 0 14px 0;">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;padding:12px 18px;background:{T["panel_alt"]};border-bottom:1px solid {T["border"]};">
            <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
              <span class="mono" style="font-size:0.74rem;font-weight:700;padding:4px 11px;border-radius:999px;background:{v_bg};color:{v_fg};">INSTITUTIONAL VERDICT: {html.escape(verdict)}</span>
              <span class="mono" style="font-size:0.74rem;font-weight:700;padding:4px 11px;border-radius:999px;background:{r_bg};color:{r_fg};">RISK RATING: {risk_lbl}</span>
            </div>
            <span class="mono" style="font-size:0.74rem;font-weight:700;padding:4px 11px;border-radius:999px;background:{a_bg};color:{a_fg};">&#10003; {a_lbl}</span>
          </div>
          <div style="overflow-x:auto;">
            <table style="width:100%;border-collapse:collapse;text-align:left;">
              <tbody>{tbody}</tbody>
            </table>
          </div>
        </div>
        """
    )


def render_trade_plan_strip(m: dict, T: dict, fmt_fn) -> None:
    """Stitch Screen 5: 3-column Entry Zone / Conviction Trigger / Risk Invalidation footer."""
    pivs = m.get("pivots") or {}
    entry_ref = m.get("sma_50") or pivs.get("S1") or m.get("ltp")
    trigger_ref = m.get("ema_200") or pivs.get("R1")
    stop_ref = pivs.get("S1") or (m.get("ltp") * 0.94 if m.get("ltp") else None)
    _html(
        f"""
        <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1px;background:{T["border"]};border:1px solid {T["border"]};border-radius:10px;overflow:hidden;margin-top:12px;">
          <div style="background:{T["panel_alt"]};padding:12px 16px;">
            <div style="font-size:0.72rem;font-weight:600;color:{T["text_muted"]};text-transform:uppercase;">Entry Reference</div>
            <div class="mono" style="font-size:0.92rem;font-weight:700;color:{T["text"]};margin-top:3px;">50-SMA: {fmt_fn(entry_ref, prefix="₹")}</div>
          </div>
          <div style="background:{T["panel_alt"]};padding:12px 16px;">
            <div style="font-size:0.72rem;font-weight:600;color:{T["text_muted"]};text-transform:uppercase;">Conviction Trigger</div>
            <div class="mono" style="font-size:0.92rem;font-weight:700;color:{T["accent"]};margin-top:3px;">Close &gt; 200-EMA: {fmt_fn(trigger_ref, prefix="₹")}</div>
          </div>
          <div style="background:{T["panel_alt"]};padding:12px 16px;">
            <div style="font-size:0.72rem;font-weight:600;color:{T["text_muted"]};text-transform:uppercase;">Risk Invalidation</div>
            <div class="mono" style="font-size:0.92rem;font-weight:700;color:{T["red"]};margin-top:3px;">Weekly Close &lt; {fmt_fn(stop_ref, prefix="₹")}</div>
          </div>
        </div>
        """
    )


def render_ownership_card(c: dict, T: dict, fmt_fn, flow_badge_fn) -> None:
    """Stitch Screen 6: Unified Stakeholder Ownership & QoQ Flows card with stacked bar."""
    prom = c.get("promoter_holding_pct") or 0.0
    fii = c.get("fii_holding_pct") or 0.0
    dii = c.get("dii_holding_pct") or 0.0
    pub = max(0.0, round(100.0 - (prom + fii + dii), 2))

    pt, pb = flow_badge_fn(c.get("promoter_qoq_change"))
    ft, fb = flow_badge_fn(c.get("fii_qoq_change"))
    dt, db = flow_badge_fn(c.get("dii_qoq_change"))

    def _pill(tone, txt):
        bg, fg = _tone_colors(tone, T)
        return f'<span class="mono" style="font-size:0.7rem;padding:2px 7px;border-radius:4px;background:{bg};color:{fg};font-weight:600;">{html.escape(str(txt))}</span>'

    _html(
        f"""
        <div class="fg-card" style="padding:0;overflow:hidden;margin-top:10px;">
          <div style="padding:10px 16px;background:{T["panel_alt"]};border-bottom:1px solid {T["border"]};font-size:0.86rem;font-weight:700;color:{T["text"]};">
            Stakeholder Ownership &amp; QoQ Flows
          </div>
          <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1px;background:{T["border"]};">
            <div style="background:{T["panel"]};padding:12px 14px;">
              <div style="font-size:0.72rem;color:{T["text_muted"]};">Promoter</div>
              <div class="mono" style="font-size:1.1rem;font-weight:700;color:{T["text"]};margin:3px 0 6px 0;">{fmt_fn(c.get("promoter_holding_pct"), "%")}</div>
              {_pill(pt, pb)}
            </div>
            <div style="background:{T["panel"]};padding:12px 14px;">
              <div style="font-size:0.72rem;color:{T["text_muted"]};">FII / FPI</div>
              <div class="mono" style="font-size:1.1rem;font-weight:700;color:{T["text"]};margin:3px 0 6px 0;">{fmt_fn(c.get("fii_holding_pct"), "%")}</div>
              {_pill(ft, fb)}
            </div>
            <div style="background:{T["panel"]};padding:12px 14px;">
              <div style="font-size:0.72rem;color:{T["text_muted"]};">DII</div>
              <div class="mono" style="font-size:1.1rem;font-weight:700;color:{T["text"]};margin:3px 0 6px 0;">{fmt_fn(c.get("dii_holding_pct"), "%")}</div>
              {_pill(dt, db)}
            </div>
          </div>
          <div style="padding:10px 16px;border-top:1px solid {T["border"]};">
            <div style="height:8px;width:100%;border-radius:999px;overflow:hidden;display:flex;background:{T["panel_alt"]};">
              <div style="width:{min(prom,100):.1f}%;background:{T["accent"]};" title="Promoter"></div>
              <div style="width:{min(fii,100):.1f}%;background:{T["amber"]};" title="FII"></div>
              <div style="width:{min(dii,100):.1f}%;background:{T["green"]};" title="DII"></div>
              <div style="width:{min(pub,100):.1f}%;background:{T["text_muted"]};opacity:0.45;" title="Public"></div>
            </div>
            <div class="mono" style="display:flex;justify-content:space-between;font-size:0.7rem;color:{T["text_muted"]};margin-top:6px;">
              <span>Promoter {prom:.1f}% • FII {fii:.1f}% • DII {dii:.1f}%</span>
              <span>Public {pub:.1f}%</span>
            </div>
          </div>
        </div>
        """
    )


def pivot_spot_summary(ltp, pivs: dict) -> str:
    """Stitch Screen 7: One-line summary showing where spot price sits on the Pivot ladder."""
    if ltp is None or not pivs:
        return ""
    ordered = [(k, pivs[k]) for k in ("R3", "R2", "R1", "Pivot", "P", "S1", "S2", "S3") if k in pivs and pivs[k] is not None]
    if not ordered:
        return ""
    ordered.sort(key=lambda x: x[1], reverse=True)
    if ltp >= ordered[0][1]:
        return f"Spot ₹{ltp:,.2f} trades above {ordered[0][0]}"
    if ltp <= ordered[-1][1]:
        return f"Spot ₹{ltp:,.2f} trades below {ordered[-1][0]}"
    for i in range(len(ordered) - 1):
        hi_k, hi_v = ordered[i]
        lo_k, lo_v = ordered[i + 1]
        if lo_v <= ltp <= hi_v:
            return f"Spot ₹{ltp:,.2f} sits between {hi_k} & {lo_k}"
    return f"Spot ₹{ltp:,.2f}"


def render_debate_status_bar(res: dict, c: dict, T: dict) -> None:
    """Stitch Screen 8: Compact LangGraph Dialectical Synthesis status strip."""
    audit_ok = bool(res.get("audit_passed", True))
    revs = int(res.get("revision_count", 0) or 0)
    flags = c.get("forensic_red_flags") or []
    fs = c.get("piotroski_f_score")

    a_bg, a_fg = _tone_colors("green" if audit_ok else "amber", T)
    f_bg, f_fg = _tone_colors("green" if not flags else "amber", T)
    p_bg, p_fg = _tone_colors("blue", T)

    _html(
        f"""
        <div class="fg-card" style="padding:12px 18px;margin-bottom:14px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;">
          <span class="mono" style="font-size:0.78rem;color:{T["text"]};font-weight:600;">
            LangGraph Dialectical Synthesis • Node 2 (Bull) vs. Node 3 (Bear) &rarr; Node 5 Audit Gate
          </span>
          <div style="display:flex;flex-wrap:wrap;gap:8px;">
            <span class="mono" style="font-size:0.72rem;font-weight:700;padding:3px 10px;border-radius:999px;background:{a_bg};color:{a_fg};">AUDIT GATE: {"VERIFIED" if audit_ok else "REVIEW"} ({revs} RETRIES)</span>
            <span class="mono" style="font-size:0.72rem;font-weight:700;padding:3px 10px;border-radius:999px;background:{f_bg};color:{f_fg};">FORENSIC FLAGS: {len(flags)}</span>
            <span class="mono" style="font-size:0.72rem;font-weight:700;padding:3px 10px;border-radius:999px;background:{p_bg};color:{p_fg};">PIOTROSKI: {fs if fs is not None else "N/A"}/9</span>
          </div>
        </div>
        """
    )


def _clean_md_line(txt: str) -> str:
    s = re.sub(r"\*\*|__|`|#", "", str(txt or "")).strip()
    s = re.sub(r"^[-*•]\s*", "", s).strip()
    return s


def _extract_memo_parts(res: dict, m: dict, c: dict, fmt_fn) -> tuple:
    memo = res.get("final_memo") or ""
    co = res.get("company_name") or res.get("ticker", "")

    # 1. Executive Summary prose
    summary = ""
    m_comp = re.search(r"Composite Assessment\s*:\s*(.+)", memo, re.IGNORECASE)
    if m_comp:
        summary = _clean_md_line(m_comp.group(1))
    else:
        for line in memo.splitlines():
            cl = _clean_md_line(line)
            if len(cl) > 65 and not cl.startswith("|") and not cl.lower().startswith(("institutional verdict", "risk rating")):
                summary = cl
                break
    if not summary:
        summary = (
            f"{co} achieves a Composite FinGraph Score of {fmt_fn(c.get('composite_fingraph_score'), '/100')} "
            f"(DVM: {c.get('dvm_code', '---')}), Piotroski F-Score of {fmt_fn(c.get('piotroski_f_score'), '/9')}, "
            f"and passes {c.get('due_diligence_passed', 0)}/{c.get('due_diligence_evaluated', 0)} due diligence checks "
            f"with ROCE of {fmt_fn(c.get('roce_pct'), '%')} and P/E of {fmt_fn(c.get('current_pe'), 'x')}."
        )

    # 2. Bullish Structural Pillars (2-3 crisp bullets)
    bull_pts = []
    m_bull = re.search(r"Bullish Structural Pillars\s*:\s*(.+)", memo, re.IGNORECASE)
    if m_bull:
        bull_pts.append(_clean_md_line(m_bull.group(1)))
    for h in (c.get("bull_quantitative_highlights") or [])[:2]:
        cl = _clean_md_line(h)
        if cl and cl not in bull_pts:
            bull_pts.append(cl)
    if len(bull_pts) < 2:
        for line in (res.get("bull_thesis") or "").splitlines():
            cl = _clean_md_line(line)
            if 30 <= len(cl) <= 220 and cl not in bull_pts:
                bull_pts.append(cl)
            if len(bull_pts) >= 2:
                break
    if not bull_pts:
        bull_pts.append(f"Capital efficiency anchored by ROCE {fmt_fn(c.get('roce_pct'), '%')} and CFO/PAT {fmt_fn(c.get('cfo_to_pat_ratio'), 'x')}.")

    # 3. Bearish & Tactical Considerations (2-3 crisp bullets)
    bear_pts = []
    m_bear = re.search(r"Bearish\s*(?:&|and)\s*Tactical Considerations\s*:\s*(.+)", memo, re.IGNORECASE)
    if m_bear:
        bear_pts.append(_clean_md_line(m_bear.group(1)))
    for fl in (c.get("forensic_red_flags") or [])[:2]:
        cl = _clean_md_line(fl)
        if cl and cl not in bear_pts:
            bear_pts.append(cl)
    if len(bear_pts) < 2:
        for line in (res.get("bear_thesis") or "").splitlines():
            cl = _clean_md_line(line)
            if 30 <= len(cl) <= 220 and cl not in bear_pts:
                bear_pts.append(cl)
            if len(bear_pts) >= 2:
                break
    if not bear_pts:
        bear_pts.append(f"Monitor price action near 200-EMA ({fmt_fn(m.get('ema_200'), prefix='₹')}) and RSI ({fmt_fn(m.get('rsi_14'))}) for staged entry.")

    return summary, bull_pts[:3], bear_pts[:3]


def render_stitch_memo_tearsheet(res: dict, m: dict, c: dict, top_r: dict, T: dict, fmt_fn) -> None:
    """Unified Stitch Screen 5 Tearsheet: Verdict Bar + Executive Summary + 4-Row Anchor + 2-Col Bull/Bear + Trade Plan."""
    verdict, v_tone = _extract_verdict(res.get("final_memo", ""), c.get("composite_fingraph_score"))
    v_bg, v_fg = _tone_colors(v_tone, T)

    flags = c.get("forensic_red_flags") or []
    m_risk = re.search(r"Risk Rating\s*:\s*([A-Z\-\s]+)", res.get("final_memo", ""), re.IGNORECASE)
    if m_risk:
        risk_lbl = m_risk.group(1).strip().upper().splitlines()[0][:24]
        r_tone = "red" if "HIGH" in risk_lbl else ("amber" if "MODERATE" in risk_lbl else "green")
    else:
        risk_lbl, r_tone = ("HIGH", "red") if len(flags) >= 2 else (("MODERATE", "amber") if len(flags) == 1 else ("LOW-MODERATE", "green"))
    r_bg, r_fg = _tone_colors(r_tone, T)

    audit_ok = bool(res.get("audit_passed", True))
    a_bg, a_fg = _tone_colors("green" if audit_ok else "amber", T)
    a_lbl = "AUDIT GATE: VERIFIED" if audit_ok else "AUDIT GATE: REVIEW"

    summary, bull_pts, bear_pts = _extract_memo_parts(res, m, c, fmt_fn)

    mcap = fmt_fn((top_r or {}).get("Market Cap"), " Cr", "₹")
    ltp = fmt_fn(m.get("ltp"), prefix="₹")
    sma50 = fmt_fn(m.get("sma_50"), prefix="₹")
    ema200 = fmt_fn(m.get("ema_200"), prefix="₹")
    comp = fmt_fn(c.get("composite_fingraph_score"), "/100")
    dvm = f"D: {fmt_fn(c.get('durability_score'))} | V: {fmt_fn(c.get('valuation_score'))} | M: {fmt_fn(c.get('momentum_score'))}"
    fs = fmt_fn(c.get("piotroski_f_score"), "/9")
    dd_p, dd_e = c.get("due_diligence_passed", 0), c.get("due_diligence_evaluated", 0)
    dd_pct = f"{round(dd_p / dd_e * 100)}%" if dd_e else "N/A"
    roce_roe = f"ROCE {fmt_fn(c.get('roce_pct'), '%')} • ROE {fmt_fn(c.get('roe_pct'), '%')}"
    pe_vs = f"{fmt_fn(c.get('current_pe'), 'x')} vs {fmt_fn(c.get('median_5yr_pe'), 'x')} ({fmt_fn(c.get('pe_vs_median_pct'), '%')})"
    cagr = f"5Y Sales {fmt_fn(c.get('sales_cagr_5y'), '%')} • 5Y PAT {fmt_fn(c.get('profit_cagr_5y'), '%')}"
    own = f"Promoter {fmt_fn(c.get('promoter_holding_pct'), '%')} • DII {fmt_fn(c.get('dii_holding_pct'), '%')}"

    rows = [
        ("Market Telemetry", f"LTP {ltp} • MCap {mcap}", "Trend Filter", f"50-SMA {sma50} • 200-EMA {ema200}"),
        ("Composite DVM", f"{comp} ({dvm})", "Piotroski / DD", f"F-Score {fs} • Due Diligence {dd_p}/{dd_e} ({dd_pct})"),
        ("ROCE / ROE", roce_roe, "P/E vs 5Y Median", pe_vs),
        ("Sales & Profit CAGR", cagr, "Ownership Flows", own),
    ]
    tbody = "".join(
        f'<tr style="border-top:1px solid {T["border"]};">'
        f'<td style="padding:8px 14px;background:{T["panel_alt"]};font-size:0.75rem;color:{T["text_muted"]};width:18%;">{html.escape(k1)}</td>'
        f'<td class="mono" style="padding:8px 14px;font-size:0.78rem;color:{T["text"]};width:32%;">{html.escape(v1)}</td>'
        f'<td style="padding:8px 14px;background:{T["panel_alt"]};font-size:0.75rem;color:{T["text_muted"]};width:18%;">{html.escape(k2)}</td>'
        f'<td class="mono" style="padding:8px 14px;font-size:0.78rem;color:{T["text"]};width:32%;">{html.escape(v2)}</td></tr>'
        for k1, v1, k2, v2 in rows
    )

    bull_li = "".join(
        f'<li style="font-size:0.83rem;line-height:1.55;color:{T["text"]};margin-bottom:6px;">{html.escape(pt)}</li>'
        for pt in bull_pts
    )
    bear_li = "".join(
        f'<li style="font-size:0.83rem;line-height:1.55;color:{T["text"]};margin-bottom:6px;">{html.escape(pt)}</li>'
        for pt in bear_pts
    )

    pivs = m.get("pivots") or {}
    entry_ref = m.get("sma_50") or pivs.get("S1") or m.get("ltp")
    trigger_ref = m.get("ema_200") or pivs.get("R1")
    stop_ref = pivs.get("S1") or (m.get("ltp") * 0.94 if m.get("ltp") else None)

    _html(
        f"""
        <div class="fg-card" style="padding:0;overflow:hidden;margin:10px 0 12px 0;">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;padding:12px 20px;background:{T["panel_alt"]};border-bottom:1px solid {T["border"]};">
            <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
              <span class="mono" style="font-size:0.73rem;font-weight:700;padding:4px 11px;border-radius:999px;background:{v_bg};color:{v_fg};">INSTITUTIONAL VERDICT: {html.escape(verdict)}</span>
              <span class="mono" style="font-size:0.73rem;font-weight:700;padding:4px 11px;border-radius:999px;background:{r_bg};color:{r_fg};">RISK RATING: {html.escape(risk_lbl)}</span>
            </div>
            <span class="mono" style="font-size:0.73rem;font-weight:700;padding:4px 11px;border-radius:999px;background:{a_bg};color:{a_fg};">&#10003; {a_lbl}</span>
          </div>

          <div style="padding:18px 20px 14px 20px;">
            <div style="font-size:0.96rem;font-weight:700;color:{T["text"]};margin-bottom:6px;">Chief Investment Arbiter &mdash; Executive Summary</div>
            <p style="font-size:0.86rem;line-height:1.65;color:{T["text_muted"]};margin:0 0 16px 0;">{html.escape(summary)}</p>

            <div style="border:1px solid {T["border"]};border-radius:8px;overflow:hidden;margin-bottom:16px;">
              <table style="width:100%;border-collapse:collapse;text-align:left;">
                <tbody>{tbody}</tbody>
              </table>
            </div>

            <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;">
              <div style="background:{T["panel"]};border:1px solid {T["border"]};border-top:3px solid {T["green"]};border-radius:8px;padding:14px 16px;">
                <div style="font-size:0.86rem;font-weight:700;color:{T["text"]};margin-bottom:8px;">Bullish Structural Pillars</div>
                <ul style="margin:0;padding-left:18px;">{bull_li}</ul>
              </div>
              <div style="background:{T["panel"]};border:1px solid {T["border"]};border-top:3px solid {T["red"]};border-radius:8px;padding:14px 16px;">
                <div style="font-size:0.86rem;font-weight:700;color:{T["text"]};margin-bottom:8px;">Bearish &amp; Tactical Considerations</div>
                <ul style="margin:0;padding-left:18px;">{bear_li}</ul>
              </div>
            </div>
          </div>

          <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1px;background:{T["border"]};border-top:1px solid {T["border"]};">
            <div style="background:{T["panel_alt"]};padding:12px 20px;">
              <div style="font-size:0.71rem;font-weight:600;color:{T["text_muted"]};text-transform:uppercase;">Entry Zone</div>
              <div class="mono" style="font-size:0.90rem;font-weight:700;color:{T["text"]};margin-top:3px;">50-SMA: {fmt_fn(entry_ref, prefix="₹")}</div>
            </div>
            <div style="background:{T["panel_alt"]};padding:12px 20px;">
              <div style="font-size:0.71rem;font-weight:600;color:{T["text_muted"]};text-transform:uppercase;">Conviction Trigger</div>
              <div class="mono" style="font-size:0.90rem;font-weight:700;color:{T["accent"]};margin-top:3px;">Daily Close &gt; 200-EMA: {fmt_fn(trigger_ref, prefix="₹")}</div>
            </div>
            <div style="background:{T["panel_alt"]};padding:12px 20px;">
              <div style="font-size:0.71rem;font-weight:600;color:{T["text_muted"]};text-transform:uppercase;">Risk Invalidation</div>
              <div class="mono" style="font-size:0.90rem;font-weight:700;color:{T["red"]};margin-top:3px;">Weekly Close &lt; {fmt_fn(stop_ref, prefix="₹")}</div>
            </div>
          </div>
        </div>
        """
    )
