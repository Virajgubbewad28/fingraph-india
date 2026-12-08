import html
import streamlit as st

from core.watchlist import (
    get_watchlist,
    get_watchlist_snapshots,
    remove_from_watchlist,
)


def _html(markup: str) -> None:
    clean = "\n".join(line.lstrip() for line in markup.splitlines() if line.strip())
    st.markdown(clean, unsafe_allow_html=True)


SECTORS = {
    "Popular": ["TCS", "RELIANCE", "HDFCBANK", "BEL", "INFY", "ITC"],
    "IT Services": ["TCS", "INFY", "HCLTECH", "WIPRO", "TECHM", "LTIM"],
    "Defence & PSU": ["BEL", "HAL", "BHEL", "NTPC", "ONGC", "SBIN"],
    "Banking": ["HDFCBANK", "ICICIBANK", "SBIN", "AXISBANK", "KOTAKBANK", "INDUSINDBK"],
    "Auto & FMCG": ["MARUTI", "M&M", "BAJAJ-AUTO", "ITC", "HINDUNILVR", "NESTLEIND"],
}


def render_home_desk(
    T: dict,
    is_dark: bool,
    pulse_data: list,
    recent_cov: list,
    logo_badge_fn,
    fmt_fn,
    trigger_analysis_fn,
    user_key: str = "guest",
) -> None:
    # 1. Live NSE Market Pulse Row
    p_cols = st.columns(4)
    for col, idx_item in zip(p_cols, pulse_data):
        val = idx_item.get("value")
        chg = idx_item.get("change_pct")
        val_str = f"{val:,.2f}" if val is not None else "Unavailable"
        if chg is not None:
            pill_cls = "pill-green" if chg >= 0 else "pill-red"
            pill_txt = f"{chg:+.2f}%"
        else:
            pill_cls = "pill-slate"
            pill_txt = "--"
        with col:
            _html(
                f"""
                <div class="pulse-card">
                  <div>
                    <div class="pulse-name">{html.escape(str(idx_item["name"]))}</div>
                    <div class="pulse-val">{val_str}</div>
                  </div>
                  <span class="fg-pill {pill_cls}" style="margin:0;">{pill_txt}</span>
                </div>
                """
            )

    st.markdown('<div style="height:16px;"></div>', unsafe_allow_html=True)

    # 2. Compact Equity Research Desk Command Card
    with st.container(border=True):
        _html(
            f"""
            <div style="display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:8px;margin-bottom:12px;">
              <div>
                <div style="font-size:1.25rem;font-weight:700;color:{T["text"]};letter-spacing:-0.015em;">Equity Research Desk</div>
                <div style="font-size:0.84rem;color:{T["text_muted"]};margin-top:2px;">
                  Enter any NSE symbol for deterministic 10-point due diligence, Bull vs. Bear synthesis, and 5-page PDF export.
                </div>
              </div>
              <span class="mono" style="font-size:0.72rem;padding:3px 9px;border-radius:6px;background:{T["panel_alt"]};border:1px solid {T["border"]};color:{T["text_muted"]};">
                NSE EOD • IND-AS AUDITED
              </span>
            </div>
            """
        )

        with st.form("hero_search_form", clear_on_submit=False, border=False):
            s_in, s_btn = st.columns([4.4, 1.2])
            with s_in:
                hero_ticker = (
                    st.text_input(
                        "Search NSE Equity",
                        label_visibility="collapsed",
                        placeholder="Enter NSE ticker e.g., TCS, BEL, HDFCBANK, RELIANCE, HAL...",
                    )
                    .upper()
                    .strip()
                )
            with s_btn:
                submitted = st.form_submit_button("Analyze Equity", type="primary", use_container_width=True)
            if submitted and hero_ticker:
                trigger_analysis_fn(hero_ticker)

        @st.fragment
        def _render_sector_picks():
            def _set_sector(name: str):
                st.session_state["sector_filter"] = name

            sec_cols = st.columns(len(SECTORS))
            for col, sec_name in zip(sec_cols, SECTORS.keys()):
                is_sel = st.session_state.get("sector_filter", "Popular") == sec_name
                col.button(
                    sec_name,
                    key=f"sec_{sec_name}",
                    type="primary" if is_sel else "secondary",
                    use_container_width=True,
                    on_click=_set_sector,
                    args=(sec_name,),
                )

            picks = SECTORS.get(st.session_state.get("sector_filter", "Popular"), SECTORS["Popular"])
            chip_cols = st.columns(len(picks))
            for col, sym in zip(chip_cols, picks):
                if col.button(sym, key=f"chip_{sym}", type="secondary", use_container_width=True):
                    trigger_analysis_fn(sym)

        _render_sector_picks()

    # 3. My Watchlist Horizontal Strip
    wl_syms = get_watchlist(user_key)
    wl_snaps = get_watchlist_snapshots(wl_syms, recent_cov)

    wl_hdr_l, wl_hdr_r = st.columns([4.2, 1.3], vertical_alignment="center")
    with wl_hdr_l:
        _html(
            f"""
            <div style="display:flex;align-items:center;gap:10px;margin:20px 0 8px 2px;">
              <span style="font-size:0.78rem;font-weight:700;color:{T["text_muted"]};text-transform:uppercase;letter-spacing:0.06em;">My Watchlist</span>
              <span class="mono" style="font-size:0.72rem;padding:2px 8px;border-radius:999px;background:{T["panel_alt"]};border:1px solid {T["border"]};color:{T["text_muted"]};">{len(wl_syms)}</span>
            </div>
            """
        )
    with wl_hdr_r:
        if len(wl_syms) >= 2:
            def _go_compare(a: str, b: str):
                st.session_state["compare_ticker_a"] = a
                st.session_state["compare_ticker_b"] = b
                st.session_state["active_section"] = "Compare Equities"

            st.button(
                f"Compare {wl_syms[0]} vs {wl_syms[1]}",
                key="wl_quick_compare",
                type="secondary",
                use_container_width=True,
                on_click=_go_compare,
                args=(wl_syms[0], wl_syms[1]),
            )

    if wl_snaps:
        wl_cols = st.columns(4)
        for idx, item in enumerate(wl_snaps[:8]):
            with wl_cols[idx % 4]:
                sym = item["symbol"]
                chg = item.get("day_change_pct")
                if chg is not None:
                    c_cls = "pill-green" if chg >= 0 else "pill-red"
                    chg_pill = f'<span class="fg-pill {c_cls}" style="margin:0;">{chg:+.2f}%</span>'
                else:
                    chg_pill = '<span class="fg-pill pill-slate" style="margin:0;">NSE</span>'

                badge = logo_badge_fn(sym, size_px=30, radius_px=7)
                _html(
                    f"""
                    <div class="fg-card" style="margin-bottom:6px;padding:14px;">
                      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
                        <div style="display:flex;align-items:center;gap:8px;min-width:0;">
                          {badge}
                          <span class="mono" style="font-weight:700;font-size:0.92rem;color:{T["text"]};">{html.escape(sym)}</span>
                        </div>
                        {chg_pill}
                      </div>
                      <div style="display:flex;justify-content:space-between;align-items:baseline;">
                        <span class="mono" style="font-weight:700;font-size:0.98rem;color:{T["text"]};">{fmt_fn(item.get("ltp"), prefix="₹")}</span>
                        <span class="mono" style="font-size:0.74rem;color:{T["text_muted"]};">P/E {fmt_fn(item.get("pe"), "x")}</span>
                      </div>
                    </div>
                    """
                )
                b_open, b_rm = st.columns([3.2, 1.0])
                with b_open:
                    st.button(
                        "Open →",
                        key=f"wl_open_{sym}_{idx}",
                        type="secondary",
                        use_container_width=True,
                        on_click=trigger_analysis_fn,
                        args=(sym, False),
                    )
                with b_rm:
                    st.button(
                        "×",
                        key=f"wl_rm_{sym}_{idx}",
                        help=f"Remove {sym}",
                        type="secondary",
                        use_container_width=True,
                        on_click=remove_from_watchlist,
                        args=(sym, user_key),
                    )
    else:
        st.caption("Your watchlist is empty. Open any NSE equity report and click **+ Watchlist** to pin it here.")

    # 4. Recent Coverage Desk Grid
    if recent_cov:
        _html(
            f"""
            <div style="display:flex;justify-content:space-between;align-items:center;margin:24px 0 10px 2px;">
              <span style="font-size:0.78rem;font-weight:700;color:{T["text_muted"]};text-transform:uppercase;letter-spacing:0.06em;">Recent Coverage Desk</span>
              <span class="mono" style="font-size:0.74rem;color:{T["text_muted"]};">{len(recent_cov)} Audited Equities</span>
            </div>
            """
        )
        cov_cols = st.columns(4)
        for idx, item in enumerate(recent_cov):
            with cov_cols[idx % 4]:
                chg = item.get("day_change_pct")
                if chg is not None:
                    c_cls = "pill-green" if chg >= 0 else "pill-red"
                    chg_pill = f'<span class="fg-pill {c_cls}" style="margin:0;">{chg:+.2f}%</span>'
                else:
                    chg_pill = ""

                cov_badge = logo_badge_fn(item["symbol"], size_px=34, radius_px=8)
                _html(
                    f"""
                    <div class="fg-card" style="margin-bottom:6px;padding:15px;">
                      <div style="display:flex;justify-content:space-between;align-items:center;">
                        <div style="display:flex;align-items:center;gap:9px;min-width:0;">
                          {cov_badge}
                          <span class="mono" style="font-weight:700;font-size:0.95rem;color:{T["accent"]};">{html.escape(item["symbol"])}</span>
                        </div>
                        {chg_pill}
                      </div>
                      <div style="font-size:0.78rem;color:{T["text_muted"]};white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin:6px 0 10px 0;">
                        {html.escape(item["name"])}
                      </div>
                      <div style="display:flex;justify-content:space-between;align-items:baseline;">
                        <span class="mono" style="font-weight:700;font-size:1.02rem;color:{T["text"]};">{fmt_fn(item.get("ltp"), prefix="₹")}</span>
                        <span class="mono" style="font-size:0.72rem;color:{T["text_muted"]};">P/E {fmt_fn(item.get("pe"), "x")} | ROCE {fmt_fn(item.get("roce"), "%")}</span>
                      </div>
                    </div>
                    """
                )
                st.button(
                    f"Open {item['symbol']} Report →",
                    key=f"cov_{item['symbol']}",
                    type="secondary",
                    use_container_width=True,
                    on_click=trigger_analysis_fn,
                    args=(item["symbol"], False),
                )
