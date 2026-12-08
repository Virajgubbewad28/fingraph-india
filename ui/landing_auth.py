import base64
import html
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from config import BASE_DIR


def _html(markup: str) -> None:
    clean = "\n".join(line.lstrip() for line in markup.splitlines() if line.strip())
    st.markdown(clean, unsafe_allow_html=True)


def _logo_b64() -> str:
    for name in ("logo.png", "logo.jpg", "logo.jpeg"):
        p = BASE_DIR / "assets" / name
        if p.exists():
            ext = "png" if name.endswith("png") else "jpeg"
            return f"data:image/{ext};base64,{base64.b64encode(p.read_bytes()).decode()}"
    return ""


@st.cache_data(ttl=60, show_spinner=False)
def _fetch_landing_pulse() -> list:
    defaults = [
        {"name": "NIFTY 50", "price": "25,514.30", "pct": 1.14},
        {"name": "NIFTY BANK", "price": "63,063.00", "pct": 1.65},
        {"name": "NIFTY IT", "price": "30,919.45", "pct": -1.10},
        {"name": "INDIA VIX", "price": "16.11", "pct": 3.47},
    ]
    try:
        from core.data_engine.market_pulse import fetch_nse_market_pulse
        data = fetch_nse_market_pulse()
        if isinstance(data, list) and len(data) >= 4:
            out = []
            for d, item in zip(defaults, data[:4]):
                v = item.get("value")
                c = item.get("change_pct")
                out.append({
                    "name": str(item.get("name") or d["name"]),
                    "price": f"{float(v):,.2f}" if v is not None else d["price"],
                    "pct": round(float(c), 2) if c is not None else d["pct"],
                })
            return out
    except Exception:
        pass
    return defaults


def _bind_smooth_scroll() -> None:
    """Binds navbar anchor links to scroll Streamlit's inner scroll container smoothly."""
    components.html(
        """
        <script>
        (function() {
          const doc = window.parent.document;
          const bind = () => {
            doc.querySelectorAll('a.fg-scroll-link').forEach((a) => {
              if (a.dataset.fgBound) return;
              a.dataset.fgBound = '1';
              a.addEventListener('click', (e) => {
                e.preventDefault();
                const id = a.getAttribute('data-target');
                const target = doc.getElementById(id);
                if (target) {
                  target.scrollIntoView({ behavior: 'smooth', block: 'start' });
                }
              });
            });
          };
          bind();
          setTimeout(bind, 350);
          setTimeout(bind, 900);
        })();
        </script>
        """,
        height=0,
    )


def _try_google_oauth() -> bool:
    try:
        if hasattr(st, "user") and getattr(st.user, "is_logged_in", False):
            st.session_state["auth_mode"] = "google"
            st.session_state["user_email"] = getattr(st.user, "email", "user@fingraph.in")
            return True
    except Exception:
        pass
    return False


def _trigger_google_login() -> None:
    try:
        if hasattr(st, "login"):
            st.login("google")
            return
    except Exception:
        pass
    st.session_state["oauth_notice"] = (
        "Google OAuth activates automatically once Client ID/Secret are added in Streamlit Cloud Secrets. "
        "Use Continue as Guest (Live Demo) for instant local access."
    )


