import html
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core.graph.nodes import data_collection_node
from core.security import sanitize_ticker
from core.watchlist import add_to_watchlist


def _html(markup: str) -> None:
    clean = "\n".join(line.lstrip() for line in markup.splitlines() if line.strip())
    st.markdown(clean, unsafe_allow_html=True)


@st.cache_data(ttl=900, show_spinner=False)
def _fetch_compare_snapshot(clean_ticker: str) -> dict:
    return data_collection_node({"ticker": clean_ticker})


def _posture_pill(score, T: dict) -> tuple:
    if score is None:
        return "DATA PENDING", T["panel_alt"], T["text_muted"]
    if score >= 75:
        return "ACCUMULATE", T["green_bg"], T["green"]
    if score >= 60:
        return "CONSTRUCTIVE", T["accent_soft"], T["accent"]
    if score >= 45:
        return "HOLD / WATCH", T["amber_bg"], T["amber"]
    return "CAUTIOUS", T["red_bg"], T["red"]


def _parse_close_series(market_data: dict) -> pd.Series:
    cs = (market_data or {}).get("chart_series")
    if not cs:
        return pd.Series(dtype=float)
    dates, closes = [], []
    if isinstance(cs, list):
        for row in cs:
            if not isinstance(row, dict):
                continue
            d = row.get("date") or row.get("Date") or row.get("timestamp")
            c = row.get("close") if "close" in row else row.get("Close")
            if d is not None and c is not None:
                try:
                    dates.append(pd.to_datetime(d))
                    closes.append(float(c))
                except Exception:
                    pass
    elif isinstance(cs, dict):
        d_list = cs.get("dates") or cs.get("date") or cs.get("Date") or []
        c_list = cs.get("close") or cs.get("Close") or cs.get("closes") or []
        for d, c in zip(d_list, c_list):
            if d is not None and c is not None:
                try:
                    dates.append(pd.to_datetime(d))
                    closes.append(float(c))
                except Exception:
                    pass
    if not dates:
        return pd.Series(dtype=float)
    s = pd.Series(closes, index=pd.DatetimeIndex(dates)).sort_index()
    return s[~s.index.duplicated(keep="last")]


def _winner(va, vb, mode: str = "higher"):
    if va is None or vb is None:
        return None
    try:
        a, b = float(va), float(vb)
    except Exception:
        return None
    if abs(a - b) < 1e-6:
        return None
    if mode == "higher":
        return "A" if a > b else "B"
    if mode == "lower":
        return "A" if a < b else "B"
    if mode == "rsi":
        return "A" if abs(a - 58.0) < abs(b - 58.0) else "B"
    return None


