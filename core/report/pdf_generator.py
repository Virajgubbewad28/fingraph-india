import re
import tempfile
from datetime import datetime
from pathlib import Path

import pandas as pd
from fpdf import FPDF

from config import BASE_DIR
from core.report.pdf_charts import (
    plot_financial_6grid,
    plot_pivot_ladder,
    plot_price_volume,
)

# Stitch Institutional Print Palette
NAVY = (15, 23, 42)
BLUE = (37, 99, 235)
BLUE_BG = (219, 234, 254)
BLUE_TXT = (30, 58, 138)
SLATE = (71, 85, 105)
MUTED = (100, 116, 139)
BORDER = (226, 232, 240)
BG_LIGHT = (248, 250, 252)
BG_TRACK = (241, 245, 249)
GREEN = (21, 128, 61)
GREEN_BG = (220, 252, 231)
GREEN_TXT = (20, 83, 45)
EMERALD = (16, 185, 129)
RED = (220, 38, 38)
RED_BG = (254, 226, 226)
RED_TXT = (127, 29, 29)
AMBER = (217, 119, 6)
AMBER_BG = (254, 243, 199)
AMBER_TXT = (120, 53, 15)


def _find_logo_path():
    for name in ("logo.png", "logo.jpg", "logo.jpeg"):
        p = BASE_DIR / "assets" / name
        if p.exists():
            return p
    return None


def _safe(text) -> str:
    if text is None:
        return "N/A"
    s = str(text)
    repl = {
        "\u20b9": "Rs. ",
        "\u2014": "-",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "|",
        "\u2192": "->",
        "\u2265": ">=",
        "\u2264": "<=",
    }
    for k, v in repl.items():
        s = s.replace(k, v)
    s = re.sub(r"\*\*|__|`|#{1,6}\s*", "", s)
    return s.encode("latin-1", "ignore").decode("latin-1").strip()


def _fmt(val, suffix="", prefix="") -> str:
    if val is None or val == "Data Unavailable":
        return "N/A"
    if isinstance(val, float) and val.is_integer():
        return f"{prefix}{int(val):,}{suffix}"
    if isinstance(val, (int, float)):
        return f"{prefix}{val:,.2f}{suffix}" if abs(val) >= 1000 else f"{prefix}{val}{suffix}"
    return _safe(f"{prefix}{val}{suffix}")


def _clip_sentence(text: str, max_chars: int) -> str:
    s = " ".join(_safe(text).split())
    if len(s) <= max_chars:
        return s
    cut = s[:max_chars]
    last_dot = max(cut.rfind(". "), cut.rfind("; "))
    if last_dot >= int(max_chars * 0.55):
        return cut[: last_dot + 1].strip()
    return cut.rsplit(" ", 1)[0].rstrip(",;:-") + "..."


def _derive_verdict(c: dict, m: dict, memo: str = "") -> tuple:
    upper = (memo or "").upper()
    m_risk = re.search(r"Risk Rating\s*:\s*([A-Z\-\s]+)", memo or "", re.IGNORECASE)
    parsed_risk = m_risk.group(1).strip().upper().splitlines()[0][:22] if m_risk else None

    for lbl, col, bg in [
        ("STRONG BUY", GREEN_TXT, GREEN_BG),
        ("ACCUMULATE ON DIPS", BLUE_TXT, BLUE_BG),
        ("ACCUMULATE", BLUE_TXT, BLUE_BG),
        ("BUY", GREEN_TXT, GREEN_BG),
        ("HOLD", AMBER_TXT, AMBER_BG),
        ("AVOID", RED_TXT, RED_BG),
    ]:
        if lbl in upper:
            rk = parsed_risk or ("LOW-MODERATE RISK" if "BUY" in lbl else "MODERATE RISK")
            return lbl, rk, col, bg

    comp = c.get("composite_fingraph_score")
    ltp, ema200 = m.get("ltp"), m.get("ema_200")
    above_200 = (ltp >= ema200) if (ltp is not None and ema200 is not None) else None
    if comp is None:
        return "DATA INSUFFICIENT", "N/A", MUTED, BG_TRACK
    if comp >= 68 and (above_200 is True or above_200 is None):
        return "BUY", "LOW-MODERATE RISK", GREEN_TXT, GREEN_BG
    if comp >= 55 and above_200 is False:
        return "ACCUMULATE ON DIPS", "MODERATE RISK", BLUE_TXT, BLUE_BG
    if comp >= 45:
        return "HOLD / WATCH", "MODERATE RISK", AMBER_TXT, AMBER_BG
    return "AVOID / UNDERWEIGHT", "HIGH RISK", RED_TXT, RED_BG


def _parse_agent_sections(raw_text: str, fallback_sections: list) -> list:
    """Extracts clean (A)/(B)/(C) headings and paragraphs without raw markdown bullets."""
    txt = _safe(raw_text or "")
    matches = list(re.finditer(r"(\([A-C]\)\s*[^\n]+)", txt))
    if len(matches) >= 2:
        out = []
        for idx, m in enumerate(matches[:3]):
            heading = m.group(1).strip()
            start = m.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(txt)
            body = txt[start:end].strip()
            lines = [re.sub(r"^[\*\-\+]\s*", "", ln).strip() for ln in body.splitlines() if ln.strip()]
            joined = " ".join(lines)
            out.append((heading, _clip_sentence(joined, 285)))
        return out
    return fallback_sections


def _extract_arbiter_summary(res: dict, c: dict, m: dict, verdict: str) -> str:
    memo = res.get("final_memo") or ""
    m_comp = re.search(r"Composite Assessment\s*:\s*(.+)", memo, re.IGNORECASE)
    if m_comp:
        base = _clip_sentence(m_comp.group(1), 420)
        return (
            f"{base} Institutional posture is {verdict}: accumulate selectively near 50-SMA "
            f"(Rs. {_fmt(m.get('sma_50'))}) and scale conviction above the 200-EMA (Rs. {_fmt(m.get('ema_200'))})."
        )
    co = _safe(res.get("company_name") or res.get("ticker", "The company"))
    return (
        f"{co} achieves a Composite FinGraph Score of {_fmt(c.get('composite_fingraph_score'))}/100 "
        f"(D: {_fmt(c.get('durability_score'))} | V: {_fmt(c.get('valuation_score'))} | M: {_fmt(c.get('momentum_score'))}), "
        f"a Piotroski F-Score of {_fmt(c.get('piotroski_f_score'))}/9, and passes "
        f"{c.get('due_diligence_passed', 0)}/{c.get('due_diligence_evaluated', 0)} due diligence gates "
        f"with ROCE of {_fmt(c.get('roce_pct'), '%')} and CFO/PAT of {_fmt(c.get('cfo_to_pat_ratio'), 'x')}. "
        f"Recommended posture: {verdict}, using staged tranches near Rs. {_fmt(m.get('sma_50'))} and "
        f"re-evaluating below weekly support at Rs. {_fmt((m.get('pivots') or {}).get('S1') or m.get('sma_50'))}."
    )


def _find_table_series(table_dict: dict, keywords: list) -> pd.Series:
    if not table_dict:
        return pd.Series(dtype=float)
    df = pd.DataFrame(table_dict)
    for kw in keywords:
        for idx in df.index:
            if kw.lower() in str(idx).lower():
                return pd.to_numeric(df.loc[idx], errors="coerce")
    return pd.Series(dtype=float)


