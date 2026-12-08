import json
import re
from typing import Dict, List

import time
from config import CACHE_DIR
from core.db import db_get_watchlist, db_save_watchlist, is_db_enabled
from core.security import sanitize_ticker

WATCHLIST_FILE = CACHE_DIR / "watchlist.json"
DEFAULT_WATCHLIST = ["TCS", "INFY", "HDFCBANK", "BEL"]
_WL_MEM_CACHE: Dict[str, tuple] = {}
_WL_MEM_TTL = 60.0


def _clean_user_key(user_key: str) -> str:
    raw = (user_key or "guest").strip().lower()
    cleaned = re.sub(r"[^a-z0-9_.@-]", "_", raw)
    return cleaned[:80] or "guest"


def _load_store() -> Dict[str, List[str]]:
    if not WATCHLIST_FILE.exists():
        return {}
    try:
        data = json.loads(WATCHLIST_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {str(k): list(v) for k, v in data.items() if isinstance(v, list)}
    except Exception:
        pass
    return {}


def _save_store(store: Dict[str, List[str]]) -> None:
    WATCHLIST_FILE.parent.mkdir(parents=True, exist_ok=True)
    WATCHLIST_FILE.write_text(json.dumps(store, indent=2), encoding="utf-8")


def _persist_user_watchlist(key: str, items: List[str]) -> None:
    _WL_MEM_CACHE[key] = (time.time(), list(items))
    if is_db_enabled():
        db_save_watchlist(key, items)
    store = _load_store()
    store[key] = list(items)
    _save_store(store)


def get_watchlist(user_key: str = "guest") -> List[str]:
    key = _clean_user_key(user_key)
    cached = _WL_MEM_CACHE.get(key)
    if cached and (time.time() - cached[0]) < _WL_MEM_TTL:
        return list(cached[1])

    if is_db_enabled():
        db_items = db_get_watchlist(key)
        if db_items is not None:
            if not db_items:
                db_items = list(DEFAULT_WATCHLIST)
                db_save_watchlist(key, db_items)
            _WL_MEM_CACHE[key] = (time.time(), list(db_items))
            return list(db_items)

    store = _load_store()
    if key not in store:
        store[key] = list(DEFAULT_WATCHLIST)
        _save_store(store)
    _WL_MEM_CACHE[key] = (time.time(), list(store[key]))
    return list(store[key])


def is_in_watchlist(symbol: str, user_key: str = "guest") -> bool:
    clean = sanitize_ticker(symbol)
    return bool(clean and clean in get_watchlist(user_key))


def add_to_watchlist(symbol: str, user_key: str = "guest") -> bool:
    clean = sanitize_ticker(symbol)
    if not clean:
        return False
    key = _clean_user_key(user_key)
    items = get_watchlist(key)
    if clean not in items:
        items.insert(0, clean)
        _persist_user_watchlist(key, items[:20])
        return True
    return False


def remove_from_watchlist(symbol: str, user_key: str = "guest") -> bool:
    clean = sanitize_ticker(symbol)
    if not clean:
        return False
    key = _clean_user_key(user_key)
    items = get_watchlist(key)
    if clean in items:
        _persist_user_watchlist(key, [s for s in items if s != clean])
        return True
    return False


def toggle_watchlist(symbol: str, user_key: str = "guest") -> bool:
    if is_in_watchlist(symbol, user_key):
        remove_from_watchlist(symbol, user_key)
        return False
    add_to_watchlist(symbol, user_key)
    return True


def _extract_ratio(top_ratios: dict, *keys):
    if not isinstance(top_ratios, dict):
        return None
    for k in keys:
        if top_ratios.get(k) is not None:
            return top_ratios[k]
    return None


def get_watchlist_snapshots(symbols: List[str], recent_cov: List[dict]) -> List[dict]:
    cov_map = {str(item.get("symbol", "")).upper(): item for item in (recent_cov or [])}
    out = []
    for sym in symbols:
        s = sym.upper().strip()
        if s in cov_map:
            item = dict(cov_map[s])
            item.setdefault("symbol", s)
            out.append(item)
            continue

        snap = {"symbol": s, "name": s, "ltp": None, "day_change_pct": None, "pe": None, "roce": None}
        fund_file = CACHE_DIR / f"{s}_fundamentals.json"
        if fund_file.exists():
            try:
                fdata = json.loads(fund_file.read_text(encoding="utf-8"))
                snap["name"] = fdata.get("company_name") or s
                top_r = fdata.get("top_ratios") or {}
                snap["ltp"] = _extract_ratio(top_r, "Current Price", "Price")
                snap["pe"] = _extract_ratio(top_r, "Stock P/E", "P/E")
                snap["roce"] = _extract_ratio(top_r, "ROCE")
            except Exception:
                pass
        out.append(snap)
    return out
