import base64
import html
import re

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from config import BASE_DIR
from core.security import sanitize_ticker, sanitize_external_url, check_rate_limit
from core.data_engine.market_pulse import fetch_nse_market_pulse, get_recent_cached_coverage
from core.data_engine.logo_fetcher import fetch_company_logo, get_logo_data_uri
from core.graph.workflow import build_research_graph
from core.report.pdf_generator import generate_institutional_pdf
from core.db import db_get_report, db_save_report
from core.watchlist import get_watchlist, get_watchlist_snapshots, is_in_watchlist, toggle_watchlist
from ui.home_desk import render_home_desk
from ui.compare_view import render_compare_view
from ui.workspace_polish import (
    render_stitch_memo_tearsheet,
    render_memo_tearsheet_header,
    render_trade_plan_strip,
    render_ownership_card,
    pivot_spot_summary,
    render_debate_status_bar,
)

st.set_page_config(
    page_title="FinGraph-India | Institutional Equity Research",
    layout="wide",
    initial_sidebar_state="expanded",
)

# --- FinGraph Production Pre-Login Gate (Landing Page + Auth/Guest) ---
from ui.landing_auth import render_prelogin_gate
if not render_prelogin_gate():
    st.stop()


# --- SESSION STATE DEFAULTS ---
if "theme" not in st.session_state:
    st.session_state["theme"] = "light"
if "theme_anim_seq" not in st.session_state:
    st.session_state["theme_anim_seq"] = 0
if "just_toggled_theme" not in st.session_state:
    st.session_state["just_toggled_theme"] = False
if "active_section" not in st.session_state:
    st.session_state["active_section"] = "Home"
if "sector_filter" not in st.session_state:
    st.session_state["sector_filter"] = "Popular"
if "pending_ticker" not in st.session_state:
    st.session_state["pending_ticker"] = None
if "request_timestamps" not in st.session_state:
    st.session_state["request_timestamps"] = []
if "security_notice" not in st.session_state:
    st.session_state["security_notice"] = None

is_dark = st.session_state["theme"] == "dark"
anim_seq = st.session_state["theme_anim_seq"]
play_wipe = st.session_state["just_toggled_theme"]
st.session_state["just_toggled_theme"] = False


@st.cache_resource(show_spinner=False)
def _cached_research_graph():
    return build_research_graph()


@st.cache_data(ttl=300, max_entries=1, show_spinner=False)
def _cached_market_pulse():
    return fetch_nse_market_pulse()


@st.cache_data(ttl=120, max_entries=4, show_spinner=False)
def _cached_recent_coverage(limit: int = 12):
    return get_recent_cached_coverage(limit=limit)


@st.cache_data(ttl=900, max_entries=12, show_spinner=False)
def _cached_run_pipeline(clean_ticker: str):
    cached_db = db_get_report(clean_ticker, max_age_hours=4.0)
    if cached_db:
        return cached_db
    final_state = _cached_research_graph().invoke({"ticker": clean_ticker})
    db_save_report(clean_ticker, final_state)
    return final_state


@st.cache_data(ttl=900, max_entries=8, show_spinner=False)
def _cached_pdf_bytes(clean_ticker: str) -> bytes:
    final_state = _cached_run_pipeline(clean_ticker)
    return generate_institutional_pdf(final_state)


@st.cache_data(show_spinner=False)
def _get_logo_b64():
    for name in ("logo.png", "logo.jpg", "logo.jpeg"):
        p = BASE_DIR / "assets" / name
        if p.exists():
            ext = "png" if name.endswith("png") else "jpeg"
            return f"data:image/{ext};base64,{base64.b64encode(p.read_bytes()).decode()}"
    return None


# --- DYNAMIC THEME TOKENS (BRIGHT vs NIGHT) ---
T = (
    {
        "bg": "#0D1117",
        "panel": "#131722",
        "panel_alt": "#181D2A",
        "sidebar_bg": "#111622",
        "border": "#262C3A",
        "text": "#F1F5F9",
        "text_muted": "#94A3B8",
        "accent": "#3B82F6",
        "accent_hover": "#2563EB",
        "accent_soft": "rgba(59, 130, 246, 0.16)",
        "green": "#22C55E",
        "green_bg": "rgba(34, 197, 94, 0.14)",
        "red": "#EF4444",
        "red_bg": "rgba(239, 68, 68, 0.14)",
        "amber": "#F59E0B",
        "amber_bg": "rgba(245, 158, 11, 0.14)",
        "table_head": "#1A2030",
        "table_stripe": "#151A26",
        "table_bold_row": "#1C2438",
        "grid": "rgba(148, 163, 184, 0.12)",
        "plotly_tpl": "plotly_dark",
        "toggle_icon_color": "#FBBF24",
    }
    if is_dark
    else {
        "bg": "#F4F6FA",
        "panel": "#FFFFFF",
        "panel_alt": "#F8FAFC",
        "sidebar_bg": "#FFFFFF",
        "border": "#E2E8F0",
        "text": "#0F172A",
        "text_muted": "#64748B",
        "accent": "#2563EB",
        "accent_hover": "#1D4ED8",
        "accent_soft": "#DBEAFE",
        "green": "#15803D",
        "green_bg": "#ECFDF5",
        "red": "#DC2626",
        "red_bg": "#FEF2F2",
        "amber": "#B45309",
        "amber_bg": "#FFFBEB",
        "table_head": "#F8FAFC",
        "table_stripe": "#FAFBFD",
        "table_bold_row": "#F1F5F9",
        "grid": "#EEF2F6",
        "plotly_tpl": "plotly_white",
        "toggle_icon_color": "#334155",
    }
)

# --- RADIAL WIPE TRANSITION CSS ---
wipe_css = ""
wipe_html = ""
if play_wipe and anim_seq > 0:
    if is_dark:
        wipe_css = f"""
        html, body {{
            background-color: #F4F6FA !important;
        }}
        [data-testid="stAppViewContainer"] {{
            animation: fgRadialExpand_{anim_seq} 0.58s cubic-bezier(0.22, 1, 0.36, 1) !important;
        }}
        @keyframes fgRadialExpand_{anim_seq} {{
            0%   {{ clip-path: circle(0% at 38px calc(100vh - 42px)); }}
            99%  {{ clip-path: circle(155% at 38px calc(100vh - 42px)); }}
            100% {{ clip-path: none; }}
        }}
        """
    else:
        wipe_css = f"""
        .fg-wipe-shrink-{anim_seq} {{
            position: fixed;
            inset: 0;
            background: #0D1117;
            z-index: 999999;
            pointer-events: none;
            animation: fgRadialShrink_{anim_seq} 0.58s cubic-bezier(0.22, 1, 0.36, 1) forwards;
        }}
        @keyframes fgRadialShrink_{anim_seq} {{
            0%   {{ clip-path: circle(155% at 38px calc(100vh - 42px)); opacity: 1; }}
            95%  {{ clip-path: circle(0% at 38px calc(100vh - 42px)); opacity: 1; }}
            100% {{ clip-path: circle(0% at 38px calc(100vh - 42px)); opacity: 0; visibility: hidden; }}
        }}
        """
        wipe_html = f'<div class="fg-wipe-shrink-{anim_seq}"></div>'