def _render_verdict_card(snap: dict, color: str, T: dict, logo_badge_fn, fmt_fn, trigger_fn, tag: str):
    sym = snap.get("ticker", "")
    name = snap.get("company_name") or sym
    m = snap.get("market_data") or {}
    c = snap.get("computed_metrics") or {}
    chg = m.get("day_change_pct")
    chg_html = ""
    if chg is not None:
        bg, fg = (T["green_bg"], T["green"]) if chg >= 0 else (T["red_bg"], T["red"])
        chg_html = f'<span class="mono" style="font-size:0.76rem;padding:2px 8px;border-radius:6px;background:{bg};color:{fg};font-weight:600;">{chg:+.2f}%</span>'

    comp = c.get("composite_fingraph_score")
    p_lbl, p_bg, p_fg = _posture_pill(comp, T)
    dur, val, mom = c.get("durability_score") or 0, c.get("valuation_score") or 0, c.get("momentum_score") or 0
    badge = logo_badge_fn(sym, size_px=40, radius_px=9)
    sec = "Banking / NBFC" if c.get("is_banking") else "NSE Equity"

    _html(
        f"""
        <div class="fg-card" style="padding:18px;border-top:3px solid {color};margin-bottom:8px;">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;padding-bottom:12px;border-bottom:1px solid {T["border"]};">
            <div style="display:flex;align-items:center;gap:11px;min-width:0;">
              {badge}
              <div style="min-width:0;">
                <div class="mono" style="font-size:0.73rem;color:{T["text_muted"]};">NSE: {html.escape(sym)} • {sec}</div>
                <div style="font-size:1.0rem;font-weight:700;color:{T["text"]};white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{html.escape(name)}</div>
              </div>
            </div>
            <div style="text-align:right;flex-shrink:0;">
              <div class="mono" style="font-size:1.22rem;font-weight:700;color:{T["text"]};">{fmt_fn(m.get("ltp"), prefix="₹")}</div>
              <div style="margin-top:3px;">{chg_html}</div>
            </div>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;background:{T["panel_alt"]};border:1px solid {T["border"]};border-radius:8px;padding:11px 14px;margin:13px 0;">
            <div>
              <div style="font-size:0.72rem;color:{T["text_muted"]};font-weight:600;">Composite FinGraph Score</div>
              <div class="mono" style="font-size:1.2rem;font-weight:700;color:{T["text"]};">{fmt_fn(comp, "/100")}</div>
            </div>
            <span class="mono" style="font-size:0.73rem;font-weight:700;padding:4px 11px;border-radius:999px;background:{p_bg};color:{p_fg};">{p_lbl}</span>
          </div>
          <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;">
            <div>
              <div style="display:flex;justify-content:space-between;font-size:0.73rem;margin-bottom:4px;"><span style="color:{T["text_muted"]};">Durability</span><span class="mono" style="font-weight:600;color:{T["text"]};">{dur:.0f}</span></div>
              <div style="height:6px;border-radius:999px;background:{T["panel_alt"]};overflow:hidden;"><div style="width:{min(max(dur,0),100):.0f}%;height:100%;background:{T["green"]};border-radius:999px;"></div></div>
            </div>
            <div>
              <div style="display:flex;justify-content:space-between;font-size:0.73rem;margin-bottom:4px;"><span style="color:{T["text_muted"]};">Valuation</span><span class="mono" style="font-weight:600;color:{T["text"]};">{val:.0f}</span></div>
              <div style="height:6px;border-radius:999px;background:{T["panel_alt"]};overflow:hidden;"><div style="width:{min(max(val,0),100):.0f}%;height:100%;background:{T["accent"]};border-radius:999px;"></div></div>
            </div>
            <div>
              <div style="display:flex;justify-content:space-between;font-size:0.73rem;margin-bottom:4px;"><span style="color:{T["text_muted"]};">Momentum</span><span class="mono" style="font-weight:600;color:{T["text"]};">{mom:.0f}</span></div>
              <div style="height:6px;border-radius:999px;background:{T["panel_alt"]};overflow:hidden;"><div style="width:{min(max(mom,0),100):.0f}%;height:100%;background:{T["amber"]};border-radius:999px;"></div></div>
            </div>
          </div>
        </div>
        """
    )
    if st.button(f"Open Full {sym} Dossier →", key=f"cmp_open_{sym}_{tag}", type="secondary", use_container_width=True):
        trigger_fn(sym)


