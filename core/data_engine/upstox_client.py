from core.security import safe_cache_path
import os
import requests
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from dotenv import load_dotenv
from config import CACHE_DIR, get_secret
from core.data_engine.screener_scraper import verify_nse_symbol



def _fetch_upstox_live_quote(instrument_key: str, token: str) -> dict:
    """Fetches exact live intraday LTP/OHLC/Volume from Upstox v2 Market Quote API."""
    if not token or not instrument_key:
        return {}
    headers = {"Accept": "application/json", "Authorization": f"Bearer {token}"}
    for ep in ("quotes", "ltp"):
        try:
            url = f"https://api.upstox.com/v2/market-quote/{ep}"
            resp = requests.get(url, headers=headers, params={"instrument_key": instrument_key}, timeout=8)
            if resp.status_code != 200:
                continue
            data = resp.json().get("data") or {}
            quote = next(
                (v for v in data.values() if isinstance(v, dict) and v.get("instrument_token") == instrument_key),
                next(iter(data.values()), None) if data else None,
            )
            if isinstance(quote, dict) and quote.get("last_price"):
                ltp = float(quote["last_price"])
                ohlc = quote.get("ohlc") or {}
                return {
                    "ltp": ltp,
                    "open": float(ohlc.get("open") or ltp),
                    "high": max(float(ohlc.get("high") or ltp), ltp),
                    "low": min(float(ohlc.get("low") or ltp), ltp),
                    "volume": float(quote.get("volume") or 0.0),
                }
        except Exception:
            continue
    return {}


def fetch_historical_candles(instrument_key: str, symbol: str, days: int = 400) -> tuple:
    """Fetches daily OHLCV candles with local CSV cache fallback."""
    load_dotenv(override=True)
    token = get_secret("UPSTOX_ACCESS_TOKEN")
    cache_csv = safe_cache_path(CACHE_DIR, f"{symbol.upper()}_ohlcv.csv")

    if token:
        try:
            to_date = datetime.now().strftime("%Y-%m-%d")
            from_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
            encoded_key = requests.utils.quote(instrument_key, safe="")
            url = f"https://api.upstox.com/v2/historical-candle/{encoded_key}/day/{to_date}/{from_date}"

            headers = {"Accept": "application/json", "Authorization": f"Bearer {token}"}
            resp = requests.get(url, headers=headers, timeout=15)
            resp.raise_for_status()
            candles = resp.json().get("data", {}).get("candles", [])

            if candles:
                df = pd.DataFrame(
                    candles, columns=["timestamp", "open", "high", "low", "close", "volume", "oi"]
                )
                df["timestamp"] = pd.to_datetime(df["timestamp"])
                df = df.sort_values("timestamp").reset_index(drop=True)

                # Merge live intraday quote so LTP & today's candle reflect real-time NSE price
                live = _fetch_upstox_live_quote(instrument_key, token)
                if live.get("ltp"):
                    today_str = datetime.now().strftime("%Y-%m-%d")
                    tz = df["timestamp"].iloc[-1].tz if not df.empty else None
                    now_ts = pd.Timestamp(datetime.now().strftime("%Y-%m-%d %H:%M:%S"), tz=tz)
                    last_str = str(df["timestamp"].iloc[-1])[:10] if not df.empty else ""
                    if last_str == today_str:
                        df.loc[df.index[-1], "timestamp"] = now_ts
                        df.loc[df.index[-1], "close"] = live["ltp"]
                        df.loc[df.index[-1], "high"] = max(float(df["high"].iloc[-1]), live["high"])
                        df.loc[df.index[-1], "low"] = min(float(df["low"].iloc[-1]), live["low"])
                        if live["volume"] > 0:
                            df.loc[df.index[-1], "volume"] = live["volume"]
                    else:
                        live_row = pd.DataFrame([{
                            "timestamp": now_ts,
                            "open": live["open"],
                            "high": live["high"],
                            "low": live["low"],
                            "close": live["ltp"],
                            "volume": live["volume"],
                            "oi": 0.0,
                        }])
                        df = pd.concat([df, live_row], ignore_index=True)

                try:
                    df.to_csv(cache_csv, index=False)
                except Exception:
                    pass
                return df, "LIVE"
        except Exception:
            pass

    if cache_csv.exists():
        try:
            df = pd.read_csv(cache_csv)
            df["timestamp"] = pd.to_datetime(df["timestamp"])
            df = df.sort_values("timestamp").reset_index(drop=True)
            if not df.empty:
                return df, "CACHED"
        except Exception:
            pass

    return pd.DataFrame(), "DATA_UNAVAILABLE"


