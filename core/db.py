import json
import math
from typing import Any, Dict, List, Optional

from config import get_secret

_INIT_DONE = False


def is_db_enabled() -> bool:
    url = get_secret("DATABASE_URL")
    return bool(url and url.startswith(("postgres://", "postgresql://")))


def _sanitize_json(obj: Any) -> Any:
    """Recursively converts NaN/Inf and numpy scalars so Postgres JSONB never rejects payloads."""
    if obj is None or isinstance(obj, (bool, int, str)):
        return obj
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {str(k): _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(v) for v in obj]
    if hasattr(obj, "item"):
        try:
            return _sanitize_json(obj.item())
        except Exception:
            pass
    return str(obj)


def _connect():
    import psycopg2

    url = get_secret("DATABASE_URL")
    if not url:
        return None
    if "sslmode=" not in url:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}sslmode=require"
    return psycopg2.connect(url, connect_timeout=5)


def init_db() -> bool:
    global _INIT_DONE
    if _INIT_DONE:
        return True
    if not is_db_enabled():
        return False
    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS user_watchlists (
                        user_key TEXT PRIMARY KEY,
                        symbols JSONB NOT NULL,
                        updated_at TIMESTAMPTZ DEFAULT NOW()
                    );
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS equity_reports_cache (
                        ticker TEXT PRIMARY KEY,
                        report_json JSONB NOT NULL,
                        as_of_date TEXT,
                        updated_at TIMESTAMPTZ DEFAULT NOW()
                    );
                    """
                )
            conn.commit()
        _INIT_DONE = True
        return True
    except Exception:
        return False


def db_get_watchlist(user_key: str) -> Optional[List[str]]:
    if not init_db():
        return None
    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT symbols FROM user_watchlists WHERE user_key = %s",
                    (user_key,),
                )
                row = cur.fetchone()
                if row and isinstance(row[0], list):
                    return [str(s) for s in row[0]]
                return []
    except Exception:
        return None


def db_save_watchlist(user_key: str, symbols: List[str]) -> bool:
    if not init_db():
        return False
    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO user_watchlists (user_key, symbols, updated_at)
                    VALUES (%s, %s::jsonb, NOW())
                    ON CONFLICT (user_key)
                    DO UPDATE SET symbols = EXCLUDED.symbols, updated_at = NOW();
                    """,
                    (user_key, json.dumps(_sanitize_json(symbols), allow_nan=False)),
                )
            conn.commit()
        return True
    except Exception:
        return False


def db_get_report(ticker: str, max_age_hours: float = 4.0) -> Optional[Dict[str, Any]]:
    if not init_db():
        return None
    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT report_json, EXTRACT(EPOCH FROM (NOW() - updated_at)) / 3600.0
                    FROM equity_reports_cache
                    WHERE ticker = %s
                    """,
                    (ticker.upper().strip(),),
                )
                row = cur.fetchone()
                if row and row[0] and (row[1] is None or float(row[1]) <= max_age_hours):
                    data = row[0] if isinstance(row[0], dict) else json.loads(row[0])
                    m_ok = (data.get("market_data") or {}).get("telemetry_available")
                    c_ok = (data.get("computed_metrics") or {}).get("fundamentals_available")
                    if m_ok and c_ok:
                        return data
    except Exception:
        return None
    return None


def db_save_report(ticker: str, final_state: Dict[str, Any]) -> bool:
    if not init_db() or not isinstance(final_state, dict):
        return False
    m = final_state.get("market_data") or {}
    c = final_state.get("computed_metrics") or {}
    if not (m.get("telemetry_available") and c.get("fundamentals_available")):
        return False
    try:
        payload = json.dumps(_sanitize_json(final_state), allow_nan=False)
        as_of = str(m.get("as_of_date", ""))
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO equity_reports_cache (ticker, report_json, as_of_date, updated_at)
                    VALUES (%s, %s::jsonb, %s, NOW())
                    ON CONFLICT (ticker)
                    DO UPDATE SET
                        report_json = EXCLUDED.report_json,
                        as_of_date = EXCLUDED.as_of_date,
                        updated_at = NOW();
                    """,
                    (ticker.upper().strip(), payload, as_of),
                )
            conn.commit()
        return True
    except Exception:
        return False