def _render_auth_screen(is_dark: bool, logo: str) -> None:
    right_bg = "#0B1120" if is_dark else "#F8FAFC"
    card_bg = "#111827" if is_dark else "#FFFFFF"
    card_bd = "#1E293B" if is_dark else "#E2E8F0"
    txt = "#F8FAFC" if is_dark else "#0F172A"
    muted = "#94A3B8" if is_dark else "#475569"

    _html(
        f"""
        <style>
        #MainMenu, footer, [data-testid="stHeader"], [data-testid="stSidebar"], [data-testid="stDecoration"] {{
            display: none !important;
        }}
        [data-testid="stAppViewContainer"] {{
            background: linear-gradient(90deg, #0D1117 0%, #0D1117 45%, {right_bg} 45%, {right_bg} 100%) !important;
            min-height: 100vh !important;
        }}
        [data-testid="stMainBlockContainer"], .main .block-container {{
            padding: 0 !important;
            max-width: 100% !important;
        }}
        /* Right-side centered Auth card container */
        .fg-auth-card-wrap [data-testid="stVerticalBlockBorderWrapper"] {{
            background: {card_bg} !important;
            border: 1px solid {card_bd} !important;
            border-radius: 12px !important;
            padding: 28px 28px 24px 28px !important;
            box-shadow: 0 4px 20px rgba(15,23,42,0.06) !important;
            max-width: 410px !important;
            margin: 0 auto !important;
        }}
        .st-key-auth_google_btn button {{
            background: {card_bg} !important;
            color: {txt} !important;
            border: 1px solid {card_bd} !important;
            border-radius: 8px !important;
            font-weight: 600 !important;
            padding: 0.56rem 1rem !important;
        }}
        .st-key-auth_guest_btn button {{
            background: #2563EB !important;
            color: #FFFFFF !important;
            border: none !important;
            border-radius: 8px !important;
            font-weight: 600 !important;
            padding: 0.58rem 1rem !important;
        }}
        .st-key-auth_guest_btn button * {{ color: #FFFFFF !important; }}
        .st-key-auth_back_btn button {{
            background: transparent !important;
            color: #94A3B8 !important;
            border: 1px solid #262C36 !important;
            border-radius: 7px !important;
            font-size: 0.78rem !important;
            padding: 0.28rem 0.7rem !important;
        }}
        .st-key-auth_theme_btn button {{
            background: {card_bg} !important;
            color: {muted} !important;
            border: 1px solid {card_bd} !important;
            border-radius: 7px !important;
            font-size: 0.78rem !important;
            padding: 0.28rem 0.7rem !important;
        }}
        </style>
        """
    )

    left_col, right_col = st.columns([4.5, 5.5], gap="small")

    with left_col:
        logo_img = (
            f'<img src="{logo}" style="width:28px;height:28px;border-radius:50%;object-fit:cover;background:#fff;" />'
            if logo
            else '<div style="width:28px;height:28px;border-radius:50%;background:#1E293B;color:#60A5FA;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:12px;">FG</div>'
        )
        _html(
            f"""
            <div style="min-height:92vh;padding:34px 48px;display:flex;flex-direction:column;justify-content:space-between;color:#F8FAFC;">
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <div style="display:flex;align-items:center;gap:10px;">
                  {logo_img}
                  <span style="font-size:15px;font-weight:700;color:#F8FAFC;">FinGraph-India</span>
                </div>
                <span style="font-family:'JetBrains Mono',monospace;font-size:11px;color:#94A3B8;border:1px solid #262C36;background:#161B22;padding:4px 10px;border-radius:6px;">NSE TERMINAL</span>
              </div>

              <div style="margin:auto 0;padding:24px 0;">
                <h1 style="font-size:28px;font-weight:700;color:#FFFFFF;letter-spacing:-0.02em;margin:0 0 12px 0;">Research Smarter on NSE Equities</h1>
                <p style="font-size:14px;line-height:1.65;color:#94A3B8;max-width:410px;margin:0 0 28px 0;">
                  Deterministic Pandas valuation models paired with adversarial Bull vs. Bear LangGraph agents&mdash;zero hallucinated numbers.
                </p>
                <div style="display:flex;flex-direction:column;gap:14px;font-size:14px;color:#E2E8F0;">
                  <div style="display:flex;align-items:center;gap:10px;">
                    <span style="width:20px;height:20px;border-radius:50%;background:#14532D;color:#4ADE80;display:inline-flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;">&#10003;</span>
                    <span>Save Custom NSE Watchlists</span>
                  </div>
                  <div style="display:flex;align-items:center;gap:10px;">
                    <span style="width:20px;height:20px;border-radius:50%;background:#14532D;color:#4ADE80;display:inline-flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;">&#10003;</span>
                    <span>Side-by-Side Head-to-Head Stock Compare</span>
                  </div>
                  <div style="display:flex;align-items:center;gap:10px;">
                    <span style="width:20px;height:20px;border-radius:50%;background:#14532D;color:#4ADE80;display:inline-flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;">&#10003;</span>
                    <span>1-Click 5-Page Institutional PDF Exports</span>
                  </div>
                </div>
              </div>

              <div style="background:#161B22;border:1px solid #262C36;border-radius:10px;padding:14px 16px;">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;font-family:'JetBrains Mono',monospace;font-size:12px;">
                  <span style="color:#F8FAFC;font-weight:600;">NSE: TCS &nbsp;<span style="color:#94A3B8;font-weight:400;">&#8377;2,664.60</span></span>
                  <span style="background:#14532D;color:#4ADE80;padding:2px 8px;border-radius:4px;font-size:11px;font-weight:700;">VERIFIED &bull; 88.7/100</span>
                </div>
                <div style="font-size:12px;color:#94A3B8;line-height:1.5;">
                  Bull vs. Bear Audit: 8/10 Due Diligence checks passed. Deterministic Audit Gate verified with zero arithmetic drift.
                </div>
              </div>
            </div>
            """
        )
        b_pad, b_col, _ = st.columns([0.5, 2.2, 4.0])
        with b_col:
            if st.button("← Back to Landing", key="auth_back_btn"):
                st.session_state["prelogin_view"] = "landing"
                st.rerun()

    with right_col:
        _, t_col = st.columns([4.5, 1.2])
        with t_col:
            st.markdown('<div style="height:18px;"></div>', unsafe_allow_html=True)
            if st.button("Light" if is_dark else "Dark", key="auth_theme_btn"):
                st.session_state["theme"] = "light" if is_dark else "dark"
                st.rerun()

        st.markdown('<div style="height:14vh;"></div>', unsafe_allow_html=True)
        _, mid_c, _ = st.columns([0.9, 3.6, 0.9])
        with mid_c:
            st.markdown('<div class="fg-auth-card-wrap">', unsafe_allow_html=True)
            with st.container(border=True):
                _html(
                    f"""
                    <div style="margin-bottom:18px;">
                      <div style="font-size:21px;font-weight:700;color:{txt};margin-bottom:6px;">Access Your Research Desk</div>
                      <div style="font-size:13.5px;line-height:1.55;color:{muted};">
                        Sign in to sync your watchlist and saved reports, or jump straight into the live terminal.
                      </div>
                    </div>
                    """
                )
                if st.button("Continue with Google", key="auth_google_btn", use_container_width=True):
                    _trigger_google_login()

                _html(
                    f'<div style="display:flex;align-items:center;gap:10px;margin:12px 0;color:{muted};font-size:12px;">'
                    f'<div style="flex:1;height:1px;background:{card_bd};"></div><span>or</span><div style="flex:1;height:1px;background:{card_bd};"></div></div>'
                )

                if st.button("Continue as Guest (Live Demo)", key="auth_guest_btn", type="primary", use_container_width=True):
                    st.session_state["auth_mode"] = "guest"
                    st.session_state["user_email"] = "guest"
                    st.rerun()

                _html(
                    f'<div style="text-align:center;font-size:12px;color:{muted};margin-top:10px;">'
                    f'Instant access to all NSE reports without an account.</div>'
                )
                if st.session_state.get("oauth_notice"):
                    st.info(st.session_state.pop("oauth_notice"))
            st.markdown("</div>", unsafe_allow_html=True)

            _html(
                f'<div style="text-align:center;font-size:11.5px;color:{muted};max-width:360px;margin:16px auto 0 auto;line-height:1.5;">'
                f'Protected by OAuth 2.0 &amp; XSRF security. Educational research platform&mdash;not SEBI investment advice.</div>'
            )