def render_compare_view(T: dict, is_dark: bool, logo_badge_fn, fmt_fn, trigger_analysis_fn, user_key: str = "guest") -> None:
    st.session_state.setdefault("compare_ticker_a", "TCS")
    st.session_state.setdefault("compare_ticker_b", "INFY")

    _html(
        f"""
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:14px;">
          <div>
            <div style="font-size:1.35rem;font-weight:700;color:{T["text"]};letter-spacing:-0.015em;">Head-to-Head Stock Compare</div>
            <div style="font-size:0.84rem;color:{T["text_muted"]};margin-top:2px;">Deterministic Ind-AS fundamentals, DVM scoring, and relative performance across NSE equities.</div>
          </div>
          <span class="mono" style="font-size:0.73rem;padding:4px 10px;border-radius:6px;background:{T["panel"]};border:1px solid {T["border"]};color:{T["text_muted"]};">NSE EOD • DETERMINISTIC ENGINE</span>
        </div>
        """
    )

    with st.container(border=True):
        with st.form("compare_selector_form", border=False):
            ca_col, vs_col, cb_col, go_col, wl_col = st.columns([2.2, 0.35, 2.2, 1.0, 1.65], vertical_alignment="bottom")
            in_a = ca_col.text_input("Equity A (NSE Ticker)", value=st.session_state["compare_ticker_a"]).upper().strip()
            with vs_col:
                _html(f'<div style="text-align:center;font-weight:700;font-size:0.82rem;color:{T["text_muted"]};padding-bottom:10px;">VS</div>')
            in_b = cb_col.text_input("Equity B (NSE Ticker)", value=st.session_state["compare_ticker_b"]).upper().strip()
            go_cmp = go_col.form_submit_button("Compare", type="primary", use_container_width=True)
            add_both = wl_col.form_submit_button("+ Add Both to Watchlist", type="secondary", use_container_width=True)

        if go_cmp or add_both:
            clean_a, clean_b = sanitize_ticker(in_a), sanitize_ticker(in_b)
            if not clean_a or not clean_b:
                st.warning("Enter two valid NSE symbols (e.g., TCS and INFY).")
            elif clean_a == clean_b:
                st.warning("Choose two different NSE equities to compare.")
            else:
                st.session_state["compare_ticker_a"] = clean_a
                st.session_state["compare_ticker_b"] = clean_b
                if add_both:
                    add_to_watchlist(clean_a, user_key)
                    add_to_watchlist(clean_b, user_key)
                    st.toast(f"Added {clean_a} & {clean_b} to Watchlist")
                st.rerun()

        def _set_cmp_preset(a: str, b: str):
            st.session_state["compare_ticker_a"], st.session_state["compare_ticker_b"] = a, b

        presets = [("TCS", "INFY"), ("HDFCBANK", "ICICIBANK"), ("BEL", "HAL"), ("RELIANCE", "ONGC"), ("ITC", "HINDUNILVR")]
        for col, (pa, pb) in zip(st.columns(len(presets)), presets):
            col.button(
                f"{pa} vs {pb}",
                key=f"cmp_pre_{pa}_{pb}",
                type="secondary",
                use_container_width=True,
                on_click=_set_cmp_preset,
                args=(pa, pb),
            )

    sym_a, sym_b = st.session_state["compare_ticker_a"], st.session_state["compare_ticker_b"]
    with st.spinner(f"Loading deterministic comparison for {sym_a} vs {sym_b}..."):
        snap_a = _fetch_compare_snapshot(sym_a)
        snap_b = _fetch_compare_snapshot(sym_b)

    col_va, col_vb = st.columns(2, gap="medium")
    with col_va:
        _render_verdict_card(snap_a, "#2563EB", T, logo_badge_fn, fmt_fn, trigger_analysis_fn, "a")
    with col_vb:
        _render_verdict_card(snap_b, "#10B981", T, logo_badge_fn, fmt_fn, trigger_analysis_fn, "b")

    ma, ca, ta = snap_a.get("market_data") or {}, snap_a.get("computed_metrics") or {}, snap_a.get("financial_tables") or {}
    mb, cb, tb = snap_b.get("market_data") or {}, snap_b.get("computed_metrics") or {}, snap_b.get("financial_tables") or {}
    mcap_a, mcap_b = (ta.get("top_ratios") or {}).get("Market Cap"), (tb.get("top_ratios") or {}).get("Market Cap")
    dd_a = (ca.get("due_diligence_passed", 0) / ca["due_diligence_evaluated"] * 100.0) if ca.get("due_diligence_evaluated") else None
    dd_b = (cb.get("due_diligence_passed", 0) / cb["due_diligence_evaluated"] * 100.0) if cb.get("due_diligence_evaluated") else None

    def _pe_str(d):
        pe, med = d.get("current_pe"), d.get("median_5yr_pe")
        return "N/A" if pe is None else (f"{pe:.1f}x (vs {med:.1f}x)" if med is not None else f"{pe:.1f}x")

    def _dd_str(d, rate):
        e = d.get("due_diligence_evaluated", 0)
        return f"{d.get('due_diligence_passed', 0)} / {e} ({rate:.0f}%)" if e else "N/A"

    rows = [
        ("Market Cap", fmt_fn(mcap_a, " Cr", "₹"), fmt_fn(mcap_b, " Cr", "₹"), _winner(mcap_a, mcap_b, "higher")),
        ("Current P/E vs 5Y Median", _pe_str(ca), _pe_str(cb), _winner(ca.get("current_pe"), cb.get("current_pe"), "lower")),
        ("ROCE %", fmt_fn(ca.get("roce_pct"), "%"), fmt_fn(cb.get("roce_pct"), "%"), _winner(ca.get("roce_pct"), cb.get("roce_pct"), "higher")),
        ("ROE %", fmt_fn(ca.get("roe_pct"), "%"), fmt_fn(cb.get("roe_pct"), "%"), _winner(ca.get("roe_pct"), cb.get("roe_pct"), "higher")),
        ("5Y Sales CAGR", fmt_fn(ca.get("sales_cagr_5y"), "%"), fmt_fn(cb.get("sales_cagr_5y"), "%"), _winner(ca.get("sales_cagr_5y"), cb.get("sales_cagr_5y"), "higher")),
        ("5Y Profit CAGR", fmt_fn(ca.get("profit_cagr_5y"), "%"), fmt_fn(cb.get("profit_cagr_5y"), "%"), _winner(ca.get("profit_cagr_5y"), cb.get("profit_cagr_5y"), "higher")),
        ("CFO / PAT Conversion", fmt_fn(ca.get("cfo_to_pat_ratio"), "x"), fmt_fn(cb.get("cfo_to_pat_ratio"), "x"), _winner(ca.get("cfo_to_pat_ratio"), cb.get("cfo_to_pat_ratio"), "higher")),
        ("Piotroski F-Score", fmt_fn(ca.get("piotroski_f_score"), " / 9"), fmt_fn(cb.get("piotroski_f_score"), " / 9"), _winner(ca.get("piotroski_f_score"), cb.get("piotroski_f_score"), "higher")),
        ("Due Diligence Pass Rate", _dd_str(ca, dd_a), _dd_str(cb, dd_b), _winner(dd_a, dd_b, "higher")),
        ("14-Day RSI", fmt_fn(ma.get("rsi_14")), fmt_fn(mb.get("rsi_14")), _winner(ma.get("rsi_14"), mb.get("rsi_14"), "rsi")),
    ]

    win_bg = "rgba(34, 197, 94, 0.16)" if is_dark else "#ECFDF5"
    win_fg = "#4ADE80" if is_dark else "#14532D"
    win_sty = f"background:{win_bg};color:{win_fg};font-weight:700;"
    base_sty = f"color:{T['text']};"
    tr_html = "".join(
        f'<tr style="border-top:1px solid {T["border"]};">'
        f'<td style="padding:10px 18px;font-size:0.84rem;color:{T["text_muted"]};">{html.escape(m_lbl)}</td>'
        f'<td class="mono" style="padding:10px 18px;font-size:0.85rem;{win_sty if w == "A" else base_sty}">{html.escape(str(va))}</td>'
        f'<td class="mono" style="padding:10px 18px;font-size:0.85rem;{win_sty if w == "B" else base_sty}">{html.escape(str(vb))}</td></tr>'
        for m_lbl, va, vb, w in rows
    )

    _html(
        f"""
        <div class="fg-card" style="padding:0;overflow:hidden;margin:14px 0 18px 0;">
          <div style="display:flex;justify-content:space-between;align-items:center;padding:13px 18px;border-bottom:1px solid {T["border"]};">
            <span style="font-size:0.95rem;font-weight:700;color:{T["text"]};">Fundamental &amp; Technical Matrix</span>
            <span style="display:inline-flex;align-items:center;gap:6px;font-size:0.75rem;color:{T["text_muted"]};">
              <span style="width:11px;height:11px;border-radius:3px;background:{win_bg};border:1px solid {T["border"]};display:inline-block;"></span>Stronger Metric Highlighted
            </span>
          </div>
          <div style="overflow-x:auto;">
            <table style="width:100%;border-collapse:collapse;text-align:left;">
              <thead><tr style="background:{T["table_head"]};">
                <th style="padding:10px 18px;font-size:0.72rem;color:{T["text_muted"]};text-transform:uppercase;width:34%;">Metric</th>
                <th class="mono" style="padding:10px 18px;font-size:0.78rem;color:#2563EB;width:33%;">NSE: {html.escape(sym_a)}</th>
                <th class="mono" style="padding:10px 18px;font-size:0.78rem;color:#10B981;width:33%;">NSE: {html.escape(sym_b)}</th>
              </tr></thead>
              <tbody>{tr_html}</tbody>
            </table>
          </div>
        </div>
        """
    )

    ch_l, ch_r = st.columns(2, gap="medium")
    plot_bg, font_col = T["panel"], T["text_muted"]
    grid_col = "rgba(148,163,184,0.16)" if is_dark else "#E2E8F0"

    with ch_l, st.container(border=True):
        _html(f'<div style="font-size:0.94rem;font-weight:700;color:{T["text"]};">1-Year Relative Performance (Base 100)</div>')
        sa, sb = _parse_close_series(ma), _parse_close_series(mb)
        df_rel = pd.concat([sa.rename(sym_a), sb.rename(sym_b)], axis=1).dropna().tail(252) if len(sa) >= 5 and len(sb) >= 5 else pd.DataFrame()
        if len(df_rel) >= 5:
            na, nb = df_rel[sym_a] / df_rel[sym_a].iloc[0] * 100.0, df_rel[sym_b] / df_rel[sym_b].iloc[0] * 100.0
            fig = go.Figure()
            fig.add_hline(y=100, line_dash="dot", line_color=font_col, opacity=0.5)
            fig.add_trace(go.Scatter(x=na.index, y=na.values, name=f"{sym_a} ({na.iloc[-1]-100:+.1f}%)", line=dict(color="#2563EB", width=2.4)))
            fig.add_trace(go.Scatter(x=nb.index, y=nb.values, name=f"{sym_b} ({nb.iloc[-1]-100:+.1f}%)", line=dict(color="#10B981", width=2.2)))
            fig.update_layout(
                height=300, margin=dict(l=10, r=10, t=22, b=10), paper_bgcolor=plot_bg, plot_bgcolor=plot_bg,
                font=dict(family="JetBrains Mono, monospace", size=11, color=font_col),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                xaxis=dict(showgrid=False), yaxis=dict(gridcolor=grid_col, zeroline=False), hovermode="x unified",
            )
            st.plotly_chart(fig, use_container_width=True, theme=None)
        else:
            st.info("Live overlapping price history unavailable for one or both tickers.")

    with ch_r, st.container(border=True):
        _html(f'<div style="font-size:0.94rem;font-weight:700;color:{T["text"]};">3Y / 5Y / 10Y Sales &amp; Profit CAGR (%)</div>')
        labels = ["3Y Sales", "3Y Profit", "5Y Sales", "5Y Profit", "10Y Sales", "10Y Profit"]
        keys = ["sales_cagr_3y", "profit_cagr_3y", "sales_cagr_5y", "profit_cagr_5y", "sales_cagr_10y", "profit_cagr_10y"]
        va_l, vb_l = [ca.get(k) or 0.0 for k in keys], [cb.get(k) or 0.0 for k in keys]
        fig2 = go.Figure()
        fig2.add_trace(go.Bar(name=sym_a, x=labels, y=va_l, marker_color="#2563EB", text=[f"{v:.1f}%" for v in va_l], textposition="outside"))
        fig2.add_trace(go.Bar(name=sym_b, x=labels, y=vb_l, marker_color="#10B981", text=[f"{v:.1f}%" for v in vb_l], textposition="outside"))
        fig2.update_layout(
            barmode="group", height=300, margin=dict(l=10, r=10, t=26, b=10), paper_bgcolor=plot_bg, plot_bgcolor=plot_bg,
            font=dict(family="JetBrains Mono, monospace", size=11, color=font_col),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            xaxis=dict(showgrid=False), yaxis=dict(gridcolor=grid_col, ticksuffix="%"),
        )
        st.plotly_chart(fig2, use_container_width=True, theme=None)