class FinGraphPDF(FPDF):
    def __init__(self, company_name: str, ticker: str, gen_date: str, logo_path=None, stock_logo_path=None):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.company_name = _safe(company_name)
        self.ticker = _safe(ticker)
        self.gen_date = gen_date
        self.logo_path = logo_path
        self.stock_logo_path = stock_logo_path
        self.set_auto_page_break(auto=False)
        self.set_margins(10, 10, 10)

    def header(self):
        # Stitch Running Header: Pure white, FinGraph left, Stock logo + Ticker/Date right, 2px Royal Blue rule
        self.set_fill_color(255, 255, 255)
        self.rect(0, 0, 210, 16, style="F")

        lx = 10.0
        if self.logo_path and self.logo_path.exists():
            try:
                self.image(str(self.logo_path), x=lx, y=4.0, w=7.2, h=7.2)
                lx += 8.8
            except Exception:
                pass
        self.set_xy(lx, 5.4)
        self.set_font("Helvetica", "B", 8.0)
        self.set_text_color(*NAVY)
        self.cell(105, 4.5, "FINGRAPH-INDIA  |  INSTITUTIONAL EQUITY RESEARCH")

        rx = 200.0
        if self.stock_logo_path and self.stock_logo_path.exists():
            self.set_draw_color(*BORDER)
            self.rect(rx - 7.4, 3.9, 7.4, 7.4, style="D")
            try:
                self.image(str(self.stock_logo_path), x=rx - 7.0, y=4.3, w=6.6, h=6.6)
            except Exception:
                pass
            rx -= 9.2

        self.set_xy(125.0, 5.4)
        self.set_font("Helvetica", "B", 7.8)
        self.set_text_color(*NAVY)
        self.cell(rx - 125.0, 4.5, f"NSE: {self.ticker}  |  {self.gen_date}", align="R")

        self.set_fill_color(*BLUE)
        self.rect(10, 13.8, 190, 0.7, style="F")
        self.set_y(18.0)

    def footer(self):
        self.set_y(-12.0)
        self.set_draw_color(*BORDER)
        self.line(10, self.get_y(), 200, self.get_y())
        self.set_font("Helvetica", "", 7.2)
        self.set_text_color(*MUTED)
        self.cell(145, 7, "Educational & Quantitative Research Only - Not SEBI Investment Advice")
        self.set_font("Helvetica", "B", 7.2)
        self.cell(45, 7, f"Page {self.page_no()} of {{nb}}", align="R")

    def section_bar(self, title: str, right_badge: str = "", badge_bg=None, badge_fg=None):
        y = self.get_y()
        self.set_xy(10, y)
        self.set_font("Helvetica", "B", 10.2)
        self.set_text_color(*NAVY)
        self.cell(138, 6.5, _safe(title))
        if right_badge:
            self.set_font("Helvetica", "B", 7.2)
            bw = min(52.0, max(28.0, self.get_string_width(_safe(right_badge)) + 6.0))
            bx = 200.0 - bw
            if badge_bg and badge_fg:
                self.set_fill_color(*badge_bg)
                self.set_text_color(*badge_fg)
                self.set_xy(bx, y + 0.6)
                self.cell(bw, 5.2, _safe(right_badge), fill=True, align="C")
            else:
                self.set_text_color(*SLATE)
                self.set_xy(bx, y + 0.6)
                self.cell(bw, 5.2, _safe(right_badge), align="R")
        self.set_draw_color(*BORDER)
        self.line(10, y + 7.6, 200, y + 7.6)
        self.set_y(y + 10.2)