# --- INSTITUTIONAL SAAS CSS OVERRIDE ---
st.markdown(
    f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;600&display=swap');

    html, body, [class*="css"] {{
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
    }}
    .mono {{
        font-family: 'JetBrains Mono', monospace !important;
    }}

    /* Hide Deploy/Menu/Footer — Keep Sidebar Reopen (>>) Button Visible */
    #MainMenu, footer, [data-testid="stAppDeployButton"], [data-testid="stMainMenu"], [data-testid="stDecoration"] {{
        display: none !important;
    }}
    [data-testid="stHeader"] {{
        background: transparent !important;
        height: 2.5rem !important;
        pointer-events: none;
    }}
    [data-testid="stHeader"] button,
    [data-testid="stExpandSidebarButton"],
    [data-testid="collapsedControl"] {{
        pointer-events: auto !important;
        visibility: visible !important;
        opacity: 1 !important;
        color: {T['text']} !important;
        background-color: {T['panel']} !important;
        border: 1px solid {T['border']} !important;
        border-radius: 8px !important;
        box-shadow: 0 1px 4px rgba(0, 0, 0, 0.14) !important;
    }}
    [data-testid="stExpandSidebarButton"]:hover,
    [data-testid="collapsedControl"]:hover {{
        border-color: {T['accent']} !important;
        color: {T['accent']} !important;
    }}
    [data-testid="stSidebarCollapseButton"] button {{
        color: {T['text_muted']} !important;
    }}

    /* Main Container Tight Top Spacing */
    [data-testid="stAppViewContainer"] {{
        background-color: {T['bg']} !important;
        color: {T['text']} !important;
    }}
    [data-testid="stMainBlockContainer"],
    .stMainBlockContainer,
    .main .block-container {{
        padding-top: 1.0rem !important;
        padding-bottom: 2.2rem !important;
        padding-left: 2.6rem !important;
        padding-right: 2.2rem !important;
        max-width: 1460px !important;
    }}

    /* Sidebar Layout: Eliminate Dead Top Gap, Float << Toggle & Pin Footer to Bottom */
    [data-testid="stSidebar"] {{
        background-color: {T['sidebar_bg']} !important;
        border-right: 1px solid {T['border']} !important;
    }}
    [data-testid="stSidebarHeader"] {{
        height: 0 !important;
        min-height: 0 !important;
        padding: 0 !important;
        margin: 0 !important;
        overflow: visible !important;
        position: relative !important;
    }}
    [data-testid="stSidebarCollapseButton"] {{
        position: absolute !important;
        top: 10px !important;
        right: 10px !important;
        z-index: 30 !important;
    }}
    [data-testid="stSidebarUserContent"] {{
        padding: 12px 14px 14px 14px !important;
    }}
    [data-testid="stSidebarUserContent"] > div > [data-testid="stVerticalBlock"] {{
        min-height: calc(100vh - 28px) !important;
        display: flex !important;
        flex-direction: column !important;
        gap: 0.30rem !important;
    }}
    [data-testid="stSidebar"] [data-testid="stElementContainer"] {{
        flex-shrink: 0 !important;
    }}
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] {{
        overflow: visible !important;
        line-height: 1.45 !important;
    }}
    [data-testid="stSidebar"] * {{
        color: {T['text']};
    }}
    .stTextInput input {{
        background-color: {T['panel_alt']} !important;
        color: {T['text']} !important;
        border: 1px solid {T['border']} !important;
        border-radius: 8px !important;
        font-weight: 500 !important;
        font-size: 0.84rem !important;
        padding: 0.42rem 0.72rem !important;
    }}
    .stTextInput input::placeholder {{
        color: {T['text_muted']} !important;
        opacity: 0.85 !important;
    }}
    .stTextInput input:focus {{
        border-color: {T['accent']} !important;
        box-shadow: 0 0 0 2px {T['accent_soft']} !important;
    }}

    /* Primary CTA Buttons (Royal Blue + White Text) */
    .stButton > button[kind="primary"],
    .stDownloadButton > button[kind="primary"],
    .stFormSubmitButton > button[kind="primaryFormSubmit"] {{
        background-color: {T['accent']} !important;
        color: #FFFFFF !important;
        border: 1px solid {T['accent']} !important;
        border-radius: 8px !important;
        font-weight: 600 !important;
        font-size: 0.84rem !important;
        min-height: 36px !important;
        padding: 0.42rem 0.95rem !important;
        transition: all 0.14s ease !important;
    }}
    .stButton > button[kind="primary"] *,
    .stDownloadButton > button[kind="primary"] *,
    .stFormSubmitButton > button[kind="primaryFormSubmit"] * {{
        color: #FFFFFF !important;
    }}
    .stButton > button[kind="primary"]:hover,
    .stDownloadButton > button[kind="primary"]:hover,
    .stFormSubmitButton > button[kind="primaryFormSubmit"]:hover {{
        background-color: {T['accent_hover']} !important;
        box-shadow: 0 2px 8px rgba(37, 99, 235, 0.22);
    }}

    /* Default Secondary Buttons */
    .stButton > button[kind="secondary"] {{
        background-color: transparent !important;
        color: {T['text_muted']} !important;
        border: 1px solid transparent !important;
        border-radius: 8px !important;
        text-align: left !important;
        justify-content: flex-start !important;
        font-weight: 500 !important;
        font-size: 0.84rem !important;
        min-height: 34px !important;
        padding: 0.36rem 0.72rem !important;
    }}
    .stButton > button[kind="secondary"]:hover {{
        background-color: {T['accent_soft']} !important;
        color: {T['accent']} !important;
    }}

    /* Secondary Action Buttons (High Specificity: White Card + 1px Border) */
    .stFormSubmitButton > button[kind="secondaryFormSubmit"],
    [class*="st-key-hdr_wl_"] .stButton > button[kind="secondary"],
    [class*="st-key-wl_quick_compare"] .stButton > button[kind="secondary"],
    [class*="st-key-cmp_open_"] .stButton > button[kind="secondary"],
    [class*="st-key-cmp_pre_"] .stButton > button[kind="secondary"] {{
        background-color: {T['panel']} !important;
        color: {T['text']} !important;
        border: 1px solid {T['border']} !important;
        border-radius: 8px !important;
        font-weight: 600 !important;
        font-size: 0.81rem !important;
        min-height: 34px !important;
        padding: 0.36rem 0.82rem !important;
        justify-content: center !important;
        text-align: center !important;
    }}
    .stFormSubmitButton > button[kind="secondaryFormSubmit"] * {{
        color: {T['text']} !important;
    }}
    .stFormSubmitButton > button[kind="secondaryFormSubmit"]:hover,
    [class*="st-key-hdr_wl_"] .stButton > button[kind="secondary"]:hover,
    [class*="st-key-wl_quick_compare"] .stButton > button[kind="secondary"]:hover {{
        border-color: {T['accent']} !important;
        background-color: {T['accent_soft']} !important;
        color: {T['accent']} !important;
    }}

    /* Sidebar Navigation: Left-Aligned, Tight & Soft-Blue Active Pill */
    [data-testid="stSidebar"] .stButton > button,
    [data-testid="stSidebar"] .stButton > button[kind="primary"],
    [data-testid="stSidebar"] .stButton > button[kind="secondary"] {{
        justify-content: flex-start !important;
        text-align: left !important;
        min-height: 34px !important;
        padding: 0.36rem 0.72rem !important;
        gap: 0.55rem !important;
    }}
    [data-testid="stSidebar"] .stButton > button > div,
    [data-testid="stSidebar"] .stButton > button p {{
        justify-content: flex-start !important;
        text-align: left !important;
    }}
    [data-testid="stSidebar"] [class*="st-key-nav_"] .stButton > button[kind="primary"],
    [class*="st-key-sec_"] .stButton > button[kind="primary"] {{
        background-color: {T['accent_soft']} !important;
        color: {"#93C5FD" if is_dark else "#1E3A8A"} !important;
        border: 1px solid transparent !important;
        font-weight: 600 !important;
        box-shadow: none !important;
    }}
    [data-testid="stSidebar"] [class*="st-key-nav_"] .stButton > button[kind="primary"] *,
    [class*="st-key-sec_"] .stButton > button[kind="primary"] * {{
        color: {"#93C5FD" if is_dark else "#1E3A8A"} !important;
    }}

    /* Compact Sidebar Watchlist Rows */
    [data-testid="stSidebar"] [class*="st-key-sb_wl_"] .stButton > button[kind="secondary"] {{
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 0.77rem !important;
        font-weight: 600 !important;
        color: {T['text']} !important;
        min-height: 27px !important;
        height: 27px !important;
        padding: 2px 8px !important;
        line-height: 1.2 !important;
    }}

    /* Bottom-Pinned Stitch Sidebar Footer (Dark Mode + Guest Mode) */
    [data-testid="stSidebar"] .st-key-theme_toggle {{
        margin-top: auto !important;
        padding-top: 12px !important;
        border-top: 1px solid {T['border']} !important;
    }}
    [data-testid="stSidebar"] .st-key-theme_toggle .stButton > button[kind="secondary"],
    [data-testid="stSidebar"] .st-key-sb_account_btn .stButton > button[kind="secondary"] {{
        width: 100% !important;
        background-color: {T['panel']} !important;
        color: {T['text']} !important;
        border: 1px solid {T['border']} !important;
        border-radius: 8px !important;
        justify-content: flex-start !important;
        font-size: 0.81rem !important;
        font-weight: 500 !important;
        min-height: 36px !important;
        padding: 0.42rem 0.76rem !important;
    }}
    [data-testid="stSidebar"] .st-key-theme_toggle .stButton > button[kind="secondary"]:hover,
    [data-testid="stSidebar"] .st-key-sb_account_btn .stButton > button[kind="secondary"]:hover {{
        border-color: {T['accent']} !important;
        background-color: {T['accent_soft']} !important;
        color: {T['accent']} !important;
    }}

    /* Home Desk: Sector Tabs, Crisp Bordered Ticker Chips & Card Link Footers */
    [class*="st-key-sec_"] .stButton > button[kind="secondary"],
    [class*="st-key-sec_"] .stButton > button[kind="primary"] {{
        justify-content: center !important;
        text-align: center !important;
        font-size: 0.80rem !important;
        min-height: 32px !important;
        padding: 0.30rem 0.55rem !important;
    }}
    [class*="st-key-chip_"] .stButton > button[kind="secondary"] {{
        background-color: {T['panel']} !important;
        color: {T['text']} !important;
        border: 1px solid {T['border']} !important;
        border-radius: 7px !important;
        font-family: 'JetBrains Mono', monospace !important;
        justify-content: center !important;
        text-align: center !important;
        font-size: 0.77rem !important;
        font-weight: 600 !important;
        min-height: 31px !important;
        padding: 0.26rem 0.5rem !important;
    }}
    [class*="st-key-chip_"] .stButton > button[kind="secondary"]:hover {{
        border-color: {T['accent']} !important;
        background-color: {T['accent_soft']} !important;
        color: {T['accent']} !important;
    }}
    [class*="st-key-cov_"] .stButton > button[kind="secondary"],
    [class*="st-key-wl_open_"] .stButton > button[kind="secondary"] {{
        background-color: {T['panel']} !important;
        color: {T['accent']} !important;
        border: 1px solid {T['border']} !important;
        border-radius: 8px !important;
        justify-content: flex-start !important;
        font-size: 0.79rem !important;
        font-weight: 600 !important;
        min-height: 32px !important;
        padding: 0.28rem 0.72rem !important;
    }}
    [class*="st-key-cov_"] .stButton > button[kind="secondary"]:hover,
    [class*="st-key-wl_open_"] .stButton > button[kind="secondary"]:hover {{
        border-color: {T['accent']} !important;
        background-color: {T['accent_soft']} !important;
    }}
    [class*="st-key-wl_rm_"] .stButton > button[kind="secondary"] {{
        background-color: {T['panel']} !important;
        color: {T['text_muted']} !important;
        border: 1px solid {T['border']} !important;
        border-radius: 8px !important;
        justify-content: center !important;
        min-height: 32px !important;
        padding: 0.28rem 0.25rem !important;
    }}

    /* Stitch Segmented Pill Switcher (Financial Statements) */
    .st-key-fin_stmt_tabs [data-baseweb="button-group"] {{
        background-color: {T['panel']} !important;
        border: 1px solid {T['border']} !important;
        border-radius: 10px !important;
        padding: 4px !important;
        gap: 4px !important;
        width: fit-content !important;
        margin: 4px 0 8px 0 !important;
    }}
    .st-key-fin_stmt_tabs button {{
        border: none !important;
        border-radius: 7px !important;
        background-color: transparent !important;
        color: {T['text_muted']} !important;
        font-size: 0.84rem !important;
        font-weight: 500 !important;
        padding: 0.42rem 0.95rem !important;
        min-height: 34px !important;
        box-shadow: none !important;
    }}
    .st-key-fin_stmt_tabs button:hover {{
        background-color: {T['panel_alt']} !important;
        color: {T['text']} !important;
    }}
    .st-key-fin_stmt_tabs button[kind="segmented_controlActive"],
    .st-key-fin_stmt_tabs button[aria-pressed="true"],
    .st-key-fin_stmt_tabs button[aria-checked="true"] {{
        background-color: {T['accent_soft']} !important;
        color: {"#93C5FD" if is_dark else "#1E3A8A"} !important;
        font-weight: 600 !important;
    }}
    .st-key-fin_stmt_tabs button[kind="segmented_controlActive"] *,
    .st-key-fin_stmt_tabs button[aria-pressed="true"] *,
    .st-key-fin_stmt_tabs button[aria-checked="true"] * {{
        color: {"#93C5FD" if is_dark else "#1E3A8A"} !important;
    }}

    /* Native Bordered Containers */
    [data-testid="stVerticalBlockBorderWrapper"] {{
        background-color: {T['panel']} !important;
        border: 1px solid {T['border']} !important;
        border-radius: 10px !important;
        padding: 6px 10px !important;
    }}

    /* Typography */
    h1, h2, h3, h4, p, li {{
        color: {T['text']} !important;
    }}

    /* Market Pulse Strip */
    .pulse-card {{
        background: {T['panel']};
        border: 1px solid {T['border']};
        border-radius: 10px;
        padding: 11px 14px;
        display: flex;
        justify-content: space-between;
        align-items: center;
    }}
    .pulse-name {{
        font-size: 0.72rem;
        font-weight: 700;
        color: {T['text_muted']};
        letter-spacing: 0.05em;
    }}
    .pulse-val {{
        font-family: 'JetBrains Mono', monospace;
        font-size: 1.06rem;
        font-weight: 700;
        color: {T['text']};
        margin-top: 2px;
    }}

    /* Header Strip */
    .fg-header-bar {{
        background: {T['panel']};
        border: 1px solid {T['border']};
        border-radius: 10px;
        padding: 15px 20px;
        margin-bottom: 12px;
        display: flex;
        flex-wrap: wrap;
        justify-content: space-between;
        align-items: center;
        gap: 12px;
    }}
    .fg-company-name {{
        font-size: 1.30rem;
        font-weight: 700;
        color: {T['text']};
        margin: 0;
        line-height: 1.25;
    }}
    .fg-ticker-tag {{
        display: inline-block;
        background: {T['accent_soft']};
        color: {T['accent']};
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.74rem;
        font-weight: 600;
        padding: 2px 8px;
        border-radius: 6px;
        margin-left: 8px;
        vertical-align: middle;
    }}
    .fg-price-hero {{
        font-family: 'JetBrains Mono', monospace;
        font-size: 1.42rem;
        font-weight: 700;
        color: {T['text']};
    }}
    .fg-sub-meta {{
        font-size: 0.78rem;
        color: {T['text_muted']};
        margin-top: 3px;
    }}

    /* Cards & Pills */
    .fg-card {{
        background: {T['panel']};
        border: 1px solid {T['border']};
        border-radius: 10px;
        padding: 13px 15px;
        margin-bottom: 10px;
    }}
    .fg-label {{
        font-size: 0.72rem;
        font-weight: 600;
        color: {T['text_muted']};
        text-transform: uppercase;
        letter-spacing: 0.05em;
        margin-bottom: 4px;
    }}
    .fg-value {{
        font-family: 'JetBrains Mono', monospace;
        font-size: 1.25rem;
        font-weight: 700;
        color: {T['text']};
        line-height: 1.2;
    }}
    .fg-pill {{
        display: inline-block;
        padding: 2px 8px;
        border-radius: 6px;
        font-size: 0.72rem;
        font-weight: 600;
        margin-top: 6px;
    }}
    .pill-green {{ background: {T['green_bg']}; color: {T['green']}; }}
    .pill-red   {{ background: {T['red_bg']}; color: {T['red']}; }}
    .pill-amber {{ background: {T['amber_bg']}; color: {T['amber']}; }}
    .pill-slate {{ background: {T['panel_alt']}; color: {T['text_muted']}; border: 1px solid {T['border']}; }}

    /* DVM Track */
    .dvm-track {{
        height: 8px;
        border-radius: 99px;
        overflow: hidden;
        background: linear-gradient(90deg, rgba(220,38,38,0.22) 0%, rgba(220,38,38,0.22) 35%, rgba(245,158,11,0.25) 35%, rgba(245,158,11,0.25) 55%, rgba(22,163,74,0.24) 55%, rgba(22,163,74,0.24) 100%);
        margin-top: 8px;
    }}
    .dvm-fill {{
        height: 100%;
        background: {T['accent']};
        border-radius: 99px;
    }}

    /* Screener-Style Financial HTML Table */
    .scr-wrap {{
        background: {T['panel']};
        border: 1px solid {T['border']};
        border-radius: 10px;
        overflow-x: auto;
        margin-bottom: 16px;
    }}
    .scr-title {{
        font-size: 0.95rem;
        font-weight: 700;
        color: {T['text']};
        padding: 11px 16px 9px 16px;
        border-bottom: 1px solid {T['border']};
        display: flex;
        justify-content: space-between;
        align-items: center;
    }}
    .scr-unit {{
        font-size: 0.74rem;
        font-weight: 500;
        color: {T['text_muted']};
    }}
    table.scr-table {{
        width: 100%;
        border-collapse: collapse;
        font-size: 0.83rem;
        font-variant-numeric: tabular-nums;
    }}
    table.scr-table th {{
        background: {T['table_head']};
        color: {T['text_muted']};
        font-weight: 600;
        font-size: 0.74rem;
        text-transform: uppercase;
        letter-spacing: 0.03em;
        padding: 9px 14px;
        text-align: right;
        border-bottom: 1px solid {T['border']};
        white-space: nowrap;
    }}
    table.scr-table th:first-child {{ text-align: left; }}
    table.scr-table td {{
        padding: 8px 14px;
        text-align: right;
        border-bottom: 1px solid {T['border']};
        color: {T['text']};
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.81rem;
        white-space: nowrap;
    }}
    table.scr-table td:first-child {{
        text-align: left;
        font-family: 'Inter', sans-serif;
        font-weight: 500;
        color: {T['text']};
    }}
    table.scr-table tr:nth-child(even) {{ background: {T['table_stripe']}; }}
    table.scr-table tr.scr-bold-row {{ background: {T['table_bold_row']} !important; }}
    table.scr-table tr.scr-bold-row td {{ font-weight: 700 !important; }}
    table.scr-table tr:hover {{ background: {T['accent_soft']} !important; }}
    .val-neg {{ color: {T['red']} !important; }}
    .val-pos {{ color: {T['green']} !important; }}

    /* Inline Mini Sparkline Bars */
    .spark-wrap {{
        display: inline-flex;
        align-items: flex-end;
        gap: 2px;
        height: 16px;
        vertical-align: middle;
    }}
    .spark-bar {{
        width: 4px;
        border-radius: 1px;
        background: {T['accent']};
        opacity: 0.72;
    }}
    .spark-bar.last {{ opacity: 1.0; }}
    .spark-bar.neg {{ background: {T['red']}; }}

    /* Filing Link Item */
    .filing-item {{
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 9px 14px;
        border-bottom: 1px solid {T['border']};
        font-size: 0.84rem;
    }}
    .filing-item a {{
        color: {T['accent']} !important;
        text-decoration: none;
        font-weight: 600;
        font-size: 0.78rem;
        padding: 3px 10px;
        border-radius: 6px;
        background: {T['accent_soft']};
    }}
    .filing-item a:hover {{ text-decoration: underline; }}

    {wipe_css}
    </style>
    {wipe_html}
    """,
    unsafe_allow_html=True,
)


def _fmt(val, suffix="", prefix=""):
    if val is None or val == "Data Unavailable":
        return "Data Unavailable"
    if isinstance(val, float) and val.is_integer():
        return f"{prefix}{int(val):,}{suffix}"
    if isinstance(val, (int, float)):
        return f"{prefix}{val:,.2f}{suffix}" if abs(val) >= 1000 else f"{prefix}{val}{suffix}"
    return f"{prefix}{val}{suffix}"


def _render_card(label: str, value: str, badge_text: str = "", tone: str = "slate"):
    badge_html = f'<div class="fg-pill pill-{tone}">{html.escape(badge_text)}</div>' if badge_text else ""
    card_html = (
        f'<div class="fg-card">'
        f'<div class="fg-label">{html.escape(label)}</div>'
        f'<div class="fg-value">{html.escape(value)}</div>'
        f'{badge_html}</div>'
    )
    st.markdown(card_html, unsafe_allow_html=True)


def _render_dvm_card(title: str, score, grade: str):
    pct = min(100, max(0, float(score))) if score is not None else 0
    tone = "green" if grade == "Good" else ("red" if grade == "Weak" else ("amber" if grade == "Neutral" else "slate"))
    val_txt = f"{score} / 100" if score is not None else "Data Unavailable"
    dvm_html = (
        f'<div class="fg-card">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;">'
        f'<span class="fg-label" style="margin:0;">{html.escape(title)}</span>'
        f'<span class="fg-pill pill-{tone}" style="margin:0;">{html.escape(grade)}</span></div>'
        f'<div class="fg-value" style="margin-top:6px;">{html.escape(val_txt)}</div>'
        f'<div class="dvm-track"><div class="dvm-fill" style="width:{pct}%;"></div></div>'
        f'<div style="display:flex;justify-content:space-between;font-size:0.68rem;color:{T["text_muted"]};margin-top:4px;">'
        f'<span>0 (Weak)</span><span>Medium</span><span>100 (Strong)</span></div></div>'
    )
    st.markdown(dvm_html, unsafe_allow_html=True)


def _flow_badge(val):
    if val is None:
        return "slate", "QoQ: Unavailable"
    if val > 0:
        return "green", f"+{val}% QoQ"
    if val < 0:
        return "red", f"{val}% QoQ"
    return "slate", "0.0% Unchanged"


@st.cache_data(ttl=3600, max_entries=64, show_spinner=False)
def _logo_badge_html(symbol: str, size_px: int = 28, radius_px: int = 6) -> str:
    uri = get_logo_data_uri(symbol)
    if not uri:
        fetch_company_logo(symbol)
        uri = get_logo_data_uri(symbol)
    if uri:
        return (
            f'<img src="{uri}" style="width:{size_px}px;height:{size_px}px;'
            f'border-radius:{radius_px}px;object-fit:contain;background:#ffffff;'
            f'padding:2px;border:1px solid {T["border"]};flex-shrink:0;" />'
        )
    initials = html.escape(symbol[:2])
    font_sz = "0.72rem" if size_px <= 32 else "1.0rem"
    return (
        f'<div style="width:{size_px}px;height:{size_px}px;border-radius:{radius_px}px;'
        f'background:{T["accent_soft"]};color:{T["accent"]};font-weight:700;font-size:{font_sz};'
        f'display:flex;align-items:center;justify-content:center;border:1px solid {T["border"]};'
        f'flex-shrink:0;">{initials}</div>'
    )


def _render_screener_table(title: str, table_dict: dict, unit_label: str = "Figures in Rs. Crores", bold_keywords=None, is_pct_table=False):
    if not table_dict:
        st.info(f"{title} currently unavailable.")
        return

    bold_keywords = bold_keywords or []
    df = pd.DataFrame(table_dict)
    cols = list(df.columns)

    th_html = "<th>Particulars</th><th style='text-align:center;'>Trend</th>" + "".join(
        f"<th>{html.escape(str(col))}</th>" for col in cols
    )

    rows_html = []
    for row_label, row_series in df.iterrows():
        lbl_str = str(row_label).strip()
        is_bold = any(kw.lower() in lbl_str.lower() for kw in bold_keywords)
        is_pct_row = is_pct_table or ("%" in lbl_str) or ("growth" in lbl_str.lower())
        is_count_row = "no. of" in lbl_str.lower() or "shareholders" in lbl_str.lower()

        vals = [pd.to_numeric(row_series.get(c), errors="coerce") for c in cols]
        valid_nums = [abs(v) for v in vals if pd.notna(v)]
        max_abs = max(valid_nums) if valid_nums and max(valid_nums) > 0 else 1.0

        bars = []
        for idx_v, v in enumerate(vals):
            if pd.isna(v):
                bars.append('<span class="spark-bar" style="height:2px;opacity:0.2;"></span>')
            else:
                h_px = max(3, int((abs(v) / max_abs) * 15))
                cls = "spark-bar"
                if idx_v == len(vals) - 1:
                    cls += " last"
                if v < 0:
                    cls += " neg"
                bars.append(f'<span class="{cls}" style="height:{h_px}px;"></span>')
        spark_cell = f'<td style="text-align:center;"><div class="spark-wrap">{"".join(bars)}</div></td>'

        num_cells = []
        for v in vals:
            if pd.isna(v):
                num_cells.append("<td>-</td>")
            else:
                neg_cls = ' class="val-neg"' if v < 0 else ""
                if is_count_row:
                    txt = f"{int(round(v)):,}"
                elif is_pct_row:
                    txt = f"{v:.2f}%" if is_pct_table else f"{v:.1f}%"
                elif abs(v) >= 100 or float(v).is_integer():
                    txt = f"{int(round(v)):,}"
                else:
                    txt = f"{v:,.2f}"
                num_cells.append(f"<td{neg_cls}>{txt}</td>")

        tr_cls = ' class="scr-bold-row"' if is_bold else ""
        rows_html.append(f"<tr{tr_cls}><td>{html.escape(lbl_str)}</td>{spark_cell}{''.join(num_cells)}</tr>")

    table_html = (
        f'<div class="scr-wrap">'
        f'<div class="scr-title"><span>{html.escape(title)}</span>'
        f'<span class="scr-unit">{html.escape(unit_label)}</span></div>'
        f'<table class="scr-table"><thead><tr>{th_html}</tr></thead>'
        f'<tbody>{"".join(rows_html)}</tbody></table></div>'
    )
    st.markdown(table_html, unsafe_allow_html=True)


def _trigger_analysis(ticker: str, rerun: bool = True):
    try:
        clean = sanitize_ticker(ticker)
    except ValueError as err:
        st.session_state["security_notice"] = str(err)
        if rerun:
            st.rerun(scope="app")
        return

    allowed, limit_msg, updated_ts = check_rate_limit(st.session_state.get("request_timestamps", []))
    st.session_state["request_timestamps"] = updated_ts
    if not allowed:
        st.session_state["security_notice"] = limit_msg
        if rerun:
            st.rerun(scope="app")
        return

    st.session_state["security_notice"] = None
    st.session_state["selected_ticker"] = clean
    st.session_state["pending_ticker"] = clean
    st.session_state["active_section"] = "Overview & Memo"
    if rerun:
        st.rerun(scope="app")


def _set_active_section(sec: str):
    st.session_state["active_section"] = sec


def _toggle_theme_cb():
    st.session_state["theme"] = "light" if st.session_state.get("theme") == "dark" else "dark"
    st.session_state["theme_anim_seq"] = st.session_state.get("theme_anim_seq", 0) + 1
    st.session_state["just_toggled_theme"] = True


def _toggle_hdr_wl_cb(sym: str, ukey: str):
    added = toggle_watchlist(sym, ukey)
    st.toast(f"{'Added' if added else 'Removed'} {sym} {'to' if added else 'from'} Watchlist")


def _on_sb_search():
    q = str(st.session_state.get("sb_quick_search", "")).upper().strip()
    if q and q != st.session_state.get("_last_sb_q", ""):
        st.session_state["_last_sb_q"] = q
        _trigger_analysis(q, rerun=False)


logo_b64 = _get_logo_b64()

# =============================================================================
# SIDEBAR WORKSPACE
# =============================================================================
with st.sidebar:
    if logo_b64:
        brand_icon = f'<img src="{logo_b64}" style="width:32px;height:32px;border-radius:50%;object-fit:cover;border:1px solid {T["border"]};background:#fff;" />'
    else:
        brand_icon = f'<div style="width:32px;height:32px;border-radius:8px;background:{T["accent"]};color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:0.8rem;">FG</div>'

    st.markdown(
        f'<div style="display:flex;align-items:center;gap:10px;padding:2px 0 12px 0;margin-bottom:8px;">'
        f'{brand_icon}'
        f'<span style="font-size:0.98rem;font-weight:700;color:{T["text"]};letter-spacing:-0.015em;">FinGraph-India</span></div>',
        unsafe_allow_html=True,
    )

    # Slim Stitch Enter-to-Search input (single-pass on_change callback)
    st.text_input(
        "Search NSE",
        label_visibility="collapsed",
        placeholder="Search NSE ticker...",
        key="sb_quick_search",
        on_change=_on_sb_search,
    )

    user_key = st.session_state.get("user_email", "guest")

    NAV_ICONS = {
        "Home": ":material/home:",
        "Compare Equities": ":material/compare_arrows:",
        "Overview & Memo": ":material/article:",
        "Due Diligence & Growth": ":material/fact_check:",
        "Charts & Technicals": ":material/candlestick_chart:",
        "Bull vs. Bear Debate": ":material/balance:",
        "Financial Statements": ":material/table_chart:",
        "Statutory Disclosures": ":material/gavel:",
    }
    for item in ["Home", "Compare Equities"]:
        is_active = st.session_state["active_section"] == item
        st.button(
            item,
            icon=NAV_ICONS[item],
            key=f"nav_{item}",
            type="primary" if is_active else "secondary",
            use_container_width=True,
            on_click=_set_active_section,
            args=(item,),
        )

    if "research_result" in st.session_state:
        act_res = st.session_state["research_result"]
        act_sym = act_res.get("ticker", "")
        act_chg = (act_res.get("market_data") or {}).get("day_change_pct")
        chg_txt = f"{act_chg:+.2f}%" if act_chg is not None else ""
        chg_col = T["green"] if (act_chg or 0) >= 0 else T["red"]
        st.markdown(
            f'<div style="display:flex;justify-content:space-between;align-items:center;font-size:0.70rem;font-weight:700;color:{T["text_muted"]};letter-spacing:0.05em;margin:8px 2px 6px 2px;padding:10px 0 4px 0;line-height:1.4;border-top:1px solid {T["border"]};">'
            f'<span class="mono">NSE: {html.escape(act_sym)}</span>'
            f'<span class="mono" style="color:{chg_col};">{chg_txt}</span></div>',
            unsafe_allow_html=True,
        )
        for item in [
            "Overview & Memo",
            "Due Diligence & Growth",
            "Charts & Technicals",
            "Bull vs. Bear Debate",
            "Financial Statements",
            "Statutory Disclosures",
        ]:
            is_active = st.session_state["active_section"] == item
            st.button(
                item,
                icon=NAV_ICONS[item],
                key=f"nav_{item}",
                type="primary" if is_active else "secondary",
                use_container_width=True,
                on_click=_set_active_section,
                args=(item,),
            )

    sb_wl = get_watchlist(user_key)
    sb_snaps = get_watchlist_snapshots(sb_wl[:6], _cached_recent_coverage(limit=12))
    st.markdown(
        f'<div style="display:flex;justify-content:space-between;align-items:center;font-size:0.69rem;font-weight:600;color:{T["text_muted"]};text-transform:uppercase;letter-spacing:0.06em;margin:8px 2px 6px 2px;padding:10px 0 4px 0;line-height:1.4;border-top:1px solid {T["border"]};">'
        f'<span>Watchlist</span><span class="mono">{len(sb_wl)}</span></div>',
        unsafe_allow_html=True,
    )
    for snap in sb_snaps:
        w_sym = snap["symbol"]
        w_chg = snap.get("day_change_pct")
        w_lbl = f"{w_sym:<11} {w_chg:+.2f}%" if w_chg is not None else w_sym
        st.button(
            w_lbl,
            key=f"sb_wl_{w_sym}",
            type="secondary",
            use_container_width=True,
            on_click=_trigger_analysis,
            args=(w_sym, False),
        )

    # Stitch Stacked Sidebar Footer (Dark Mode + Guest/Account Chip)
    st.button(
        "Light Mode" if is_dark else "Dark Mode",
        icon=":material/light_mode:" if is_dark else ":material/dark_mode:",
        key="theme_toggle",
        type="secondary",
        use_container_width=True,
        on_click=_toggle_theme_cb,
    )

    auth_mode = st.session_state.get("auth_mode", "guest")
    acct_lbl = "Guest Mode • Sign In" if auth_mode == "guest" else f"{str(user_key)[:16]} • Sign Out"
    acct_ico = ":material/login:" if auth_mode == "guest" else ":material/logout:"
    if st.button(acct_lbl, icon=acct_ico, key="sb_account_btn", type="secondary", use_container_width=True):
        st.session_state.pop("auth_mode", None)
        st.session_state.pop("user_email", None)
        st.session_state["prelogin_view"] = "auth" if auth_mode == "guest" else "landing"
        if auth_mode == "google" and hasattr(st, "logout"):
            st.logout()
        else:
            st.rerun()

# =============================================================================
if st.session_state.get("security_notice"):
    st.warning(st.session_state["security_notice"])
    st.session_state["security_notice"] = None

# UNIFIED PIPELINE EXECUTION
# =============================================================================
if st.session_state.get("pending_ticker"):
    run_sym = st.session_state["pending_ticker"]
    st.session_state["pending_ticker"] = None
    with st.status(f"Running autonomous due diligence pipeline for {run_sym}...", expanded=True) as status:
        st.write("Step 1: Fetching market OHLCV telemetry, moving averages, and financial statements...")
        st.write("Step 2: Computing 10-Point Due Diligence, Piotroski F-Score, and DVM rating...")
        st.write("Step 3: Synthesizing Bull vs. Bear debate and compiling 5-page institutional PDF report...")
        try:
            final_state = _cached_run_pipeline(run_sym)
            _cached_recent_coverage.clear()
            st.session_state["research_result"] = final_state
            st.session_state["active_section"] = "Overview & Memo"
            status.update(
                label=f"Analysis ready for {final_state['company_name']} ({run_sym})",
                state="complete",
                expanded=False,
            )
            st.rerun()
        except Exception:
            status.update(label="Unable to complete analysis", state="error")
            st.error(f"Could not retrieve live research data for '{html.escape(run_sym)}'. Please verify the NSE symbol and try again.")


# =============================================================================
# VIEW 0 & COMPARE WORKSPACE (STITCH SCREENS 3 & 4)
# =============================================================================
user_key = st.session_state.get("user_email", "guest")

if st.session_state["active_section"] == "Compare Equities":
    render_compare_view(T=T, is_dark=is_dark, logo_badge_fn=_logo_badge_html, fmt_fn=_fmt, trigger_analysis_fn=_trigger_analysis, user_key=user_key)
elif st.session_state["active_section"] == "Home" or "research_result" not in st.session_state:
    render_home_desk(
        T=T, is_dark=is_dark, pulse_data=_cached_market_pulse(), recent_cov=_cached_recent_coverage(limit=8),
        logo_badge_fn=_logo_badge_html, fmt_fn=_fmt, trigger_analysis_fn=_trigger_analysis, user_key=user_key,
    )


# =============================================================================
# ACTIVE EQUITY ANALYSIS WORKSPACE (VIEWS 1 - 6)
# =============================================================================
else:
    res = st.session_state["research_result"]
    m = res["market_data"]
    c = res["computed_metrics"]
    t = res["financial_tables"]
    s = res["statutory_context"]
    top_r = t.get("top_ratios", {})

    hdr_col, btn_col = st.columns([3.8, 1.6])
    with hdr_col:
        chg = m.get("day_change_pct")
        chg_html = ""
        if chg is not None:
            c_cls = "pill-green" if chg >= 0 else "pill-red"
            chg_html = f'<span class="fg-pill {c_cls}" style="margin:0 0 0 8px;">{chg:+.2f}%</span>'
        mcap_str = _fmt(top_r.get("Market Cap"), " Cr", "Rs. ")
        stock_logo_html = _logo_badge_html(res["ticker"], size_px=46, radius_px=10)
        hdr_html = (
            f'<div class="fg-header-bar">'
            f'<div style="display:flex;align-items:center;gap:14px;">{stock_logo_html}'
            f'<div><div class="fg-company-name">{html.escape(res["company_name"])}'
            f'<span class="fg-ticker-tag">NSE: {html.escape(res["ticker"])}</span></div>'
            f'<div class="fg-sub-meta">Market Cap: {mcap_str} &nbsp;|&nbsp; '
            f'52W Range: {_fmt(m.get("low_52w"), prefix="Rs. ")} - {_fmt(m.get("high_52w"), prefix="Rs. ")} &nbsp;|&nbsp; '
            f'P/E: {_fmt(c.get("current_pe"), "x")} &nbsp;|&nbsp; ROCE: {_fmt(c.get("roce_pct"), "%")}</div>'
            f'</div></div>'
            f'<div style="text-align:right;"><span class="fg-price-hero">{_fmt(m.get("ltp"), prefix="₹")}</span>{chg_html}'
            f'<div class="fg-sub-meta">As of {html.escape(str(m.get("as_of_date", "N/A")))}</div></div>'
            f'</div>'
        )
        st.markdown(hdr_html, unsafe_allow_html=True)

    with btn_col:
        st.markdown('<div style="height:6px;"></div>', unsafe_allow_html=True)
        wl_lbl = "✓ Watching" if is_in_watchlist(res["ticker"], user_key) else "+ Watchlist"
        st.button(
            wl_lbl,
            key=f"hdr_wl_{res['ticker']}",
            type="secondary",
            use_container_width=True,
            on_click=_toggle_hdr_wl_cb,
            args=(res["ticker"], user_key),
        )
        st.download_button(
            label="Export PDF Report",
            data=lambda t=res["ticker"]: _cached_pdf_bytes(t),
            file_name=f"{res['ticker']}_Equity_Research_Report.pdf",
            mime="application/pdf",
            type="primary",
            use_container_width=True,
        )

    if not m.get("telemetry_available"):
        st.warning("Live price telemetry is currently unavailable for this ticker. Displaying Fundamental & Due Diligence metrics.")
    if not c.get("fundamentals_available"):
        st.warning("Fundamental financial tables are unavailable for this ticker. Verify the NSE symbol and try again.")

    k1, k2, k3, k4, k5, k6 = st.columns(6)
    with k1:
        pct_h = m.get("pct_from_52w_high")
        _render_card("52W Drawdown", _fmt(pct_h, "%"), f"High: {_fmt(m.get('high_52w'), prefix='₹')}", "green" if (pct_h is not None and pct_h >= -10) else "red")
    with k2:
        _render_card("200-EMA", _fmt(m.get("ema_200"), prefix="₹"), f"50-SMA: {_fmt(m.get('sma_50'), prefix='₹')}", "slate")
    with k3:
        reg = m.get("trend_regime", "DATA_UNAVAILABLE")
        _render_card("14-Day RSI", _fmt(m.get("rsi_14")), reg.replace("_", " "), "green" if "BULLISH" in reg else ("red" if "BEARISH" in reg else "slate"))
    with k4:
        comp = c.get("composite_fingraph_score")
        _render_card("FinGraph Score", _fmt(comp, "/100"), f"DVM: {c.get('dvm_code', '---')}", "green" if (comp and comp >= 65) else ("amber" if (comp and comp >= 45) else "red"))
    with k5:
        fs = c.get("piotroski_f_score")
        _render_card("Piotroski F-Score", _fmt(fs, " / 9"), f"CFO/PAT: {_fmt(c.get('cfo_to_pat_ratio'), 'x')}", "green" if (fs is not None and fs >= 7) else ("amber" if (fs is not None and fs >= 4) else "red"))
    with k6:
        dd_p, dd_e = c.get("due_diligence_passed", 0), c.get("due_diligence_evaluated", 0)
        _render_card("Due Diligence", f"{dd_p} / {dd_e}", f"of {c.get('due_diligence_total', 10)} Criteria", "green" if (dd_e > 0 and dd_p / dd_e >= 0.7) else ("amber" if (dd_e > 0 and dd_p / dd_e >= 0.5) else "red"))

    section = st.session_state["active_section"]

    if section == "Overview & Memo":
        d1, d2, d3 = st.columns(3)
        with d1:
            _render_dvm_card("Durability Score (D)", c.get("durability_score"), c.get("durability_grade", "Unavailable"))
        with d2:
            _render_dvm_card("Valuation Score (V)", c.get("valuation_score"), c.get("valuation_grade", "Unavailable"))
        with d3:
            _render_dvm_card("Momentum Score (M)", c.get("momentum_score"), c.get("momentum_grade", "Unavailable"))

        render_stitch_memo_tearsheet(res, m, c, top_r, T, _fmt)
        with st.expander("View Full Raw LangGraph Arbiter Memo", expanded=False):
            st.markdown(res["final_memo"])

    elif section == "Due Diligence & Growth":
        dd_list = c.get("due_diligence_checklist", [])
        if dd_list:
            rows_dd = []
            for item in dd_list:
                st_val = item["Status"]
                pill_cls = "pill-green" if st_val == "PASS" else ("pill-red" if st_val == "FAIL" else "pill-slate")
                rows_dd.append(
                    f'<tr><td>{html.escape(item["Ratio"])}</td>'
                    f'<td style="text-align:left;font-family:Inter,sans-serif;color:{T["text_muted"]};">{html.escape(item["Minimum Criteria"])}</td>'
                    f'<td style="text-align:left;">{html.escape(item["Observed Value"])}</td>'
                    f'<td style="text-align:center;"><span class="fg-pill {pill_cls}" style="margin:0;">{st_val}</span></td></tr>'
                )
            dd_pct = round((dd_p / dd_e) * 100.0, 1) if dd_e > 0 else 0.0
            sec_mode = "Banking / NBFC Model" if c.get("is_banking") else "Standard Corporate"
            dd_table_html = (
                f'<div class="scr-wrap"><div class="scr-title">'
                f'<span>10-Point Institutional Due Diligence Checklist</span>'
                f'<span class="scr-unit">{dd_pct}% Passed ({dd_p}/{dd_e}) • {sec_mode}</span></div>'
                f'<div style="height:4px;width:100%;background:{T["panel_alt"]};">'
                f'<div style="height:100%;width:{min(max(dd_pct,0),100):.1f}%;background:{T["green"]};"></div></div>'
                f'<table class="scr-table"><thead><tr><th>Ratio / Metric</th>'
                f'<th style="text-align:left;">Minimum Criteria</th>'
                f'<th style="text-align:left;">Observed Value</th>'
                f'<th style="text-align:center;">Status</th></tr></thead>'
                f'<tbody>{"".join(rows_dd)}</tbody></table></div>'
            )
            st.markdown(dd_table_html, unsafe_allow_html=True)

        g_left, g_right = st.columns([1.2, 1.0])
        with g_left:
            horizons = ["3-Year CAGR", "5-Year CAGR", "10-Year CAGR"]
            s_vals = [c.get("sales_cagr_3y") or 0, c.get("sales_cagr_5y") or 0, c.get("sales_cagr_10y") or 0]
            p_vals = [c.get("profit_cagr_3y") or 0, c.get("profit_cagr_5y") or 0, c.get("profit_cagr_10y") or 0]
            fig_cagr = go.Figure()
            fig_cagr.add_trace(go.Bar(name="Sales CAGR %", x=horizons, y=s_vals, marker_color=T["accent"], text=[f"{v:.1f}%" for v in s_vals], textposition="outside"))
            fig_cagr.add_trace(go.Bar(name="Profit CAGR %", x=horizons, y=p_vals, marker_color=T["green"], text=[f"{v:.1f}%" for v in p_vals], textposition="outside"))
            fig_cagr.update_layout(
                title="Multi-Horizon Compounding Growth (CAGR %)",
                barmode="group",
                height=310,
                template=T["plotly_tpl"],
                paper_bgcolor=T["panel"],
                plot_bgcolor=T["panel"],
                font=dict(color=T["text"], family="Inter"),
                margin=dict(l=16, r=16, t=44, b=16),
                legend=dict(orientation="h", y=1.10, x=0),
                yaxis=dict(gridcolor=T["grid"]),
            )
            st.plotly_chart(fig_cagr, use_container_width=True, theme=None)

        with g_right:
            r1, r2 = st.columns(2)
            with r1:
                ic_raw = c.get("interest_coverage_ratio")
                ic_disp = "Debt-Free" if ic_raw == 999.0 else _fmt(ic_raw, "x")
                de_val = c.get("debt_to_equity")
                _render_card("Interest Coverage", ic_disp, f"Debt / Equity: {_fmt(de_val, 'x')}", "green" if (de_val is not None and de_val < 0.5) else "amber")
            with r2:
                pb_disc = c.get("pbv_vs_median_pct")
                _render_card("P/BV vs 5Y Median", _fmt(c.get("current_pbv"), "x"), f"Med: {_fmt(c.get('median_5yr_pbv'), 'x')} ({_fmt(pb_disc, '%')})", "green" if (pb_disc is not None and pb_disc < -10) else "slate")

            render_ownership_card(c, T, _fmt, _flow_badge)

    elif section == "Charts & Technicals":
        chart_records = m.get("chart_series", [])
        if chart_records:
            cdf = pd.DataFrame(chart_records)
            fig_pv = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.03, row_heights=[0.76, 0.24])

            if all(k in cdf.columns for k in ("open", "high", "low", "close")):
                fig_pv.add_trace(
                    go.Candlestick(
                        x=cdf["date"],
                        open=cdf["open"],
                        high=cdf["high"],
                        low=cdf["low"],
                        close=cdf["close"],
                        name="OHLC",
                        increasing_line_color="#16A34A",
                        decreasing_line_color="#DC2626",
                        increasing_fillcolor="#16A34A",
                        decreasing_fillcolor="#DC2626",
                    ),
                    row=1, col=1,
                )
                vol_colors = ["rgba(22,163,74,0.45)" if cl >= op else "rgba(220,38,38,0.45)" for cl, op in zip(cdf["close"], cdf["open"])]
            else:
                fig_pv.add_trace(go.Scatter(x=cdf["date"], y=cdf["close"], name="Close", line=dict(color=T["accent"], width=2)), row=1, col=1)
                vol_colors = "rgba(148,163,184,0.4)"

            fig_pv.add_trace(go.Scatter(x=cdf["date"], y=cdf["sma_50"], name="50-SMA", line=dict(color="#F59E0B", width=1.4)), row=1, col=1)
            fig_pv.add_trace(go.Scatter(x=cdf["date"], y=cdf["ema_200"], name="200-EMA", line=dict(color=T["accent"], width=1.5, dash="dot")), row=1, col=1)
            fig_pv.add_trace(go.Bar(x=cdf["date"], y=cdf["volume"], name="Volume", marker_color=vol_colors), row=2, col=1)

            y_min = min(cdf["low"].min() if "low" in cdf else cdf["close"].min(), cdf["sma_50"].min(), cdf["ema_200"].min()) * 0.97
            y_max = max(cdf["high"].max() if "high" in cdf else cdf["close"].max(), cdf["sma_50"].max(), cdf["ema_200"].max()) * 1.03
            fig_pv.update_yaxes(range=[y_min, y_max], side="right", gridcolor=T["grid"], row=1, col=1)
            fig_pv.update_yaxes(side="right", gridcolor=T["grid"], row=2, col=1)
            fig_pv.update_xaxes(rangeslider_visible=False)
            fig_pv.update_layout(
                title=f"{res['ticker']} Daily Candlestick Chart • 50-SMA & 200-EMA Overlay",
                height=470,
                template=T["plotly_tpl"],
                paper_bgcolor=T["panel"],
                plot_bgcolor=T["panel"],
                font=dict(color=T["text"], family="Inter"),
                hovermode="x unified",
                legend=dict(orientation="h", y=1.06, x=0, font=dict(color=T["text"])),
                margin=dict(l=14, r=14, t=68, b=14),
            )
            st.plotly_chart(fig_pv, use_container_width=True, theme=None)
        else:
            st.info("OHLCV candlestick chart unavailable for this ticker.")

        pnl_dict = t.get("profit_loss", {})
        if pnl_dict:
            pnl_df = pd.DataFrame(pnl_dict)
            annual_cols = [col for col in pnl_df.columns if "TTM" not in str(col).upper()]
            if annual_cols:
                pnl_plot = pnl_df[annual_cols]
                rev_rows = [idx for idx in pnl_plot.index if any(k in str(idx).lower() for k in ["sales", "revenue", "interest earned"])]
                pat_rows = [idx for idx in pnl_plot.index if "net profit" in str(idx).lower()]
                opm_rows = [idx for idx in pnl_plot.index if any(k in str(idx).lower() for k in ["opm %", "financing margin"])]

                if rev_rows and pat_rows:
                    years = list(pnl_plot.columns)
                    rev_v = pd.to_numeric(pnl_plot.loc[rev_rows[0]], errors="coerce").fillna(0).tolist()
                    pat_v = pd.to_numeric(pnl_plot.loc[pat_rows[0]], errors="coerce").fillna(0).tolist()
                    fig_fin = make_subplots(specs=[[{"secondary_y": True}]])
                    fig_fin.add_trace(go.Bar(name="Sales / Revenue (₹ Cr)", x=years, y=rev_v, marker_color=T["accent"], text=[f"{v:,.0f}" for v in rev_v], textposition="outside"), secondary_y=False)
                    fig_fin.add_trace(go.Bar(name="Net Profit (₹ Cr)", x=years, y=pat_v, marker_color=T["green"], text=[f"{v:,.0f}" for v in pat_v], textposition="outside"), secondary_y=False)
                    if opm_rows:
                        opm_v = pd.to_numeric(pnl_plot.loc[opm_rows[0]], errors="coerce").fillna(0).tolist()
                        fig_fin.add_trace(go.Scatter(name="OPM (%)", x=years, y=opm_v, mode="lines+markers+text", text=[f"{v:.0f}%" for v in opm_v], textposition="top center", line=dict(color=T["amber"], width=2.2)), secondary_y=True)
                    fig_fin.update_layout(
                        title="5-Year Revenue vs. Net Profit (Grouped) & Operating Margin (%)",
                        barmode="group",
                        height=360,
                        template=T["plotly_tpl"],
                        paper_bgcolor=T["panel"],
                        plot_bgcolor=T["panel"],
                        font=dict(color=T["text"], family="Inter"),
                        legend=dict(orientation="h", y=1.06, x=0, font=dict(color=T["text"])),
                        margin=dict(l=14, r=14, t=68, b=14),
                    )
                    fig_fin.update_yaxes(title_text="₹ Cr", gridcolor=T["grid"], secondary_y=False)
                    fig_fin.update_yaxes(title_text="OPM %", showgrid=False, rangemode="tozero", ticksuffix="%", secondary_y=True)
                    st.plotly_chart(fig_fin, use_container_width=True, theme=None)

        mc1, mc2, mc3 = st.columns(3)
        ltp_v = m.get("ltp")
        for col_obj, title_m, mat_dict in [
            (mc1, "Simple Moving Averages (SMA)", m.get("sma_matrix", {})),
            (mc2, "Exponential Moving Averages (EMA)", m.get("ema_matrix", {})),
        ]:
            with col_obj:
                if mat_dict:
                    r_html = []
                    for k, v in mat_dict.items():
                        bull = ltp_v is not None and ltp_v >= v
                        sig_cls = "pill-green" if bull else "pill-red"
                        sig_lbl = "BULLISH" if bull else "BEARISH"
                        r_html.append(f'<tr><td>{k}</td><td>₹{v:,.2f}</td><td style="text-align:center;"><span class="fg-pill {sig_cls}" style="margin:0;">{sig_lbl}</span></td></tr>')
                    st.markdown(
                        f'<div class="scr-wrap"><div class="scr-title"><span>{title_m}</span></div><table class="scr-table"><thead><tr><th>Period</th><th>Level</th><th style="text-align:center;">Signal</th></tr></thead><tbody>{"".join(r_html)}</tbody></table></div>',
                        unsafe_allow_html=True,
                    )
        with mc3:
            pivs = m.get("pivots", {})
            if pivs:
                p_html = []
                for k, v in pivs.items():
                    cls = "val-neg" if k.startswith("R") else ("val-pos" if k.startswith("S") else "")
                    p_html.append(f'<tr><td>{k}</td><td class="{cls}">₹{v:,.2f}</td></tr>')
                spot_note = pivot_spot_summary(ltp_v, pivs)
                foot_html = (
                    f'<div class="mono" style="padding:8px 14px;font-size:0.74rem;color:{T["text_muted"]};'
                    f'background:{T["panel_alt"]};border-top:1px solid {T["border"]};">{html.escape(spot_note)}</div>'
                    if spot_note else ""
                )
                st.markdown(
                    f'<div class="scr-wrap"><div class="scr-title"><span>Classic Pivot Levels</span></div>'
                    f'<table class="scr-table"><thead><tr><th>Level</th><th>Price</th></tr></thead>'
                    f'<tbody>{"".join(p_html)}</tbody></table>{foot_html}</div>',
                    unsafe_allow_html=True,
                )

    elif section == "Bull vs. Bear Debate":
        render_debate_status_bar(res, c, T)
        b_col, r_col = st.columns(2)
        with b_col:
            with st.container(border=True):
                st.markdown(f'<div style="border-top:3px solid {T["green"]};padding-top:10px;"></div>', unsafe_allow_html=True)
                st.markdown("#### Bullish Researcher Agent")
                st.markdown(res["bull_thesis"])
                st.markdown("##### Piotroski F-Score Passed Criteria")
                for item in c.get("f_score_breakdown", []):
                    st.markdown(f"- {item}")

        with r_col:
            with st.container(border=True):
                st.markdown(f'<div style="border-top:3px solid {T["red"]};padding-top:10px;"></div>', unsafe_allow_html=True)
                st.markdown("#### Bearish & Forensic Auditor Agent")
                st.markdown(res["bear_thesis"])
                st.markdown("##### Automated Forensic Red Flags")
                flags = c.get("forensic_red_flags", [])
                if flags:
                    for fl in flags:
                        st.markdown(f"- {fl}")
                else:
                    st.markdown("- No acute balance-sheet accounting red flags detected.")

    elif section == "Financial Statements":
        cg1, cg2, cg3, cg4 = st.columns(4)
        with cg1:
            _render_card("Compounded Sales Growth", f"5Y: {_fmt(c.get('sales_cagr_5y'), '%')}", f"10Y: {_fmt(c.get('sales_cagr_10y'), '%')} | 3Y: {_fmt(c.get('sales_cagr_3y'), '%')}")
        with cg2:
            _render_card("Compounded Profit Growth", f"5Y: {_fmt(c.get('profit_cagr_5y'), '%')}", f"10Y: {_fmt(c.get('profit_cagr_10y'), '%')} | 3Y: {_fmt(c.get('profit_cagr_3y'), '%')}")
        with cg3:
            _render_card("Valuation Multiple", f"P/E: {_fmt(c.get('current_pe'), 'x')}", f"5Y Median: {_fmt(c.get('median_5yr_pe'), 'x')}")
        with cg4:
            _render_card("Return on Equity", f"ROE: {_fmt(c.get('roe_pct'), '%')}", f"ROCE: {_fmt(c.get('roce_pct'), '%')}")

        @st.fragment
        def _render_financial_tabs(tables: dict):
            fin_opts = ["Annual P&L", "Balance Sheet", "Cash Flows", "Shareholding Pattern"]
            fin_sel = st.segmented_control(
                "Financial Statement",
                options=fin_opts,
                default=st.session_state.get("_fin_tab", "Annual P&L"),
                selection_mode="single",
                label_visibility="collapsed",
                key="fin_stmt_tabs",
            )
            if fin_sel:
                st.session_state["_fin_tab"] = fin_sel
            else:
                fin_sel = st.session_state.get("_fin_tab", "Annual P&L")

            if fin_sel == "Annual P&L":
                _render_screener_table(
                    "Profit & Loss Statement",
                    tables.get("profit_loss", {}),
                    unit_label="Consolidated Figures in Rs. Crores",
                    bold_keywords=["Sales", "Revenue", "Operating Profit", "Profit before tax", "Net Profit", "EPS"],
                )
            elif fin_sel == "Balance Sheet":
                _render_screener_table(
                    "Balance Sheet",
                    tables.get("balance_sheet", {}),
                    unit_label="Figures in Rs. Crores",
                    bold_keywords=["Equity Capital", "Reserves", "Borrowings", "Total Liabilities", "Total Assets"],
                )
            elif fin_sel == "Cash Flows":
                _render_screener_table(
                    "Cash Flow Statement",
                    tables.get("cash_flow", {}),
                    unit_label="Figures in Rs. Crores",
                    bold_keywords=["Cash from Operating Activity", "Net Cash Flow"],
                )
            else:
                _render_screener_table(
                    "Quarterly Shareholding Pattern",
                    tables.get("shareholding", {}),
                    unit_label="Numbers in percentages",
                    bold_keywords=["Promoters", "FIIs", "DIIs"],
                    is_pct_table=True,
                )

        _render_financial_tabs(t)

    elif section == "Statutory Disclosures":
        p_col, c_col = st.columns(2)
        with p_col:
            with st.container(border=True):
                st.markdown(f'<div style="border-top:3px solid {T["green"]};padding-top:10px;"></div>', unsafe_allow_html=True)
                st.markdown("#### Key Statutory Strengths")
                pros = s.get("screener_pros", [])
                if pros:
                    for p in pros:
                        st.markdown(f"- {p}")
                else:
                    st.write("No statutory strengths listed.")
        with c_col:
            with st.container(border=True):
                st.markdown(f'<div style="border-top:3px solid {T["red"]};padding-top:10px;"></div>', unsafe_allow_html=True)
                st.markdown("#### Key Statutory Cautions")
                cons = s.get("screener_cons", [])
                if cons:
                    for cn in cons:
                        st.markdown(f"- {cn}")
                else:
                    st.write("No statutory cautions listed.")

        docs = s.get("recent_statutory_filings", [])
        if docs:
            link_rows = []
            for raw_doc in docs:
                match = re.match(r"^(.*?)\s*\(([^()]+)\)$", raw_doc)
                if match:
                    title_txt, href = match.group(1).strip(), match.group(2).strip()
                    full_url = sanitize_external_url(href)
                    if full_url:
                        link_rows.append(
                            f'<div class="filing-item"><span>{html.escape(title_txt)}</span>'
                            f'<a href="{html.escape(full_url)}" target="_blank" rel="noopener noreferrer">Open Document</a></div>'
                        )
                    else:
                        link_rows.append(f'<div class="filing-item"><span>{html.escape(title_txt)}</span></div>')
                else:
                    link_rows.append(f'<div class="filing-item"><span>{html.escape(raw_doc)}</span></div>')
            st.markdown(
                f'<div class="scr-wrap"><div class="scr-title"><span>Exchange Filings, Concalls &amp; Credit Ratings</span><span class="scr-unit">VERIFIED HTTPS LINKS</span></div>{"".join(link_rows)}</div>',
                unsafe_allow_html=True,
            )
        else:
            st.info("Recent exchange disclosures unavailable.")
