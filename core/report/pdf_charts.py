from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd


def _find_row(table_dict: dict, keywords: list) -> pd.Series:
    if not table_dict:
        return pd.Series(dtype=float)
    df = pd.DataFrame(table_dict)
    cols = [c for c in df.columns if "TTM" not in str(c).upper()]
    if cols:
        df = df[cols]
    for kw in keywords:
        for idx in df.index:
            if kw.lower() in str(idx).lower():
                return pd.to_numeric(df.loc[idx], errors="coerce").dropna()
    return pd.Series(dtype=float)


def _short_yr(col) -> str:
    s = str(col).strip()
    parts = s.split()
    if len(parts) >= 2 and parts[-1].isdigit():
        return f"FY{parts[-1][-2:]}"
    return s[-6:]


def _short_num(v: float) -> str:
    av = abs(v)
    if av >= 100000:
        return f"{v/100000:.2f}L"
    if av >= 1000:
        return f"{v/1000:.1f}K"
    return f"{v:.0f}"


def plot_price_volume(m: dict, out_path: Path) -> None:
    """Stitch Page 1: Dark price line, amber 50-SMA, dashed blue 200-EMA, right price axis & lower volume."""
    recs = m.get("chart_series") or []
    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(9.6, 3.35), dpi=220, sharex=True,
        gridspec_kw={"height_ratios": [3.5, 1.0], "hspace": 0.06},
    )
    fig.patch.set_facecolor("white")

    if not recs:
        ax1.text(0.5, 0.5, "1-Year Daily Telemetry Unavailable", ha="center", va="center", fontsize=9, color="#64748B")
        ax1.axis("off")
        ax2.axis("off")
        fig.savefig(out_path, dpi=220, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        return

    df = pd.DataFrame(recs)
    df["dt"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["dt", "close"]).tail(252)

    ax1.set_facecolor("white")
    ax1.grid(axis="y", color="#E2E8F0", lw=0.7, zorder=0)
    if "ema_200" in df and df["ema_200"].notna().any():
        ax1.plot(df["dt"], df["ema_200"], color="#2563EB", lw=1.35, ls="--", label="200-EMA", zorder=2)
    if "sma_50" in df and df["sma_50"].notna().any():
        ax1.plot(df["dt"], df["sma_50"], color="#D97706", lw=1.35, label="50-SMA", zorder=3)
    ax1.plot(df["dt"], df["close"], color="#0F172A", lw=1.65, label="Price", zorder=4)

    last_dt, last_c = df["dt"].iloc[-1], float(df["close"].iloc[-1])
    ax1.scatter([last_dt], [last_c], color="#15803D", s=26, zorder=5)
    ax1.annotate(
        f" Rs.{last_c:,.0f} ",
        xy=(last_dt, last_c), xytext=(6, 0), textcoords="offset points",
        va="center", ha="left", fontsize=7.5, fontweight="bold", color="#14532D",
        bbox=dict(boxstyle="round,pad=0.2", facecolor="#DCFCE7", edgecolor="none"),
        zorder=6,
    )

    ax1.yaxis.tick_right()
    ax1.tick_params(axis="y", labelsize=7.5, colors="#475569", length=0)
    ax1.tick_params(axis="x", length=0)
    for sp in ("top", "left", "right"):
        ax1.spines[sp].set_visible(False)
    ax1.spines["bottom"].set_color("#CBD5E1")
    ax1.legend(loc="upper right", frameon=False, ncol=3, fontsize=7.5, bbox_to_anchor=(0.98, 1.15))

    ax2.set_facecolor("white")
    vols = pd.to_numeric(df.get("volume", 0), errors="coerce").fillna(0)
    if "open" in df:
        cols = ["#86EFAC" if c >= o else "#CBD5E1" for c, o in zip(df["close"], df["open"])]
    else:
        cols = "#CBD5E1"
    ax2.bar(df["dt"], vols / 1e6, color=cols, width=1.15, zorder=2)
    ax2.yaxis.tick_right()
    ax2.tick_params(axis="y", labelsize=6.8, colors="#94A3B8", length=0)
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%b '%y"))
    ax2.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    ax2.tick_params(axis="x", labelsize=7.2, colors="#475569", length=0)
    for sp in ("top", "left", "right"):
        ax2.spines[sp].set_visible(False)
    ax2.spines["bottom"].set_color("#E2E8F0")

    fig.subplots_adjust(left=0.02, right=0.90, top=0.90, bottom=0.10)
    fig.savefig(out_path, dpi=220, bbox_inches="tight", pad_inches=0.06, facecolor="white")
    plt.close(fig)


def plot_financial_6grid(t: dict, c: dict, out_path: Path) -> None:
    """Stitch Page 2: 2x3 Print-Grade Analytical Grid (Rev/PAT, Margins, ROCE/ROE, Solvency, CFO/PAT, CAGR)."""
    pnl = t.get("profit_loss") or {}
    bs = t.get("balance_sheet") or {}
    cf = t.get("cash_flow") or {}
    rat = t.get("ratios") or {}

    fig, axes = plt.subplots(3, 2, figsize=(9.6, 6.2), dpi=220)
    fig.patch.set_facecolor("white")

    def _style(ax, title: str, badge: str = "", badge_col: str = "#2563EB"):
        ax.set_facecolor("white")
        ax.grid(axis="y", color="#F1F5F9", lw=0.8, zorder=0)
        for sp in ("top", "right", "left"):
            ax.spines[sp].set_visible(False)
        ax.spines["bottom"].set_color("#CBD5E1")
        ax.tick_params(axis="x", labelsize=7.2, colors="#475569", length=0)
        ax.tick_params(axis="y", labelsize=6.8, colors="#64748B", length=0)
        ax.set_title(title, loc="left", fontsize=8.4, fontweight="bold", color="#0F172A", pad=7)
        if badge:
            ax.text(1.0, 1.06, badge, transform=ax.transAxes, ha="right", va="bottom",
                    fontsize=7.2, fontweight="bold", color=badge_col)

    # Panel 1: Revenue & Net Profit
    ax = axes[0, 0]
    rev = _find_row(pnl, ["sales", "revenue", "interest earned"]).tail(5)
    pat = _find_row(pnl, ["net profit"]).reindex(rev.index).fillna(0)
    if len(rev) >= 2:
        x = np.arange(len(rev))
        ax.bar(x - 0.17, rev.values, width=0.32, color="#2563EB", zorder=3)
        ax.bar(x + 0.17, pat.values, width=0.32, color="#15803D", zorder=3)
        ax.set_xticks(x)
        ax.set_xticklabels([_short_yr(k) for k in rev.index])
        ax.text(x[-1] - 0.17, rev.values[-1] * 1.02, _short_num(rev.values[-1]), ha="center", va="bottom", fontsize=6.8, fontweight="bold", color="#0F172A")
        ax.text(x[-1] + 0.17, pat.values[-1] * 1.04, _short_num(pat.values[-1]), ha="center", va="bottom", fontsize=6.8, fontweight="bold", color="#15803D")
        ax.set_ylim(0, max(rev.values.max(), 1) * 1.22)
    else:
        ax.text(0.5, 0.5, "Unavailable", ha="center", va="center", color="#94A3B8", fontsize=8)
    _style(ax, "Revenue & Net Profit (Rs. Cr)", "BLUE REV | GREEN PAT", "#2563EB")

    # Panel 2: OPM % & Net Margin %
    ax = axes[0, 1]
    opm = _find_row(pnl, ["opm %", "financing margin"]).tail(5)
    npm = ((pat / rev.replace(0, np.nan)) * 100.0).dropna().tail(5) if len(rev) >= 2 else pd.Series(dtype=float)
    idx_m = opm.index if len(opm) >= 2 else npm.index
    if len(idx_m) >= 2:
        x = np.arange(len(idx_m))
        b_txt = ""
        if len(opm) >= 2:
            vals_o = opm.reindex(idx_m).values
            ax.plot(x, vals_o, color="#D97706", lw=1.8, marker="o", ms=3.5, zorder=3)
            b_txt = f"OPM {vals_o[-1]:.1f}%"
        if len(npm) >= 2:
            vals_n = npm.reindex(idx_m).values
            ax.plot(x, vals_n, color="#2563EB", lw=1.8, marker="o", ms=3.5, zorder=3)
            b_txt += f" / NPM {vals_n[-1]:.1f}%"
        ax.set_xticks(x)
        ax.set_xticklabels([_short_yr(k) for k in idx_m])
        _style(ax, "OPM % & Net Margin % Trend", b_txt.strip(" /"), "#B45309")
    else:
        ax.text(0.5, 0.5, "Unavailable", ha="center", va="center", color="#94A3B8", fontsize=8)
        _style(ax, "OPM % & Net Margin % Trend")

    # Panel 3: Return Ratios - ROCE % vs ROE %
    ax = axes[1, 0]
    roce_s = _find_row(rat, ["roce"]).tail(5)
    eq_s = (_find_row(bs, ["equity capital"]).fillna(0) + _find_row(bs, ["reserves"]).fillna(0)).dropna().tail(5)
    roe_s = ((pat.reindex(eq_s.index) / eq_s.replace(0, np.nan)) * 100.0).dropna().tail(5) if len(eq_s) >= 2 else pd.Series(dtype=float)
    r_roce, r_roe = c.get("roce_pct"), c.get("roe_pct")
    if len(roce_s) >= 2 and len(roe_s) >= 2:
        common = roce_s.index.intersection(roe_s.index)[-5:]
        if len(common) >= 2:
            x = np.arange(len(common))
            ax.bar(x - 0.17, roce_s.reindex(common).values, width=0.32, color="#2563EB", zorder=3)
            ax.bar(x + 0.17, roe_s.reindex(common).values, width=0.32, color="#10B981", zorder=3)
            ax.set_xticks(x)
            ax.set_xticklabels([_short_yr(k) for k in common])
            ax.set_ylim(0, max(roce_s.reindex(common).max(), roe_s.reindex(common).max(), 10) * 1.25)
    elif r_roce is not None or r_roe is not None:
        vals = [r_roce or 0, r_roe or 0]
        ax.bar([0, 1], vals, width=0.42, color=["#2563EB", "#10B981"], zorder=3)
        ax.set_xticks([0, 1])
        ax.set_xticklabels(["ROCE %", "ROE %"])
        for i, v in enumerate(vals):
            ax.text(i, v + 1.2, f"{v:.1f}%", ha="center", va="bottom", fontsize=7.5, fontweight="bold", color="#0F172A")
        ax.set_ylim(0, max(vals + [15]) * 1.25)
    else:
        ax.text(0.5, 0.5, "Unavailable", ha="center", va="center", color="#94A3B8", fontsize=8)
    b3 = f"{r_roce:.1f}% / {r_roe:.1f}%" if (r_roce is not None and r_roe is not None) else ""
    _style(ax, "Return Ratios - ROCE % vs ROE %", b3, "#15803D")

    # Panel 4: Balance Sheet Solvency (Equity vs Borrowings)
    ax = axes[1, 1]
    debt_s = _find_row(bs, ["borrowings"]).tail(5)
    if len(eq_s) >= 2:
        idx_s = eq_s.index[-5:]
        eq_v = eq_s.reindex(idx_s).fillna(0).values
        dt_v = debt_s.reindex(idx_s).fillna(0).values
        x = np.arange(len(idx_s))
        ax.bar(x - 0.17, eq_v, width=0.32, color="#2563EB", zorder=3)
        ax.bar(x + 0.17, dt_v, width=0.32, color="#DC2626", zorder=3)
        ax.set_xticks(x)
        ax.set_xticklabels([_short_yr(k) for k in idx_s])
        ax.set_ylim(0, max(eq_v.max(), dt_v.max(), 1) * 1.22)
    else:
        ax.text(0.5, 0.5, "Unavailable", ha="center", va="center", color="#94A3B8", fontsize=8)
    de = c.get("debt_to_equity")
    _style(ax, "Balance Sheet Solvency (Equity vs Debt)", f"D/E: {de}x" if de is not None else "", "#15803D")

    # Panel 5: Earnings Quality - CFO vs PAT
    ax = axes[2, 0]
    cfo_s = _find_row(cf, ["cash from operating activity", "operating activity"]).tail(5)
    if len(cfo_s) >= 2:
        idx_c = cfo_s.index[-5:]
        cfo_v = cfo_s.reindex(idx_c).fillna(0).values
        pat_v = pat.reindex(idx_c).fillna(0).values
        x = np.arange(len(idx_c))
        ax.bar(x - 0.17, cfo_v, width=0.32, color="#15803D", zorder=3)
        ax.bar(x + 0.17, pat_v, width=0.32, color="#64748B", zorder=3)
        ax.set_xticks(x)
        ax.set_xticklabels([_short_yr(k) for k in idx_c])
        ax.set_ylim(min(0, cfo_v.min() * 1.15), max(cfo_v.max(), pat_v.max(), 1) * 1.22)
    else:
        ax.text(0.5, 0.5, "Unavailable", ha="center", va="center", color="#94A3B8", fontsize=8)
    cpr = c.get("cfo_to_pat_ratio")
    _style(ax, "Earnings Quality: CFO vs PAT (Rs. Cr)", f"CFO/PAT: {cpr}x" if cpr is not None else "", "#15803D")

    # Panel 6: Compounding Growth (3Y / 5Y / 10Y CAGR)
    ax = axes[2, 1]
    s_cg = [c.get("sales_cagr_3y") or 0, c.get("sales_cagr_5y") or 0, c.get("sales_cagr_10y") or 0]
    p_cg = [c.get("profit_cagr_3y") or 0, c.get("profit_cagr_5y") or 0, c.get("profit_cagr_10y") or 0]
    x = np.arange(3)
    ax.bar(x - 0.17, s_cg, width=0.32, color="#2563EB", zorder=3)
    ax.bar(x + 0.17, p_cg, width=0.32, color="#15803D", zorder=3)
    for i, (sv, pv) in enumerate(zip(s_cg, p_cg)):
        ax.text(i - 0.17, max(sv, 0) + 0.8, f"{sv:.1f}%", ha="center", va="bottom", fontsize=6.6, fontweight="bold", color="#2563EB")
        ax.text(i + 0.17, max(pv, 0) + 0.8, f"{pv:.1f}%", ha="center", va="bottom", fontsize=6.6, fontweight="bold", color="#15803D")
    ax.set_xticks(x)
    ax.set_xticklabels(["3Y CAGR", "5Y CAGR", "10Y CAGR"])
    ax.set_ylim(min(0, min(s_cg + p_cg) - 2), max(max(s_cg + p_cg), 10) * 1.28)
    _style(ax, "Compounding Growth (CAGR %)", "SALES | PROFIT", "#2563EB")

    fig.tight_layout(h_pad=1.35, w_pad=1.6)
    fig.savefig(out_path, dpi=220, bbox_inches="tight", pad_inches=0.06, facecolor="white")
    plt.close(fig)


def plot_pivot_ladder(m: dict, out_path: Path) -> None:
    """Stitch Page 3: Horizontal Classic Pivot Support & Resistance Price Ladder with integrated Spot badge."""
    pivots = m.get("pivots") or {}
    ltp = m.get("ltp")
    fig, ax = plt.subplots(figsize=(9.4, 2.25), dpi=220)
    fig.patch.set_facecolor("white")

    levels = [k for k in ("S3", "S2", "S1", "PIVOT", "R1", "R2", "R3") if k in pivots and pivots[k] is not None]
    if len(levels) < 5 or ltp is None:
        ax.text(0.5, 0.5, "Pivot Support & Resistance Ladder Unavailable", ha="center", va="center", fontsize=9, color="#64748B")
        ax.axis("off")
        fig.savefig(out_path, dpi=220, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        return

    vals = [float(pivots[k]) for k in levels]
    ltp_f = float(ltp)
    x_min, x_max = min(vals + [ltp_f]), max(vals + [ltp_f])
    span = (x_max - x_min) if x_max > x_min else max(ltp_f * 0.05, 1.0)
    pad = span * 0.07
    piv_v = float(pivots.get("PIVOT", np.median(vals)))

    ax.axvspan(x_min - pad * 0.4, piv_v, ymin=0.38, ymax=0.74, color="#DCFCE7", alpha=0.55, zorder=1)
    ax.axvspan(piv_v, x_max + pad * 0.4, ymin=0.38, ymax=0.74, color="#FEE2E2", alpha=0.55, zorder=1)
    ax.hlines(0.56, x_min - pad * 0.4, x_max + pad * 0.4, color="#94A3B8", lw=1.7, zorder=2)

    for k, v in zip(levels, vals):
        col = "#DC2626" if k.startswith("R") else ("#15803D" if k.startswith("S") else "#0F172A")
        ax.vlines(v, 0.45, 0.67, color=col, lw=1.8, zorder=3)
        ax.text(v, 0.79, k, ha="center", va="bottom", fontsize=7.6, fontweight="bold", color=col, zorder=5)
        ax.text(v, 0.34, f"Rs.{v:,.0f}", ha="center", va="top", fontsize=7.0, color=col, zorder=5)

    ax.vlines(ltp_f, 0.39, 0.74, color="#2563EB", lw=2.3, zorder=6)
    ax.scatter([ltp_f], [0.56], color="#2563EB", s=48, zorder=7)
    ax.text(
        ltp_f, 0.12, f"SPOT Rs.{ltp_f:,.2f}",
        ha="center", va="center", fontsize=7.6, fontweight="bold", color="white", zorder=8,
        bbox=dict(boxstyle="round,pad=0.28", facecolor="#2563EB", edgecolor="none"),
    )

    ax.text(x_min - pad * 0.4, -0.06, "SUPPORT DEMAND ZONES (S1-S3)", ha="left", va="center", fontsize=6.8, fontweight="bold", color="#14532D")
    ax.text(x_max + pad * 0.4, -0.06, "OVERHEAD SUPPLY ZONES (R1-R3)", ha="right", va="center", fontsize=6.8, fontweight="bold", color="#7F1D1D")

    ax.set_xlim(x_min - pad, x_max + pad)
    ax.set_ylim(-0.14, 0.96)
    ax.axis("off")

    fig.tight_layout(pad=0.25)
    fig.savefig(out_path, dpi=220, bbox_inches="tight", pad_inches=0.05, facecolor="white")
    plt.close(fig)