def generate_institutional_pdf(res: dict) -> bytes:
    m = res.get("market_data") or {}
    c = res.get("computed_metrics") or {}
    t = res.get("financial_tables") or {}
    s = res.get("statutory_data") or {}
    top_r = t.get("top_ratios") or {}

    gen_date = datetime.now().strftime("%d %b %Y").upper()
    logo_path = _find_logo_path()
    raw_stock_logo = m.get("company_logo_path")
    stock_logo_path = Path(raw_stock_logo) if raw_stock_logo and Path(raw_stock_logo).exists() else None

    co_name = res.get("company_name") or res.get("ticker", "EQUITY")
    ticker = res.get("ticker", "")
    verdict, risk_lbl, v_fg, v_bg = _derive_verdict(c, m, res.get("final_memo", ""))
    dd_p = c.get("due_diligence_passed", 0)
    dd_e = c.get("due_diligence_evaluated", 0)
    dd_pct = round((dd_p / dd_e) * 100.0, 1) if dd_e > 0 else 0.0

    pdf = FinGraphPDF(co_name, ticker, gen_date, logo_path, stock_logo_path)
    pdf.alias_nb_pages()

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        pv_img = tmp / "pv.png"
        fin6_img = tmp / "fin6.png"
        piv_img = tmp / "piv.png"

        plot_price_volume(m, pv_img)
        plot_financial_6grid(t, c, fin6_img)
        plot_pivot_ladder(m, piv_img)

        # =====================================================================
        # PAGE 1: EQUITY BANNER, 5-BOX KPI, VECTOR DVM, PRICE CHART & THESIS
        # =====================================================================
        pdf.add_page()

        # 1. Equity Title Banner
        by = 18.5
        pdf.set_fill_color(*BG_LIGHT)
        pdf.set_draw_color(*BORDER)
        pdf.rect(10, by, 190, 21.0, style="DF")

        pdf.set_xy(13.5, by + 3.0)
        pdf.set_font("Helvetica", "B", 13.0)
        pdf.set_text_color(*NAVY)
        pdf.cell(112, 6.5, _safe(co_name)[:40])

        pdf.set_xy(13.5, by + 11.2)
        pdf.set_font("Helvetica", "", 7.5)
        pdf.set_text_color(*SLATE)
        sector_tag = "Banking / NBFC" if c.get("is_banking") else "Audited Ind-AS Consolidated"
        sub_meta = f"NSE: {_safe(ticker)}  |  MCap: Rs. {_fmt(top_r.get('Market Cap'))} Cr  |  52W: Rs. {_fmt(m.get('low_52w'))} - Rs. {_fmt(m.get('high_52w'))}  |  {sector_tag}"
        pdf.cell(118, 5.0, sub_meta[:82])

        # Right side pills + LTP
        pdf.set_font("Helvetica", "B", 6.8)
        rk_short = risk_lbl.replace(" RISK", "") + " RISK"
        v_w = min(40.0, max(24.0, pdf.get_string_width(_safe(verdict)) + 5.5))
        r_w = min(34.0, max(24.0, pdf.get_string_width(_safe(rk_short)) + 5.5))
        r_x = 196.5 - r_w
        v_x = r_x - v_w - 2.0

        pdf.set_xy(v_x, by + 3.2)
        pdf.set_fill_color(*v_bg)
        pdf.set_text_color(*v_fg)
        pdf.cell(v_w, 5.4, _safe(verdict), fill=True, align="C")

        r_bg, r_fg = (RED_BG, RED_TXT) if "HIGH" in rk_short else ((AMBER_BG, AMBER_TXT) if "MODERATE" in rk_short else (GREEN_BG, GREEN_TXT))
        pdf.set_xy(r_x, by + 3.2)
        pdf.set_fill_color(*r_bg)
        pdf.set_text_color(*r_fg)
        pdf.cell(r_w, 5.4, _safe(rk_short), fill=True, align="C")

        chg = m.get("day_change_pct")
        chg_str = f"({chg:+.2f}%)" if chg is not None else "(EOD)"
        pdf.set_xy(132.0, by + 11.2)
        pdf.set_font("Helvetica", "B", 10.2)
        pdf.set_text_color(*NAVY)
        ltp_txt = f"Rs. {_fmt(m.get('ltp'))}  "
        pdf.cell(46.0, 5.5, ltp_txt, align="R")
        pdf.set_font("Helvetica", "B", 8.0)
        pdf.set_text_color(*(GREEN if (chg or 0) >= 0 else RED))
        pdf.cell(18.5, 5.5, chg_str, align="R")

        # 2. 5-Box Executive KPI Strip
        ky = 43.0
        kpis = [
            ("Composite Score", f"{_fmt(c.get('composite_fingraph_score'))}/100", BLUE),
            ("Piotroski F-Score", f"{_fmt(c.get('piotroski_f_score'))}/9", GREEN),
            ("Due Diligence", f"{dd_p}/{dd_e} ({dd_pct:.0f}%)", GREEN if dd_pct >= 70 else AMBER),
            ("P/E vs 5Y Med", f"{_fmt(c.get('current_pe'), 'x')} ({_fmt(c.get('median_5yr_pe'), 'x')})", NAVY),
            ("ROCE / ROE", f"{_fmt(c.get('roce_pct'), '%')} / {_fmt(c.get('roe_pct'), '%')}", NAVY),
        ]
        kw = 38.0
        pdf.set_fill_color(255, 255, 255)
        pdf.set_draw_color(*BORDER)
        pdf.rect(10, ky, 190, 16.5, style="DF")
        for idx, (kl, kv, kcol) in enumerate(kpis):
            kx = 10 + idx * kw
            if idx > 0:
                pdf.set_draw_color(*BORDER)
                pdf.line(kx, ky, kx, ky + 16.5)
            pdf.set_xy(kx + 3.0, ky + 2.5)
            pdf.set_font("Helvetica", "", 7.0)
            pdf.set_text_color(*SLATE)
            pdf.cell(kw - 5, 4.0, kl)
            pdf.set_xy(kx + 3.0, ky + 8.0)
            pdf.set_font("Helvetica", "B", 9.6)
            pdf.set_text_color(*kcol)
            pdf.cell(kw - 5, 5.5, _safe(kv))

        # 3. Native Vector DVM Institutional Scorecard Block
        dy = 63.0
        pdf.set_fill_color(255, 255, 255)
        pdf.set_draw_color(*BORDER)
        pdf.rect(10, dy, 190, 27.5, style="DF")
        pdf.set_xy(14, dy + 3.2)
        pdf.set_font("Helvetica", "B", 8.8)
        pdf.set_text_color(*NAVY)
        pdf.cell(100, 4.8, "DVM Institutional Scorecard")
        pdf.set_xy(116, dy + 3.2)
        pdf.set_font("Helvetica", "", 7.0)
        pdf.set_text_color(*MUTED)
        pdf.cell(80, 4.8, "DETERMINISTIC QUANTILE MODEL", align="R")

        dvm_items = [
            ("Durability", c.get("durability_score"), c.get("durability_grade", "N/A")),
            ("Valuation", c.get("valuation_score"), c.get("valuation_grade", "N/A")),
            ("Momentum", c.get("momentum_score"), c.get("momentum_grade", "N/A")),
        ]
        for idx, (lbl, sc, grd) in enumerate(dvm_items):
            bx = 14.0 + idx * 62.0
            bw = 57.5
            pdf.set_xy(bx, dy + 11.2)
            pdf.set_font("Helvetica", "B", 8.0)
            pdf.set_text_color(*NAVY)
            pdf.cell(24, 4.5, lbl)

            g_col = GREEN if str(grd).lower() == "good" else (RED if str(grd).lower() in ("bad", "weak") else AMBER)
            pdf.set_xy(bx + 22, dy + 11.2)
            pdf.set_font("Helvetica", "B", 7.6)
            pdf.set_text_color(*g_col)
            sc_txt = f"{sc:.1f}/100 ({_safe(grd)})" if sc is not None else "N/A"
            pdf.cell(bw - 22, 4.5, sc_txt, align="R")

            # 3-zone pastel background bar + crisp Royal Blue progress fill
            bar_y = dy + 18.2
            seg_w = (bw - 1.2) / 3.0
            pdf.set_fill_color(*RED_BG)
            pdf.rect(bx, bar_y, seg_w, 3.2, style="F")
            pdf.set_fill_color(*AMBER_BG)
            pdf.rect(bx + seg_w + 0.6, bar_y, seg_w, 3.2, style="F")
            pdf.set_fill_color(*GREEN_BG)
            pdf.rect(bx + 2 * (seg_w + 0.6), bar_y, seg_w, 3.2, style="F")
            if sc is not None:
                fill_w = max(2.0, min(bw, bw * (float(sc) / 100.0)))
                pdf.set_fill_color(*BLUE)
                pdf.rect(bx, bar_y, fill_w, 3.2, style="F")

        # 4. 1-Year Price Action & Volume Chart Card
        cy = 94.5
        pdf.set_fill_color(255, 255, 255)
        pdf.set_draw_color(*BORDER)
        pdf.rect(10, cy, 190, 82.0, style="DF")
        pdf.set_xy(14, cy + 3.2)
        pdf.set_font("Helvetica", "B", 8.6)
        pdf.set_text_color(*NAVY)
        pv_hdr = f"1-Year Daily Price Trajectory, 50-SMA (Rs. {_fmt(m.get('sma_50'))}), 200-EMA (Rs. {_fmt(m.get('ema_200'))}) & Volume"
        pdf.cell(182, 5.0, pv_hdr)
        pdf.image(str(pv_img), x=13, y=cy + 10.5, w=184, h=68.0)

        # 5. Executive Thesis Snapshot (2-Column Editorial Summary)
        ty = 181.0
        th = 95.0
        bull_bullets = [_clip_sentence(x, 120) for x in (c.get("bull_quantitative_highlights") or [])[:2]]
        for p_txt in (s.get("screener_pros") or [])[:2]:
            if len(bull_bullets) < 3:
                bull_bullets.append(_clip_sentence(p_txt, 120))
        if len(bull_bullets) < 3:
            bull_bullets.append(
                f"Capital efficiency anchored by ROCE {_fmt(c.get('roce_pct'), '%')}, ROE {_fmt(c.get('roe_pct'), '%')}, and CFO/PAT {_fmt(c.get('cfo_to_pat_ratio'), 'x')}."
            )
        if len(bull_bullets) < 3:
            bull_bullets.append(
                f"Trades at P/E {_fmt(c.get('current_pe'), 'x')} vs 5-year median {_fmt(c.get('median_5yr_pe'), 'x')} ({_fmt(c.get('pe_vs_median_pct'), '%')})."
            )

        bear_bullets = [_clip_sentence(x, 120) for x in (c.get("forensic_red_flags") or [])[:2]]
        failed_dd = [
            f"Failed DD check: {it.get('Ratio')} ({it.get('Observed Value')} vs {it.get('Minimum Criteria')})."
            for it in (c.get("due_diligence_checklist") or [])
            if it.get("Status") == "FAIL"
        ]
        for fd in failed_dd:
            if len(bear_bullets) < 3:
                bear_bullets.append(_clip_sentence(fd, 120))
        for cn in (s.get("screener_cons") or [])[:2]:
            if len(bear_bullets) < 3:
                bear_bullets.append(_clip_sentence(cn, 120))
        if len(bear_bullets) < 3:
            bear_bullets.append(
                f"Spot Rs. {_fmt(m.get('ltp'))} sits {_fmt(m.get('pct_from_52w_high'), '%')} from 52W high; track 200-EMA (Rs. {_fmt(m.get('ema_200'))}) and RSI ({_fmt(m.get('rsi_14'))})."
            )

        for cx, accent_col, title_txt, bullets in [
            (10.0, GREEN, "Core Investment Case", bull_bullets[:3]),
            (107.0, RED, "Key Execution Risks", bear_bullets[:3]),
        ]:
            pdf.set_fill_color(*BG_LIGHT)
            pdf.set_draw_color(*BORDER)
            pdf.rect(cx, ty, 93.0, th, style="DF")
            pdf.set_fill_color(*accent_col)
            pdf.rect(cx + 4.0, ty + 4.5, 1.4, 5.2, style="F")
            pdf.set_xy(cx + 7.2, ty + 4.5)
            pdf.set_font("Helvetica", "B", 8.8)
            pdf.set_text_color(*accent_col)
            pdf.cell(80, 5.2, title_txt)

            cur_y = ty + 14.0
            for b_txt in bullets:
                pdf.set_fill_color(*accent_col)
                pdf.rect(cx + 4.6, cur_y + 1.5, 1.8, 1.8, style="F")
                pdf.set_xy(cx + 8.2, cur_y)
                pdf.set_font("Helvetica", "", 7.9)
                pdf.set_text_color(*NAVY)
                pdf.multi_cell(80.5, 4.4, b_txt)
                cur_y = max(cur_y + 16.0, pdf.get_y() + 4.0)
                if cur_y > ty + th - 10:
                    break

        # =====================================================================
        # PAGE 2: 5-YEAR IND-AS FINANCIALS & BALANCE SHEET ANALYTICS
        # =====================================================================
        pdf.add_page()
        pdf.section_bar("Section 2: 5-Year Ind-AS Financial & Balance Sheet Analytics", "All figures in Rs. Crores")
        pdf.image(str(fin6_img), x=10, y=pdf.get_y(), w=190, h=123.0)

        # Compact 5-Year Financial Summary Table
        pdf.set_y(155.5)
        pnl_dict = t.get("profit_loss") or {}
        cf_dict = t.get("cash_flow") or {}
        pnl_df = pd.DataFrame(pnl_dict) if pnl_dict else pd.DataFrame()
        all_cols = [col for col in pnl_df.columns if "TTM" not in str(col).upper()]
        show_cols = all_cols[-5:] if len(all_cols) >= 5 else list(pnl_df.columns)[-5:]

        if show_cols:
            name_w = 60.0
            col_w = (190.0 - name_w) / len(show_cols)
            ty2 = pdf.get_y()
            pdf.set_fill_color(*BG_LIGHT)
            pdf.set_draw_color(*BORDER)
            pdf.set_font("Helvetica", "B", 7.4)
            pdf.set_text_color(*SLATE)
            pdf.set_xy(10, ty2)
            pdf.cell(name_w, 8.0, "  SUMMARY METRIC (RS. CR)", border=1, fill=True)
            for idx, col_lbl in enumerate(show_cols):
                pdf.set_text_color(*(BLUE if idx == len(show_cols) - 1 else SLATE))
                pdf.cell(col_w, 8.0, _safe(col_lbl), border=1, fill=True, align="R")
            cur_y = ty2 + 8.0

            row_specs = [
                ("Sales / Revenue", _find_table_series(pnl_dict, ["sales", "revenue", "interest earned"]), False, True),
                ("Operating Profit / EBITDA", _find_table_series(pnl_dict, ["operating profit", "financing profit"]), False, True),
                ("OPM %", _find_table_series(pnl_dict, ["opm %", "financing margin"]), True, False),
                ("Net Profit (PAT)", _find_table_series(pnl_dict, ["net profit"]), False, True),
                ("Operating Cash Flow (CFO)", _find_table_series(cf_dict, ["cash from operating activity", "operating activity"]), False, False),
                ("EPS (Rs.)", _find_table_series(pnl_dict, ["eps"]), False, True),
            ]
            for r_idx, (r_lbl, ser, is_pct, is_bold) in enumerate(row_specs):
                pdf.set_fill_color(*(BG_LIGHT if r_idx % 2 else (255, 255, 255)))
                pdf.set_xy(10, cur_y)
                pdf.set_font("Helvetica", "B" if is_bold else "", 7.8)
                pdf.set_text_color(*(NAVY if is_bold else SLATE))
                pdf.cell(name_w, 7.6, f"  {r_lbl}", border=1, fill=True)
                for c_idx, col_lbl in enumerate(show_cols):
                    v = ser.get(col_lbl) if col_lbl in ser.index else None
                    if v is not None and pd.notna(v):
                        v_txt = f"{float(v):.1f}%" if is_pct else (f"{float(v):,.2f}" if "EPS" in r_lbl else f"{int(round(float(v))):,}")
                    else:
                        v_txt = "-"
                    is_last = c_idx == len(show_cols) - 1
                    pdf.set_font("Helvetica", "B" if (is_bold or is_last) else "", 7.8)
                    pdf.set_text_color(*(GREEN if (is_last and r_lbl in ("Net Profit (PAT)", "Operating Cash Flow (CFO)", "OPM %", "EPS (Rs.)")) else (BLUE if is_last else NAVY)))
                    pdf.cell(col_w, 7.6, f"{v_txt}  ", border=1, fill=True, align="R")
                cur_y += 7.6
        else:
            cur_y = pdf.get_y() + 10

        # Multi-Horizon Compounding Growth & Cash Conversion Summary Strip
        sy = cur_y + 8.0
        pdf.set_fill_color(*BG_LIGHT)
        pdf.set_draw_color(*BORDER)
        pdf.rect(10, sy, 190, 46.0, style="DF")
        pdf.set_xy(14, sy + 3.0)
        pdf.set_font("Helvetica", "B", 8.6)
        pdf.set_text_color(*NAVY)
        pdf.cell(182, 5.0, "Compounding Growth (CAGR) & Balance Sheet Quality Anchors")

        anchor_boxes = [
            ("3Y / 5Y / 10Y SALES CAGR", f"{_fmt(c.get('sales_cagr_3y'), '%')} / {_fmt(c.get('sales_cagr_5y'), '%')} / {_fmt(c.get('sales_cagr_10y'), '%')}", "Top-Line Consistency", BLUE),
            ("3Y / 5Y / 10Y PROFIT CAGR", f"{_fmt(c.get('profit_cagr_3y'), '%')} / {_fmt(c.get('profit_cagr_5y'), '%')} / {_fmt(c.get('profit_cagr_10y'), '%')}", "Earnings Compounding", GREEN),
            ("EARNINGS QUALITY (CFO/PAT)", _fmt(c.get("cfo_to_pat_ratio"), "x"), "Benchmark >= 0.85x", GREEN),
            ("LEVERAGE & COVERAGE", f"D/E {_fmt(c.get('debt_to_equity'), 'x')}", f"Int Cov: {'Debt-Free' if c.get('interest_coverage_ratio') == 999.0 else _fmt(c.get('interest_coverage_ratio'), 'x')}", NAVY),
        ]
        for idx, (al, av, asub, acol) in enumerate(anchor_boxes):
            ax = 14.0 + idx * 46.0
            pdf.set_fill_color(255, 255, 255)
            pdf.set_draw_color(*BORDER)
            pdf.rect(ax, sy + 11.0, 44.0, 30.0, style="DF")
            pdf.set_xy(ax + 2.5, sy + 13.5)
            pdf.set_font("Helvetica", "B", 6.2)
            pdf.set_text_color(*MUTED)
            pdf.cell(39, 3.8, al)
            pdf.set_xy(ax + 2.5, sy + 20.5)
            pdf.set_font("Helvetica", "B", 9.0)
            pdf.set_text_color(*acol)
            pdf.cell(39, 5.0, _safe(av))
            pdf.set_xy(ax + 2.5, sy + 29.0)
            pdf.set_font("Helvetica", "", 6.8)
            pdf.set_text_color(*SLATE)
            pdf.cell(39, 4.0, _safe(asub))

        # =====================================================================
        # PAGE 3: QUANTITATIVE TECHNICAL STRUCTURE & PIVOT LADDER
        # =====================================================================
        pdf.add_page()
        pdf.section_bar("Section 3: Quantitative Technical Structure & Support/Resistance Ladder", f"SPOT: Rs. {_fmt(m.get('ltp'))}")

        ltp_v = m.get("ltp")
        sma_mat = m.get("sma_matrix") or {}
        ema_mat = m.get("ema_matrix") or {}
        ma_y = pdf.get_y() + 1.0

        def _draw_light_ma_table(title_str: str, mat: dict, sx: float, sy_pos: float) -> float:
            bull_n = sum(1 for v in mat.values() if ltp_v is not None and ltp_v >= v)
            bear_n = max(0, len(mat) - bull_n)
            pdf.set_fill_color(*BG_LIGHT)
            pdf.set_draw_color(*BORDER)
            pdf.rect(sx, sy_pos, 92.0, 8.2, style="DF")
            pdf.set_xy(sx + 3.0, sy_pos + 1.8)
            pdf.set_font("Helvetica", "B", 8.2)
            pdf.set_text_color(*NAVY)
            pdf.cell(64, 4.6, title_str)
            pdf.set_xy(sx + 67.0, sy_pos + 1.8)
            pdf.set_font("Helvetica", "B", 7.4)
            pdf.set_text_color(*SLATE)
            pdf.cell(22, 4.6, f"{bull_n}B / {bear_n}R", align="R")

            hy = sy_pos + 8.2
            pdf.set_fill_color(255, 255, 255)
            pdf.set_font("Helvetica", "B", 7.0)
            pdf.set_text_color(*MUTED)
            pdf.set_xy(sx, hy)
            pdf.cell(28, 7.0, "  PERIOD", border=1, fill=True)
            pdf.cell(34, 7.0, "LEVEL (RS.)  ", border=1, fill=True, align="R")
            pdf.cell(30, 7.0, "SIGNAL", border=1, fill=True, align="C")

            ry = hy + 7.0
            if not mat:
                pdf.set_xy(sx, ry)
                pdf.set_font("Helvetica", "", 7.6)
                pdf.set_text_color(*MUTED)
                pdf.cell(92, 7.5, "Moving average data unavailable", border=1, align="C")
                return ry + 7.5

            for k, v in mat.items():
                is_bull = ltp_v is not None and ltp_v >= v
                pdf.set_xy(sx, ry)
                pdf.set_fill_color(255, 255, 255)
                pdf.set_font("Helvetica", "", 7.8)
                pdf.set_text_color(*NAVY)
                pdf.cell(28, 7.4, f"  {_safe(k)}", border=1, fill=True)
                pdf.cell(34, 7.4, f"Rs. {_fmt(v)}  ", border=1, fill=True, align="R")
                pdf.set_fill_color(*(GREEN_BG if is_bull else RED_BG))
                pdf.set_text_color(*(GREEN_TXT if is_bull else RED_TXT))
                pdf.set_font("Helvetica", "B", 7.2)
                pdf.cell(30, 7.4, "BULLISH" if is_bull else "BEARISH", border=1, fill=True, align="C")
                ry += 7.4
            return ry

        end_sma = _draw_light_ma_table("Simple Moving Averages (SMA)", sma_mat, 10.0, ma_y)
        end_ema = _draw_light_ma_table("Exponential Moving Averages (EMA)", ema_mat, 108.0, ma_y)

        # Middle Visual Card: Classic Pivot Support & Resistance Price Ladder
        piv_y = max(end_sma, end_ema) + 7.0
        pivs = m.get("pivots") or {}
        piv_ref = f"SPOT Rs. {_fmt(ltp_v)} | PIVOT Rs. {_fmt(pivs.get('PIVOT'))}"
        pdf.set_fill_color(255, 255, 255)
        pdf.set_draw_color(*BORDER)
        pdf.rect(10, piv_y, 190, 58.0, style="DF")
        pdf.set_xy(14, piv_y + 3.2)
        pdf.set_font("Helvetica", "B", 8.8)
        pdf.set_text_color(*NAVY)
        pdf.cell(108, 5.0, "Classic Pivot Support & Resistance Price Ladder")
        pdf.set_xy(122, piv_y + 3.2)
        pdf.set_font("Helvetica", "B", 7.4)
        pdf.set_text_color(*BLUE)
        pdf.cell(74, 5.0, _safe(piv_ref), align="R")
        pdf.image(str(piv_img), x=13, y=piv_y + 10.2, w=184, h=44.5)

        # Bottom 4-Card Momentum & Volatility Strip
        my = piv_y + 65.0
        rsi_v = m.get("rsi_14")
        rsi_zone = "Overbought (>70)" if (rsi_v is not None and rsi_v >= 70) else ("Oversold (<30)" if (rsi_v is not None and rsi_v <= 30) else "Neutral Zone")
        macd_h = m.get("macd_histogram")
        macd_col = GREEN if (macd_h is not None and macd_h >= 0) else AMBER
        vol_x = m.get("volume_vs_20d_avg")
        vol_col = GREEN if (vol_x is not None and vol_x >= 1.0) else SLATE

        osc_cards = [
            ("RSI (14-Day)", _fmt(rsi_v), rsi_zone, NAVY),
            ("MACD Histogram", _fmt(macd_h), f"MACD: {_fmt(m.get('macd'))}", macd_col),
            ("ATR (14-Day)", f"Rs. {_fmt(m.get('atr_14'))}", f"52W DD: {_fmt(m.get('pct_from_52w_high'), '%')}", NAVY),
            ("Vol vs 20D Avg", _fmt(vol_x, "x"), _safe(m.get("trend_regime", "N/A")).replace("_", " ")[:22], vol_col),
        ]
        for idx, (ol, ov, osb, ocol) in enumerate(osc_cards):
            ox = 10.0 + idx * 48.25
            pdf.set_fill_color(*BG_LIGHT)
            pdf.set_draw_color(*BORDER)
            pdf.rect(ox, my, 45.25, 29.0, style="DF")
            pdf.set_xy(ox + 3.2, my + 3.2)
            pdf.set_font("Helvetica", "", 7.2)
            pdf.set_text_color(*SLATE)
            pdf.cell(39, 4.0, ol)
            pdf.set_xy(ox + 3.2, my + 10.0)
            pdf.set_font("Helvetica", "B", 12.0)
            pdf.set_text_color(*ocol)
            pdf.cell(39, 6.5, _safe(ov))
            pdf.set_xy(ox + 3.2, my + 20.5)
            pdf.set_font("Helvetica", "B", 6.8)
            pdf.set_text_color(*SLATE)
            pdf.cell(39, 4.0, _safe(osb))

        # Technical Regime Summary Footer Box
        tbox_y = my + 36.0
        if tbox_y < 252:
            pdf.set_fill_color(255, 255, 255)
            pdf.set_draw_color(*BORDER)
            pdf.rect(10, tbox_y, 190, 26.0, style="DF")
            pdf.set_xy(14, tbox_y + 3.2)
            pdf.set_font("Helvetica", "B", 8.2)
            pdf.set_text_color(*NAVY)
            pdf.cell(182, 4.8, "Deterministic Trend & Liquidity Readout")
            pdf.set_xy(14, tbox_y + 9.5)
            pdf.set_font("Helvetica", "", 7.8)
            pdf.set_text_color(*SLATE)
            reg_txt = (
                f"Regime: {_safe(m.get('trend_regime', 'N/A')).replace('_', ' ')} | "
                f"Spot Rs. {_fmt(ltp_v)} vs 50-SMA Rs. {_fmt(m.get('sma_50'))} and 200-EMA Rs. {_fmt(m.get('ema_200'))}. "
                f"Immediate classic support sits at S1 (Rs. {_fmt(pivs.get('S1'))}) with overhead supply at R1 (Rs. {_fmt(pivs.get('R1'))})."
            )
            pdf.multi_cell(182, 4.5, reg_txt)

        # =====================================================================
        # PAGE 4: 10-POINT DUE DILIGENCE + NATIVE OWNERSHIP & PIOTROSKI SPLIT
        # =====================================================================
        pdf.add_page()
        dd_bg, dd_fg = (GREEN_BG, GREEN_TXT) if dd_pct >= 70 else ((AMBER_BG, AMBER_TXT) if dd_pct >= 50 else (RED_BG, RED_TXT))
        pdf.section_bar(
            "Section 4: 10-Point Institutional Due Diligence & Ownership Structure",
            f"{dd_pct:.1f}% PASSED ({dd_p} OF {dd_e})",
            dd_bg,
            dd_fg,
        )

        # Full-Width 10-Point Due Diligence Table (Light Header)
        dd_cols = [10, 46, 44, 68, 22]
        dd_hdrs = ["#", "METRIC / CRITERION", "BENCHMARK", "OBSERVED", "VERDICT"]
        dd_y = pdf.get_y()
        pdf.set_fill_color(*BG_LIGHT)
        pdf.set_draw_color(*BORDER)
        pdf.set_font("Helvetica", "B", 7.2)
        pdf.set_text_color(*SLATE)
        pdf.set_xy(10, dd_y)
        for h, w, al in zip(dd_hdrs, dd_cols, ["C", "L", "L", "R", "C"]):
            pdf.cell(w, 7.6, f" {h} " if al != "C" else h, border=1, fill=True, align=al)
        cur_y = dd_y + 7.6

        for idx, item in enumerate((c.get("due_diligence_checklist") or [])[:10]):
            st_val = str(item.get("Status", "N/A")).upper()
            row_bg = BG_LIGHT if st_val == "FAIL" else (255, 255, 255)
            pdf.set_xy(10, cur_y)
            pdf.set_fill_color(*row_bg)
            pdf.set_font("Helvetica", "", 7.4)
            pdf.set_text_color(*MUTED)
            pdf.cell(dd_cols[0], 7.4, f"{idx + 1:02d}", border=1, fill=True, align="C")
            pdf.set_text_color(*NAVY)
            pdf.cell(dd_cols[1], 7.4, " " + _safe(item.get("Ratio"))[:28], border=1, fill=True)
            pdf.set_text_color(*SLATE)
            pdf.cell(dd_cols[2], 7.4, " " + _safe(item.get("Minimum Criteria"))[:27], border=1, fill=True)
            pdf.set_text_color(*(RED if st_val == "FAIL" else NAVY))
            pdf.cell(dd_cols[3], 7.4, _safe(item.get("Observed Value"))[:42] + " ", border=1, fill=True, align="R")

            if st_val == "PASS":
                pdf.set_fill_color(*GREEN_BG)
                pdf.set_text_color(*GREEN_TXT)
            elif st_val == "FAIL":
                pdf.set_fill_color(*RED_BG)
                pdf.set_text_color(*RED_TXT)
            else:
                pdf.set_fill_color(*BG_TRACK)
                pdf.set_text_color(*MUTED)
            pdf.set_font("Helvetica", "B", 7.0)
            pdf.cell(dd_cols[4], 7.4, st_val[:10], border=1, fill=True, align="C")
            cur_y += 7.4

        pdf.set_xy(10, cur_y)
        pdf.set_fill_color(*BG_LIGHT)
        pdf.set_font("Helvetica", "", 7.0)
        pdf.set_text_color(*SLATE)
        pdf.cell(190, 6.8, "  Adaptive Sector Rule: Non-applicable manufacturing checks are marked N/A (Bank) for financial institutions.", border=1, fill=True)

        # Bottom 2-Column Native Vector Split (Zero Image Overlap!)
        sp_y = cur_y + 12.0
        sp_h = 132.0

        # Left Card: Shareholding Pattern & QoQ Flows (Native Vector Stacked Bar + Table)
        pdf.set_fill_color(255, 255, 255)
        pdf.set_draw_color(*BORDER)
        pdf.rect(10, sp_y, 92.0, sp_h, style="DF")

        prom = float(c.get("promoter_holding_pct") or 0.0)
        fii = float(c.get("fii_holding_pct") or 0.0)
        dii = float(c.get("dii_holding_pct") or 0.0)
        pub = max(0.0, round(100.0 - (prom + fii + dii), 2))

        pdf.set_xy(14, sp_y + 4.0)
        pdf.set_font("Helvetica", "B", 8.6)
        pdf.set_text_color(*NAVY)
        pdf.cell(62, 5.0, "Shareholding Pattern & QoQ Flows")
        pdf.set_xy(76, sp_y + 4.0)
        pdf.set_font("Helvetica", "", 7.2)
        pdf.set_text_color(*MUTED)
        pdf.cell(22, 5.0, "LATEST QTR", align="R")

        # Native Horizontal Stacked Bar
        bar_x, bar_y, bar_w, bar_h = 14.0, sp_y + 13.0, 84.0, 6.5
        tot_sh = max(prom + fii + dii + pub, 1.0)
        cur_bx = bar_x
        for val_s, col_s in [(prom, BLUE), (fii, EMERALD), (dii, AMBER), (pub, MUTED)]:
            seg = bar_w * (val_s / tot_sh)
            if seg > 0.2:
                pdf.set_fill_color(*col_s)
                pdf.rect(cur_bx, bar_y, seg, bar_h, style="F")
                cur_bx += seg

        # Color-coded Legend Row
        leg_y = bar_y + 9.2
        leg_items = [
            (f"Prom {prom:.1f}%", BLUE),
            (f"FII {fii:.1f}%", GREEN),
            (f"DII {dii:.1f}%", AMBER_TXT),
            (f"Pub {pub:.1f}%", SLATE),
        ]
        for i, (lt, lc) in enumerate(leg_items):
            pdf.set_xy(14.0 + i * 21.0, leg_y)
            pdf.set_font("Helvetica", "B", 6.8)
            pdf.set_text_color(*lc)
            pdf.cell(21.0, 4.0, lt)

        # Ownership Cohort Table
        ot_y = leg_y + 9.0
        pdf.set_xy(14, ot_y)
        pdf.set_fill_color(*BG_LIGHT)
        pdf.set_font("Helvetica", "B", 7.0)
        pdf.set_text_color(*SLATE)
        pdf.cell(42, 7.0, " COHORT", border="TB", fill=True)
        pdf.cell(21, 7.0, "HOLDING ", border="TB", fill=True, align="R")
        pdf.cell(21, 7.0, "QOQ DELTA ", border="TB", fill=True, align="R")

        cohorts = [
            ("Promoters", c.get("promoter_holding_pct"), c.get("promoter_qoq_change")),
            ("Foreign Inst. (FII)", c.get("fii_holding_pct"), c.get("fii_qoq_change")),
            ("Domestic Inst. (DII)", c.get("dii_holding_pct"), c.get("dii_qoq_change")),
            ("Public / Retail", pub, None),
        ]
        cy_o = ot_y + 7.5
        for nm, hld, dq in cohorts:
            pdf.set_xy(14, cy_o)
            pdf.set_font("Helvetica", "", 7.6)
            pdf.set_text_color(*NAVY)
            pdf.cell(42, 8.2, f" {nm}", border="B")
            pdf.cell(21, 8.2, f"{_fmt(hld, '%')} ", border="B", align="R")
            dq_col = GREEN if (dq is not None and dq > 0) else (RED if (dq is not None and dq < 0) else SLATE)
            dq_txt = f"{dq:+.2f}%" if dq is not None else "-"
            pdf.set_font("Helvetica", "B", 7.6)
            pdf.set_text_color(*dq_col)
            pdf.cell(21, 8.2, f"{dq_txt} ", border="B", align="R")
            cy_o += 8.2

        # Quarterly Ownership Snapshot Note inside bottom of left card
        pdf.set_xy(14, sp_y + sp_h - 32.0)
        pdf.set_fill_color(*BG_LIGHT)
        pdf.set_draw_color(*BORDER)
        pdf.rect(14, sp_y + sp_h - 34.0, 84.0, 28.0, style="DF")
        pdf.set_xy(17, sp_y + sp_h - 31.0)
        pdf.set_font("Helvetica", "B", 7.2)
        pdf.set_text_color(*NAVY)
        pdf.cell(78, 4.2, "Institutional Ownership Flow Readout")
        pdf.set_xy(17, sp_y + sp_h - 25.5)
        pdf.set_font("Helvetica", "", 7.2)
        pdf.set_text_color(*SLATE)
        inst_sum = (
            f"Combined institutional stake (FII + DII) stands at {fii + dii:.2f}% alongside "
            f"{prom:.2f}% promoter alignment. Net QoQ institutional drift: "
            f"{((c.get('fii_qoq_change') or 0) + (c.get('dii_qoq_change') or 0)):+.2f}%."
        )
        pdf.multi_cell(78, 4.2, inst_sum)

        # Right Card: 9-Point Piotroski F-Score & Forensic Audit
        rx = 108.0
        pdf.set_fill_color(255, 255, 255)
        pdf.set_draw_color(*BORDER)
        pdf.rect(rx, sp_y, 92.0, sp_h, style="DF")

        flags = c.get("forensic_red_flags") or []
        f_score = c.get("piotroski_f_score")
        pdf.set_xy(rx + 4.0, sp_y + 4.0)
        pdf.set_font("Helvetica", "B", 8.6)
        pdf.set_text_color(*NAVY)
        pdf.cell(56, 5.0, f"Piotroski F-Score ({_fmt(f_score)}/9)")

        fl_bg, fl_fg = (GREEN_BG, GREEN_TXT) if not flags else (RED_BG, RED_TXT)
        pdf.set_xy(rx + 62.0, sp_y + 3.8)
        pdf.set_fill_color(*fl_bg)
        pdf.set_text_color(*fl_fg)
        pdf.set_font("Helvetica", "B", 7.0)
        pdf.cell(26.0, 5.2, f"{len(flags)} RED FLAGS", fill=True, align="C")

        pdf.set_draw_color(*BORDER)
        pdf.line(rx + 4.0, sp_y + 11.2, rx + 88.0, sp_y + 11.2)

        f_lines = [re.sub(r"^\[\+\]\s*PASS:\s*", "", _safe(x)).strip() for x in (c.get("f_score_breakdown") or [])]
        py_f = sp_y + 14.0
        for item_txt in f_lines[:9]:
            pdf.set_xy(rx + 4.0, py_f)
            pdf.set_font("Helvetica", "", 7.3)
            pdf.set_text_color(*NAVY)
            pdf.cell(72.0, 7.6, _clip_sentence(item_txt, 44), border="B")
            pdf.set_font("Helvetica", "B", 7.2)
            pdf.set_text_color(*GREEN)
            pdf.cell(12.0, 7.6, "1/1", border="B", align="R")
            py_f += 7.6
        if not f_lines:
            pdf.set_xy(rx + 4.0, py_f)
            pdf.set_font("Helvetica", "", 7.5)
            pdf.set_text_color(*MUTED)
            pdf.cell(84, 7.0, "Detailed Piotroski breakdown unavailable.")

        # Forensic Audit Gate Status Strip at bottom of Right Card
        fg_y = sp_y + sp_h - 34.0
        pdf.set_fill_color(*(GREEN_BG if not flags else RED_BG))
        pdf.set_draw_color(*(GREEN if not flags else RED))
        pdf.rect(rx + 4.0, fg_y, 84.0, 28.0, style="DF")
        pdf.set_xy(rx + 7.0, fg_y + 3.0)
        pdf.set_font("Helvetica", "B", 7.4)
        pdf.set_text_color(*(GREEN_TXT if not flags else RED_TXT))
        pdf.cell(78, 4.4, "FORENSIC AUDIT GATE: ALL CLEAR" if not flags else "FORENSIC AUDIT FLAGS DETECTED")
        pdf.set_xy(rx + 7.0, fg_y + 8.6)
        pdf.set_font("Helvetica", "", 7.2)
        pdf.set_text_color(*(GREEN_TXT if not flags else RED_TXT))
        fl_summary = (
            f"Zero acute balance-sheet or cash-flow manipulation red flags detected. "
            f"CFO/PAT verified at {_fmt(c.get('cfo_to_pat_ratio'), 'x')} and D/E at {_fmt(c.get('debt_to_equity'), 'x')}."
            if not flags
            else _clip_sentence(" | ".join(flags[:2]), 160)
        )
        pdf.multi_cell(78, 4.1, fl_summary)

        # =====================================================================
        # PAGE 5: LANGGRAPH DIALECTICAL SYNTHESIS, ARBITER & TRADE PLAN
        # =====================================================================
        pdf.add_page()
        audit_ok = bool(res.get("audit_passed", True))
        pdf.section_bar(
            "Section 5: LangGraph Adversarial Research Synthesis & Risk Plan",
            "NODE 5 AUDIT GATE: VERIFIED" if audit_ok else "NODE 5 AUDIT GATE: REVIEW",
            GREEN_BG if audit_ok else AMBER_BG,
            GREEN_TXT if audit_ok else AMBER_TXT,
        )

        # Side-by-Side Equal-Height Bull vs. Bear Cards
        col_y = pdf.get_y() + 1.0
        col_h = 122.0
        col_w = 92.0

        bull_sections = _parse_agent_sections(
            res.get("bull_thesis", ""),
            [
                ("(A) Fundamental Fortress", f"Composite FinGraph Score {_fmt(c.get('composite_fingraph_score'))}/100 anchored by ROCE {_fmt(c.get('roce_pct'), '%')} and Piotroski {_fmt(c.get('piotroski_f_score'))}/9."),
                ("(B) Valuation & Cash Flow", f"Trades at P/E {_fmt(c.get('current_pe'), 'x')} vs 5Y median {_fmt(c.get('median_5yr_pe'), 'x')} with CFO/PAT {_fmt(c.get('cfo_to_pat_ratio'), 'x')}."),
                ("(C) Institutional Support", f"Promoter holding at {_fmt(c.get('promoter_holding_pct'), '%')}, DII at {_fmt(c.get('dii_holding_pct'), '%')}, FII at {_fmt(c.get('fii_holding_pct'), '%')}."),
            ],
        )
        bear_sections = _parse_agent_sections(
            res.get("bear_thesis", ""),
            [
                ("(A) Technical & Momentum Risks", f"Momentum score {_fmt(c.get('momentum_score'))}/100; spot Rs. {_fmt(m.get('ltp'))} vs 200-EMA Rs. {_fmt(m.get('ema_200'))} ({_fmt(m.get('pct_from_52w_high'), '%')} off 52W high)."),
                ("(B) Due Diligence & Flows", f"Passed {dd_p}/{dd_e} due diligence gates; monitor FII QoQ ({_fmt(c.get('fii_qoq_change'), '%')}) and DII QoQ ({_fmt(c.get('dii_qoq_change'), '%')})."),
                ("(C) Forensic Watchpoints", _clip_sentence("; ".join(flags) if flags else "No acute accounting flags; monitor margin durability and valuation dispersion.", 220)),
            ],
        )

        for sx, top_col, card_title, tag_txt, sections in [
            (10.0, GREEN, "Node 2: Bullish Researcher Thesis", "UPSIDE", bull_sections),
            (108.0, RED, "Node 3: Bearish & Forensic Thesis", "RISK", bear_sections),
        ]:
            pdf.set_fill_color(255, 255, 255)
            pdf.set_draw_color(*BORDER)
            pdf.rect(sx, col_y, col_w, col_h, style="DF")
            pdf.set_fill_color(*top_col)
            pdf.rect(sx, col_y, col_w, 1.3, style="F")

            pdf.set_xy(sx + 4.0, col_y + 3.8)
            pdf.set_font("Helvetica", "B", 8.6)
            pdf.set_text_color(*NAVY)
            pdf.cell(68, 5.0, card_title)
            pdf.set_xy(sx + 72.0, col_y + 3.8)
            pdf.set_font("Helvetica", "B", 7.2)
            pdf.set_text_color(*top_col)
            pdf.cell(16, 5.0, tag_txt, align="R")

            pdf.set_draw_color(*BORDER)
            pdf.line(sx + 4.0, col_y + 10.5, sx + col_w - 4.0, col_y + 10.5)

            cy_s = col_y + 13.5
            for shdr, sbody in sections[:3]:
                if cy_s > col_y + col_h - 14:
                    break
                pdf.set_xy(sx + 4.0, cy_s)
                pdf.set_font("Helvetica", "B", 7.4)
                pdf.set_text_color(*top_col)
                pdf.cell(col_w - 8.0, 4.2, _clip_sentence(shdr, 48).upper())
                pdf.set_xy(sx + 4.0, cy_s + 4.8)
                pdf.set_font("Helvetica", "", 7.5)
                pdf.set_text_color(*NAVY)
                pdf.multi_cell(col_w - 8.0, 4.1, _clip_sentence(sbody, 235))
                cy_s = pdf.get_y() + 4.2

        # Node 4: Chief Investment Arbiter Synthesis Box
        ay = col_y + col_h + 6.0
        ah = 43.0
        pdf.set_fill_color(*BG_LIGHT)
        pdf.set_draw_color(*BORDER)
        pdf.rect(10, ay, 190, ah, style="DF")
        pdf.set_xy(14, ay + 3.8)
        pdf.set_font("Helvetica", "B", 8.8)
        pdf.set_text_color(*BLUE)
        pdf.cell(120, 5.0, "Node 4: Chief Investment Arbiter Resolution")

        v_badge = f"VERDICT: {_safe(verdict)}"
        pdf.set_font("Helvetica", "B", 7.2)
        vb_w = min(56.0, max(32.0, pdf.get_string_width(v_badge) + 6.0))
        pdf.set_xy(196.0 - vb_w, ay + 3.6)
        pdf.set_fill_color(*v_bg)
        pdf.set_text_color(*v_fg)
        pdf.cell(vb_w, 5.4, v_badge, fill=True, align="C")

        pdf.set_xy(14, ay + 11.5)
        pdf.set_font("Helvetica", "", 7.9)
        pdf.set_text_color(*NAVY)
        pdf.multi_cell(182, 4.5, _clip_sentence(_extract_arbiter_summary(res, c, m, verdict), 480))

        # Actionable Trade & Risk Management Plan (3-Column Unified Box)
        py = ay + ah + 6.0
        ph = 29.0
        entry_ref = m.get("sma_50") or pivs.get("S1") or m.get("ltp")
        trigger_ref = m.get("ema_200") or pivs.get("R1")
        stop_ref = pivs.get("S1") or m.get("sma_50")

        pdf.set_fill_color(255, 255, 255)
        pdf.set_draw_color(*BORDER)
        pdf.rect(10, py, 190, ph, style="DF")
        plan_cols = [
            ("STAGED ENTRY ZONE", f"Rs. {_fmt(entry_ref)} - Rs. {_fmt(m.get('ltp'))}", "Near 50-SMA / S1 Support", BLUE),
            ("CONVICTION BREAKOUT TRIGGER", f"Close > Rs. {_fmt(trigger_ref)}", "Sustained Daily 200-EMA", GREEN),
            ("THESIS INVALIDATION / STOP", f"Close < Rs. {_fmt(stop_ref)}", "Weekly or CFO/PAT < 0.80x", RED),
        ]
        cw3 = 190.0 / 3.0
        for idx, (phdr, pval, psub, pcol) in enumerate(plan_cols):
            px = 10.0 + idx * cw3
            if idx > 0:
                pdf.set_draw_color(*BORDER)
                pdf.line(px, py, px, py + ph)
            pdf.set_xy(px + 4.0, py + 4.0)
            pdf.set_font("Helvetica", "B", 7.0)
            pdf.set_text_color(*pcol)
            pdf.cell(cw3 - 8.0, 4.2, phdr)
            pdf.set_xy(px + 4.0, py + 10.8)
            pdf.set_font("Helvetica", "B", 9.6)
            pdf.set_text_color(*NAVY)
            pdf.cell(cw3 - 8.0, 5.5, _safe(pval))
            pdf.set_xy(px + 4.0, py + 19.2)
            pdf.set_font("Helvetica", "", 7.2)
            pdf.set_text_color(*SLATE)
            pdf.cell(cw3 - 8.0, 4.2, psub)

        # Formal Institutional Compliance Disclaimer
        disc_y = py + ph + 6.0
        pdf.set_fill_color(*BG_LIGHT)
        pdf.set_draw_color(*BORDER)
        pdf.rect(10, disc_y, 190, 21.5, style="DF")
        pdf.set_xy(14, disc_y + 3.2)
        pdf.set_font("Helvetica", "", 7.2)
        pdf.set_text_color(*SLATE)
        disclaimer = (
            "Compliance Disclaimer: This document is generated autonomously by FinGraph-India using deterministic Ind-AS "
            "consolidated statements and NSE market telemetry for educational and quantitative research purposes only. "
            "FinGraph-India is not a SEBI-registered investment advisor or research analyst; readers should consult a "
            "qualified financial advisor before executing equity transactions."
        )
        pdf.multi_cell(182, 4.1, disclaimer)

    return bytes(pdf.output())
