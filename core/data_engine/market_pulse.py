import os
import json
import requests
import pandas as pd
from datetime import datetime, timedelta
from dotenv import load_dotenv
from config import CACHE_DIR, get_secret

INDICES = [
    ("NIFTY 50", "NSE_INDEX|Nifty 50"),
    ("NIFTY BANK", "NSE_INDEX|Nifty Bank"),
    ("NIFTY IT", "NSE_INDEX|Nifty IT"),
    ("INDIA VIX", "NSE_INDEX|India VIX"),
]


def fetch_nse_market_pulse() -> list:
    """
    Fetches latest close and daily % change for core NSE indices with local JSON cache failover.
    Never crashes or blocks the landing page.
    """
    load_dotenv(override=True)
    token = get_secret("UPSTOX_ACCESS_TOKEN")
    cache_file = CACHE_DIR / "market_pulse.json"

    results = []
    if token:
        to_date = datetime.now().strftime("%Y-%m-%d")
        from_date = (datetime.now() - timedelta(days=12)).strftime("%Y-%m-%d")
        headers = {"Accept": "application/json", "Authorization": f"Bearer {token}"}

        # Try batch live index quotes first (exact real-time NSE levels during market hours)
        live_map = {}
        try:
            keys_csv = ",".join(k for _, k in INDICES)
            q_resp = requests.get(
                "https://api.upstox.com/v2/market-quote/quotes",
                headers=headers,
                params={"instrument_key": keys_csv},
                timeout=6,
            )
            if q_resp.status_code == 200:
                for v in (q_resp.json().get("data") or {}).values():
                    if isinstance(v, dict) and v.get("instrument_token"):
                        live_map[v["instrument_token"]] = v
        except Exception:
            pass

        for name, inst_key in INDICES:
            lq = live_map.get(inst_key)
            if lq and lq.get("last_price"):
                ltp = float(lq["last_price"])
                net_chg = lq.get("net_change")
                ohlc = lq.get("ohlc") or {}
                if net_chg is not None and ltp > float(net_chg):
                    prev_c = ltp - float(net_chg)
                    chg_pct = round((float(net_chg) / prev_c) * 100.0, 2) if prev_c > 0 else 0.0
                elif ohlc.get("close"):
                    prev_c = float(ohlc["close"])
                    chg_pct = round(((ltp - prev_c) / prev_c) * 100.0, 2) if prev_c > 0 else 0.0
                else:
                    chg_pct = 0.0
                results.append({
                    "name": name,
                    "value": round(ltp, 2),
                    "change_pct": chg_pct,
                    "as_of": datetime.now().strftime("%Y-%m-%d %H:%M"),
                })
                continue
            try:
                encoded = requests.utils.quote(inst_key, safe="")
                url = f"https://api.upstox.com/v2/historical-candle/{encoded}/day/{to_date}/{from_date}"
                resp = requests.get(url, headers=headers, timeout=6)
                if resp.status_code == 200:
                    candles = resp.json().get("data", {}).get("candles", [])
                    if candles:
                        # Upstox returns newest candle first
                        latest_c = float(candles[0][4])
                        prev_c = float(candles[1][4]) if len(candles) >= 2 else latest_c
                        chg_pct = round(((latest_c - prev_c) / prev_c) * 100.0, 2) if prev_c > 0 else 0.0
                        results.append({
                            "name": name,
                            "value": round(latest_c, 2),
                            "change_pct": chg_pct,
                            "as_of": str(candles[0][0])[:10],
                        })
                        continue
            except Exception:
                pass
            results.append({"name": name, "value": None, "change_pct": None, "as_of": None})

    # If live fetch returned valid data, cache it
    if any(r["value"] is not None for r in results):
        try:
            cache_file.write_text(json.dumps(results, indent=2), encoding="utf-8")
        except Exception:
            pass
        return results

    # Fallback to cached market pulse
    if cache_file.exists():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            if cached:
                return cached
        except Exception:
            pass

    return [{"name": name, "value": None, "change_pct": None, "as_of": None} for name, _ in INDICES]


def get_recent_cached_coverage(limit: int = 8) -> list:
    """Scans data/cache/ for previously analyzed stocks to populate the Recent Coverage grid."""
    items = []
    if not CACHE_DIR.exists():
        return items

    fund_files = sorted(
        CACHE_DIR.glob("*_fundamentals.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    for fpath in fund_files[:limit]:
        try:
            data = json.loads(fpath.read_text(encoding="utf-8"))
            sym = data.get("symbol")
            if not sym:
                continue
            top_r = data.get("top_ratios", {})
            ltp = top_r.get("Current Price")
            day_chg = None

            ohlcv_file = CACHE_DIR / f"{sym}_ohlcv.csv"
            if ohlcv_file.exists():
                try:
                    df = pd.read_csv(ohlcv_file)
                    if len(df) >= 1:
                        ltp = round(float(df["close"].iloc[-1]), 2)
                    if len(df) >= 2:
                        prev = float(df["close"].iloc[-2])
                        if prev > 0:
                            day_chg = round(((ltp - prev) / prev) * 100.0, 2)
                except Exception:
                    pass

            items.append({
                "symbol": sym,
                "name": data.get("nse_meta", {}).get("name", sym),
                "ltp": ltp,
                "day_change_pct": day_chg,
                "market_cap": top_r.get("Market Cap"),
                "pe": top_r.get("Stock P/E"),
                "roce": top_r.get("ROCE"),
            })
        except Exception:
            continue
    return items