def _unavailable_telemetry(symbol: str, company_name: str, instrument_key: str, reason: str) -> dict:
    return {
        "symbol": symbol,
        "company_name": company_name,
        "instrument_key": instrument_key or "N/A",
        "telemetry_available": False,
        "telemetry_status": "DATA_UNAVAILABLE",
        "error": reason,
        "as_of_date": "Data Unavailable",
        "ltp": None,
        "day_change_pct": None,
        "return_1y_pct": None,
        "avg_volume_20d": None,
        "sma_20": None,
        "sma_50": None,
        "ema_200": None,
        "bb_upper": None,
        "bb_lower": None,
        "rsi_14": None,
        "macd": None,
        "macd_signal": None,
        "macd_histogram": None,
        "atr_14": None,
        "volume_vs_20d_avg": None,
        "high_52w": None,
        "low_52w": None,
        "pct_from_52w_high": None,
        "trend_regime": "DATA_UNAVAILABLE",
        "sma_matrix": {},
        "ema_matrix": {},
        "pivots": {},
        "chart_series": [],
    }


def compute_technical_telemetry(symbol: str, isin: str = None) -> dict:
    """Computes technical indicators, SMA/EMA matrices, Pivot Levels & OHLCV chart series."""
    symbol = symbol.upper().strip()
    company_name = symbol

    if not isin:
        meta = verify_nse_symbol(symbol)
        isin = meta.get("isin")
        company_name = meta.get("name", symbol)

    if not isin:
        try:
            from core.data_engine.logo_fetcher import KNOWN_ISINS
            isin = KNOWN_ISINS.get(symbol)
        except Exception:
            pass

    if not isin:
        tok = get_secret("UPSTOX_ACCESS_TOKEN")
        if tok:
            try:
                sr = requests.get(
                    "https://api.upstox.com/v2/instruments/search",
                    headers={"Accept": "application/json", "Authorization": f"Bearer {tok}"},
                    params={"query": symbol, "exchanges": "NSE", "segments": "EQ", "records": 10},
                    timeout=6,
                )
                if sr.status_code == 200:
                    for item in sr.json().get("data") or []:
                        if str(item.get("trading_symbol", "")).upper() == symbol and item.get("isin"):
                            isin = str(item["isin"]).strip().upper()
                            company_name = item.get("name") or company_name
                            break
            except Exception:
                pass

    instrument_key = f"NSE_EQ|{isin}" if isin else ""
    if isin:
        df, status = fetch_historical_candles(instrument_key, symbol, days=400)
    else:
        cache_csv = safe_cache_path(CACHE_DIR, f"{symbol}_ohlcv.csv")
        if cache_csv.exists():
            df = pd.read_csv(cache_csv)
            df["timestamp"] = pd.to_datetime(df["timestamp"])
            df = df.sort_values("timestamp").reset_index(drop=True)
            status = "CACHED"
        else:
            return _unavailable_telemetry(symbol, company_name, None, "ISIN unavailable for market telemetry.")

    if df.empty or len(df) < 15:
        return _unavailable_telemetry(
            symbol, company_name, instrument_key, "Historical market candles unavailable."
        )

    try:
        open_s = df["open"].astype(float)
        high = df["high"].astype(float)
        low = df["low"].astype(float)
        close = df["close"].astype(float)
        volume = df["volume"].astype(float)

        latest_close = float(close.iloc[-1])
        prev_day_close = float(close.iloc[-2]) if len(close) >= 2 else latest_close
        day_change_pct = (
            round(((latest_close - prev_day_close) / prev_day_close) * 100.0, 2)
            if prev_day_close > 0
            else 0.0
        )

        yr_idx = max(0, len(close) - 252)
        base_1y = float(close.iloc[yr_idx])
        return_1y_pct = (
            round(((latest_close - base_1y) / base_1y) * 100.0, 2)
            if base_1y > 0
            else 0.0
        )

        sma_periods = [5, 10, 20, 50, 100, 200]
        ema_periods = [5, 10, 20, 50, 100, 200]
        sma_matrix = {
            f"SMA {p}": round(float(close.rolling(window=p, min_periods=1).mean().iloc[-1]), 2)
            for p in sma_periods
        }
        ema_matrix = {
            f"EMA {p}": round(float(close.ewm(span=p, adjust=False).mean().iloc[-1]), 2)
            for p in ema_periods
        }

        sma_20_s = close.rolling(window=20, min_periods=1).mean()
        sma_50_s = close.rolling(window=50, min_periods=1).mean()
        ema_200_s = close.ewm(span=200, adjust=False).mean()
        std_20_s = close.rolling(window=20, min_periods=2).std().fillna(0.0)
        bb_upper_s = sma_20_s + (2 * std_20_s)
        bb_lower_s = sma_20_s - (2 * std_20_s)

        delta = close.diff()
        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)
        avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
        rs = avg_gain / avg_loss.replace(0, np.nan)
        rsi_series = (100 - (100 / (1 + rs))).fillna(50.0)

        ema_12 = close.ewm(span=12, adjust=False).mean()
        ema_26 = close.ewm(span=26, adjust=False).mean()
        macd_line = ema_12 - ema_26
        signal_line = macd_line.ewm(span=9, adjust=False).mean()
        macd_hist = macd_line - signal_line

        prev_close = close.shift(1)
        tr = pd.concat(
            [high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1
        ).max(axis=1)
        atr_14 = float(tr.rolling(window=14, min_periods=1).mean().iloc[-1])

        h_last, l_last, c_last = float(high.iloc[-1]), float(low.iloc[-1]), latest_close
        pivot = (h_last + l_last + c_last) / 3.0
        pivots = {
            "R3": round(h_last + 2 * (pivot - l_last), 2),
            "R2": round(pivot + (h_last - l_last), 2),
            "R1": round((2 * pivot) - l_last, 2),
            "PIVOT": round(pivot, 2),
            "S1": round((2 * pivot) - h_last, 2),
            "S2": round(pivot - (h_last - l_last), 2),
            "S3": round(l_last - 2 * (h_last - pivot), 2),
        }

        vol_20_avg = float(volume.tail(20).mean())
        latest_vol = float(volume.iloc[-1])
        vol_ratio = round(latest_vol / vol_20_avg, 2) if vol_20_avg > 0 else 1.0

        ema_200_val = float(ema_200_s.iloc[-1])
        high_52w = float(high.tail(252).max())
        low_52w = float(low.tail(252).min())

        chart_df = pd.DataFrame({
            "date": df["timestamp"].dt.strftime("%Y-%m-%d"),
            "open": open_s.round(2),
            "high": high.round(2),
            "low": low.round(2),
            "close": close.round(2),
            "sma_20": sma_20_s.round(2),
            "sma_50": sma_50_s.round(2),
            "ema_200": ema_200_s.round(2),
            "bb_upper": bb_upper_s.round(2),
            "bb_lower": bb_lower_s.round(2),
            "volume": volume.round(0),
        }).tail(220)

        return {
            "symbol": symbol,
            "company_name": company_name,
            "instrument_key": instrument_key,
            "telemetry_available": True,
            "telemetry_status": status,
            "error": None,
            "as_of_date": df["timestamp"].iloc[-1].strftime("%Y-%m-%d"),
            "ltp": round(latest_close, 2),
            "day_change_pct": day_change_pct,
            "return_1y_pct": return_1y_pct,
            "avg_volume_20d": round(vol_20_avg, 0),
            "sma_20": sma_matrix["SMA 20"],
            "sma_50": sma_matrix["SMA 50"],
            "ema_200": round(ema_200_val, 2),
            "bb_upper": round(float(bb_upper_s.iloc[-1]), 2),
            "bb_lower": round(float(bb_lower_s.iloc[-1]), 2),
            "rsi_14": round(float(rsi_series.iloc[-1]), 2),
            "macd": round(float(macd_line.iloc[-1]), 2),
            "macd_signal": round(float(signal_line.iloc[-1]), 2),
            "macd_histogram": round(float(macd_hist.iloc[-1]), 2),
            "atr_14": round(atr_14, 2),
            "volume_vs_20d_avg": vol_ratio,
            "high_52w": round(high_52w, 2),
            "low_52w": round(low_52w, 2),
            "pct_from_52w_high": round(((latest_close - high_52w) / high_52w) * 100, 2) if high_52w > 0 else 0.0,
            "trend_regime": "BULLISH_ABOVE_200EMA" if latest_close >= ema_200_val else "BEARISH_BELOW_200EMA",
            "sma_matrix": sma_matrix,
            "ema_matrix": ema_matrix,
            "pivots": pivots,
            "chart_series": chart_df.to_dict(orient="records"),
        }
    except Exception as e:
        return _unavailable_telemetry(symbol, company_name, instrument_key, f"Technical computation error: {e}")