def _render_landing_page(is_dark: bool, logo: str) -> None:
    T = (
        {"bg": "#0B1120", "card": "#111827", "alt": "#1E293B", "border": "#1E293B", "text": "#F8FAFC", "muted": "#94A3B8", "blue": "#3B82F6", "blue_soft": "rgba(59,130,246,0.16)", "green": "#4ADE80", "green_bg": "#14532D", "red": "#F87171", "red_bg": "#7F1D1D"}
        if is_dark
        else {"bg": "#F4F6FA", "card": "#FFFFFF", "alt": "#F8FAFC", "border": "#E2E8F0", "text": "#0F172A", "muted": "#475569", "blue": "#2563EB", "blue_soft": "#DBEAFE", "green": "#15803D", "green_bg": "#DCFCE7", "red": "#DC2626", "red_bg": "#FEE2E2"}
    )

    _html(
        f"""
        <style>
        #MainMenu, footer, [data-testid="stHeader"], [data-testid="stSidebar"], [data-testid="stDecoration"] {{
            display: none !important;
        }}
        [data-testid="stAppViewContainer"] {{ background: {T['bg']} !important; color: {T['text']} !important; }}
        [data-testid="stMainBlockContainer"], .main .block-container {{
            padding: 0.75rem 2.2rem 2.5rem 2.2rem !important;
            max-width: 100% !important;
            width: 100% !important;
        }}
        .fg-mono {{ font-family: 'JetBrains Mono', monospace !important; }}
        .fg-card {{
            background: {T['card']};
            border: 1px solid {T['border']};
            border-radius: 12px;
        }}
        a.fg-scroll-link {{
            color: {T['muted']};
            text-decoration: none;
            font-size: 13.5px;
            font-weight: 500;
            cursor: pointer;
        }}
        a.fg-scroll-link:hover {{ color: {T['blue']}; }}
        .st-key-lp_get_started button, .st-key-lp_hero_google button {{
            background: {T['blue']} !important; color: #FFFFFF !important; border: none !important; border-radius: 8px !important; font-weight: 600 !important;
        }}
        .st-key-lp_get_started button *, .st-key-lp_hero_google button * {{ color: #FFFFFF !important; }}
        .st-key-lp_signin button, .st-key-lp_theme button, .st-key-lp_hero_guest button {{
            background: {T['card']} !important; color: {T['text']} !important; border: 1px solid {T['border']} !important; border-radius: 8px !important; font-weight: 600 !important;
        }}
        </style>
        """
    )

    # 1. Top Navigation Bar
    n_brand, n_links, n_theme, n_in, n_start = st.columns([2.4, 3.2, 0.9, 1.1, 1.3], vertical_alignment="center")
    with n_brand:
        l_img = f'<img src="{logo}" style="width:28px;height:28px;border-radius:50%;object-fit:cover;background:#fff;border:1px solid {T["border"]};" />' if logo else ""
        _html(f'<div style="display:flex;align-items:center;gap:9px;">{l_img}<span style="font-size:16px;font-weight:700;color:{T["text"]};">FinGraph-India</span></div>')
    with n_links:
        _html(
            '<div style="display:flex;justify-content:center;gap:26px;">'
            '<a class="fg-scroll-link" data-target="fg-features" href="#fg-features">Features</a>'
            '<a class="fg-scroll-link" data-target="fg-architecture" href="#fg-architecture">Architecture</a>'
            '<a class="fg-scroll-link" data-target="fg-pdf" href="#fg-pdf">5-Page PDF Dossier</a>'
            '</div>'
        )
    with n_theme:
        if st.button("Light" if is_dark else "Dark", key="lp_theme", use_container_width=True):
            st.session_state["theme"] = "light" if is_dark else "dark"
            st.rerun()
    with n_in:
        if st.button("Sign In", key="lp_signin", use_container_width=True):
            st.session_state["prelogin_view"] = "auth"
            st.rerun()
    with n_start:
        if st.button("Get Started", key="lp_get_started", type="primary", use_container_width=True):
            st.session_state["prelogin_view"] = "auth"
            st.rerun()

    # 2. Live NSE Market Pulse Ribbon
    pulse = _fetch_landing_pulse()
    pills = ""
    for item in pulse:
        pos = item["pct"] >= 0
        bg, fg = (T["green_bg"], T["green"]) if pos else (T["red_bg"], T["red"])
        pills += (
            f'<div style="display:flex;align-items:center;gap:8px;padding:4px 10px;border-radius:6px;background:{T["alt"]};border:1px solid {T["border"]};">'
            f'<span class="fg-mono" style="font-size:11px;color:{T["muted"]};">{html.escape(item["name"])}</span>'
            f'<span class="fg-mono" style="font-size:12px;font-weight:700;color:{T["text"]};">{html.escape(item["price"])}</span>'
            f'<span class="fg-mono" style="font-size:11px;font-weight:700;padding:1px 6px;border-radius:4px;background:{bg};color:{fg};">{item["pct"]:+.2f}%</span></div>'
        )
    _html(
        f"""
        <div class="fg-card" style="padding:10px 16px;margin:14px 0 34px 0;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;">
          <span class="fg-mono" style="font-size:11px;font-weight:700;color:{T["muted"]};">&#9679; NSE MARKET PULSE</span>
          <div style="display:flex;flex-wrap:wrap;gap:10px;">{pills}</div>
        </div>
        """
    )

    # 3. Hero Section
    h_left, h_right = st.columns([5.4, 4.6], gap="large")
    with h_left:
        _html(
            f"""
            <span style="display:inline-block;font-size:12px;font-weight:600;color:{T["blue"]};background:{T["blue_soft"]};padding:5px 12px;border-radius:999px;margin-bottom:16px;">
              LangGraph Multi-Agent Research Engine
            </span>
            <h1 style="font-size:44px;line-height:1.12;font-weight:700;letter-spacing:-0.025em;color:{T["text"]};margin:0 0 16px 0;">
              Institutional NSE Equity Research.<br>Zero Hallucinations.
            </h1>
            <p style="font-size:15.5px;line-height:1.65;color:{T["muted"]};margin:0 0 24px 0;max-width:520px;">
              Deterministic Pandas financial math paired with adversarial Bull vs. Bear AI agents.
              Every Ind-AS ratio, valuation multiple, and 5-page PDF research memo is audited against ground-truth NSE data before synthesis.
            </p>
            """
        )
        c1, c2 = st.columns([1, 1], gap="small")
        with c1:
            if st.button("Sign In with Google", key="lp_hero_google", type="primary", use_container_width=True):
                st.session_state["prelogin_view"] = "auth"
                st.rerun()
        with c2:
            if st.button("Explore Guest Demo", key="lp_hero_guest", use_container_width=True):
                st.session_state["auth_mode"] = "guest"
                st.session_state["user_email"] = "guest"
                st.rerun()

        _html(
            f'<div style="display:flex;flex-wrap:wrap;gap:16px;margin-top:16px;font-size:12.5px;color:{T["muted"]};">'
            f'<span><b style="color:{T["blue"]};">&#10003;</b> Ind-AS Ground-Truth Audited</span>'
            f'<span><b style="color:{T["blue"]};">&#10003;</b> 5-Page Institutional PDF Memo</span>'
            f'<span><b style="color:{T["blue"]};">&#10003;</b> Banking &amp; NBFC Sector-Aware</span></div>'
        )

    with h_right:
        _html(
            f"""
            <div class="fg-card" style="padding:22px;box-shadow:0 8px 24px rgba(15,23,42,0.06);">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;padding-bottom:14px;border-bottom:1px solid {T["border"]};">
                <div>
                  <div class="fg-mono" style="font-size:11.5px;color:{T["muted"]};">NSE: TCS &bull; IT Services</div>
                  <div style="font-size:16px;font-weight:700;color:{T["text"]};margin-top:3px;">Tata Consultancy Services</div>
                </div>
                <div style="text-align:right;">
                  <div class="fg-mono" style="font-size:18px;font-weight:700;color:{T["text"]};">&#8377;2,664.60</div>
                  <div class="fg-mono" style="font-size:11.5px;font-weight:600;color:{T["green"]};">+4.66% (1D)</div>
                </div>
              </div>
              <div style="display:flex;justify-content:space-between;align-items:center;background:{T["alt"]};border:1px solid {T["border"]};border-radius:8px;padding:12px 14px;margin:14px 0;">
                <div>
                  <div style="font-size:11px;color:{T["muted"]};">Composite Score</div>
                  <div class="fg-mono" style="font-size:20px;font-weight:700;color:{T["text"]};">88.7/100</div>
                </div>
                <span class="fg-mono" style="font-size:11px;font-weight:700;padding:4px 10px;border-radius:999px;background:{T["green_bg"]};color:{T["green"]};">&#10003; PASS 8/10 Due Diligence</span>
              </div>
              <div style="display:flex;flex-direction:column;gap:11px;">
                <div><div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:4px;"><span>Durability (Financial Health)</span><span class="fg-mono" style="color:{T["green"]};font-weight:600;">86.2/100</span></div><div style="height:6px;border-radius:999px;background:{T["alt"]};"><div style="width:86%;height:100%;background:{T["green"]};border-radius:999px;"></div></div></div>
                <div><div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:4px;"><span>Valuation (Intrinsic Margin)</span><span class="fg-mono" style="color:{T["blue"]};font-weight:600;">89.8/100</span></div><div style="height:6px;border-radius:999px;background:{T["alt"]};"><div style="width:90%;height:100%;background:{T["blue"]};border-radius:999px;"></div></div></div>
                <div><div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:4px;"><span>Momentum (Technical &amp; Flows)</span><span class="fg-mono" style="color:#D97706;font-weight:600;">91.8/100</span></div><div style="height:6px;border-radius:999px;background:{T["alt"]};"><div style="width:92%;height:100%;background:#D97706;border-radius:999px;"></div></div></div>
              </div>
              <div class="fg-mono" style="display:flex;justify-content:space-between;font-size:11px;color:{T["muted"]};margin-top:14px;padding-top:12px;border-top:1px solid {T["border"]};">
                <span>Piotroski F-Score: 7/9</span><span>Audit Gate: VERIFIED</span>
              </div>
            </div>
            """
        )

    # 4. Core Capabilities (2x2 Bento Grid)
    _html(
        f"""
        <div id="fg-features" style="margin-top:64px;padding-top:12px;">
          <h2 style="font-size:26px;font-weight:700;letter-spacing:-0.02em;color:{T["text"]};margin:0 0 6px 0;">Core Capabilities</h2>
          <p style="font-size:14px;color:{T["muted"]};margin:0 0 22px 0;">Built to eliminate LLM arithmetic drift with deterministic financial pipelines and sector-aware due diligence.</p>
          <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px;">
            <div class="fg-card" style="padding:20px;display:flex;flex-direction:column;justify-content:space-between;min-height:185px;">
              <div>
                <div style="display:flex;justify-content:space-between;margin-bottom:10px;">
                  <span class="fg-mono" style="font-size:11px;font-weight:600;padding:3px 8px;border-radius:6px;background:{T["blue_soft"]};color:{T["blue"]};">LANGGRAPH AUDIT</span>
                  <span class="fg-mono" style="font-size:11px;color:{T["muted"]};">5-NODE CYCLIC GRAPH</span>
                </div>
                <div style="font-size:17px;font-weight:700;color:{T["text"]};margin-bottom:6px;">Dialectical Bull vs. Bear Debate</div>
                <p style="font-size:13.5px;line-height:1.6;color:{T["muted"]};margin:0;">Adversarial researcher agents argue upside catalysts against forensic risks, verified by a deterministic Node 5 Audit Gate before output.</p>
              </div>
              <div class="fg-mono" style="display:flex;justify-content:space-between;font-size:11.5px;padding-top:12px;border-top:1px solid {T["border"]};margin-top:14px;">
                <span style="color:{T["green"]};">Node 2: Bullish Thesis</span><span style="color:{T["red"]};">Node 3: Bearish Auditor</span>
              </div>
            </div>

            <div class="fg-card" style="padding:20px;display:flex;flex-direction:column;justify-content:space-between;min-height:185px;">
              <div>
                <div style="display:flex;justify-content:space-between;margin-bottom:10px;">
                  <span class="fg-mono" style="font-size:11px;font-weight:600;padding:3px 8px;border-radius:6px;background:{T["green_bg"]};color:{T["green"]};">SECTOR-ADAPTIVE</span>
                  <span class="fg-mono" style="font-size:11px;color:{T["muted"]};">BANKING &amp; NBFC RULES</span>
                </div>
                <div style="font-size:17px;font-weight:700;color:{T["text"]};margin-bottom:6px;">10-Point Banking-Aware Due Diligence</div>
                <p style="font-size:13.5px;line-height:1.6;color:{T["muted"]};margin:0;">Auto-adapts rules for Banks &amp; NBFCs like HDFCBANK&mdash;bypassing non-financial D/E and OPM traps with banking-safe metrics.</p>
              </div>
              <div class="fg-mono" style="display:flex;justify-content:space-between;font-size:11.5px;padding-top:12px;border-top:1px solid {T["border"]};margin-top:14px;">
                <span style="color:{T["text"]};">NSE: HDFCBANK</span><span style="color:{T["green"]};">Auto-Classified: Bank</span>
              </div>
            </div>

            <div class="fg-card" style="padding:20px;display:flex;flex-direction:column;justify-content:space-between;min-height:185px;">
              <div>
                <div style="display:flex;justify-content:space-between;margin-bottom:10px;">
                  <span class="fg-mono" style="font-size:11px;font-weight:600;padding:3px 8px;border-radius:6px;background:{T["blue_soft"]};color:{T["blue"]};">DETERMINISTIC MATH</span>
                  <span class="fg-mono" style="font-size:11px;color:{T["muted"]};">PYTHON / PANDAS</span>
                </div>
                <div style="font-size:17px;font-weight:700;color:{T["text"]};margin-bottom:6px;">0-100 DVM &amp; Piotroski F-Score</div>
                <p style="font-size:13.5px;line-height:1.6;color:{T["muted"]};margin:0;">Multi-horizon 3Y/5Y/10Y CAGR, CFO/PAT cash conversion, and FII/DII institutional flows computed strictly in Pandas.</p>
              </div>
              <div class="fg-mono" style="display:flex;justify-content:space-between;font-size:11.5px;padding-top:12px;border-top:1px solid {T["border"]};margin-top:14px;">
                <span style="color:{T["text"]};">Durability &bull; Valuation &bull; Momentum</span><span style="color:{T["blue"]};">9-Point Piotroski</span>
              </div>
            </div>

            <div id="fg-pdf" class="fg-card" style="padding:20px;display:flex;flex-direction:column;justify-content:space-between;min-height:185px;">
              <div>
                <div style="display:flex;justify-content:space-between;margin-bottom:10px;">
                  <span class="fg-mono" style="font-size:11px;font-weight:600;padding:3px 8px;border-radius:6px;background:{T["blue_soft"]};color:{T["blue"]};">5-PAGE PDF</span>
                  <span class="fg-mono" style="font-size:11px;color:{T["muted"]};">A4 PRINT-READY</span>
                </div>
                <div style="font-size:17px;font-weight:700;color:{T["text"]};margin-bottom:6px;">5-Page Institutional PDF Export</div>
                <p style="font-size:13.5px;line-height:1.6;color:{T["muted"]};margin:0;">Sell-side A4 tearsheet with high-DPI charts, Pivot support/resistance ladder, 10-point scorecard, and trade plan.</p>
              </div>
              <div class="fg-mono" style="display:flex;justify-content:space-between;font-size:11.5px;padding-top:12px;border-top:1px solid {T["border"]};margin-top:14px;">
                <span style="color:{T["text"]};">OHLC &bull; SMA/EMA &bull; Classic Pivots</span><span style="color:{T["blue"]};">1-Click Download</span>
              </div>
            </div>
          </div>
        </div>
        """
    )

    # 5. How The Pipeline Works
    _html(
        f"""
        <div id="fg-architecture" style="margin-top:56px;padding-top:12px;">
          <h2 style="font-size:26px;font-weight:700;letter-spacing:-0.02em;color:{T["text"]};margin:0 0 6px 0;">How The Pipeline Works</h2>
          <p style="font-size:14px;color:{T["muted"]};margin:0 0 22px 0;">A four-stage deterministic-to-dialectical architecture separating numerical computation from qualitative reasoning.</p>
          <div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;">
            <div class="fg-card" style="padding:18px;"><div class="fg-mono" style="font-size:12px;font-weight:700;color:{T["blue"]};margin-bottom:8px;">01</div><div style="font-size:14.5px;font-weight:700;color:{T["text"]};margin-bottom:6px;">Market Telemetry &amp; Ind-AS Data</div><div style="font-size:12.5px;line-height:1.55;color:{T["muted"]};">Ingests NSE OHLCV feeds, consolidated Ind-AS statements, and quarterly shareholding patterns.</div></div>
            <div class="fg-card" style="padding:18px;"><div class="fg-mono" style="font-size:12px;font-weight:700;color:{T["blue"]};margin-bottom:8px;">02</div><div style="font-size:14.5px;font-weight:700;color:{T["text"]};margin-bottom:6px;">Deterministic Quant Engine</div><div style="font-size:12.5px;line-height:1.55;color:{T["muted"]};">Computes DVM scores, Piotroski F-Score, 10-point due diligence, and Pivot levels in Pandas.</div></div>
            <div class="fg-card" style="padding:18px;"><div class="fg-mono" style="font-size:12px;font-weight:700;color:{T["blue"]};margin-bottom:8px;">03</div><div style="font-size:14.5px;font-weight:700;color:{T["text"]};margin-bottom:6px;">Bull vs. Bear LangGraph Debate</div><div style="font-size:12.5px;line-height:1.55;color:{T["muted"]};">Adversarial agents debate moat durability and valuation risks, audited against exact metrics.</div></div>
            <div class="fg-card" style="padding:18px;"><div class="fg-mono" style="font-size:12px;font-weight:700;color:{T["blue"]};margin-bottom:8px;">04</div><div style="font-size:14.5px;font-weight:700;color:{T["text"]};margin-bottom:6px;">Audited Memo &amp; PDF Report</div><div style="font-size:12.5px;line-height:1.55;color:{T["muted"]};">Generates an interactive equity scorecard and a print-ready 5-page institutional PDF dossier.</div></div>
          </div>
          <div style="margin-top:40px;padding-top:18px;border-top:1px solid {T["border"]};display:flex;justify-content:space-between;align-items:center;font-size:12px;color:{T["muted"]};">
            <span><b>FinGraph-India</b></span>
            <span>For Educational &amp; Quantitative Research Purposes Only. Not SEBI-registered investment advice.</span>
          </div>
        </div>
        """
    )

    _bind_smooth_scroll()


def render_prelogin_gate() -> bool:
    if st.session_state.get("auth_mode") in ("guest", "google"):
        return True
    if _try_google_oauth():
        return True

    st.session_state.setdefault("prelogin_view", "landing")
    st.session_state.setdefault("theme", "light")
    is_dark = str(st.session_state.get("theme", "light")).lower() in ("dark", "night")
    logo = _logo_b64()

    if st.session_state["prelogin_view"] == "auth":
        _render_auth_screen(is_dark, logo)
    else:
        _render_landing_page(is_dark, logo)
    return False
