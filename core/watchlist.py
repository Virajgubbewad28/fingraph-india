import json
import re
from typing import Dict, List

from config import CACHE_DIR
from core.security import sanitize_ticker

WATCHLIST_FILE = CACHE_DIR / "watchlist.json"
DEFAULT_WATCHLIST = ["TCS", "INFY", "HDFCBANK", "BEL"]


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


def get_watchlist(user_key: str = "guest") -> List[str]:
    key = _clean_user_key(user_key)
    store = _load_store()
    if key not in store:
        store[key] = list(DEFAULT_WATCHLIST)
        _save_store(store)
    return store[key]


def is_in_watchlist(symbol: str, user_key: str = "guest") -> bool:
    clean = sanitize_ticker(symbol)
    return bool(clean and clean in get_watchlist(user_key))


def add_to_watchlist(symbol: str, user_key: str = "guest") -> bool:
    clean = sanitize_ticker(symbol)
    if not clean:
        return False
    key = _clean_user_key(user_key)
    store = _load_store()
    items = store.get(key, list(DEFAULT_WATCHLIST))
    if clean not in items:
        items.insert(0, clean)
        store[key] = items[:20]
        _save_store(store)
        return True
    return False


def remove_from_watchlist(symbol: str, user_key: str = "guest") -> bool:
    clean = sanitize_ticker(symbol)
    if not clean:
        return False
    key = _clean_user_key(user_key)
    store = _load_store()
    items = store.get(key, list(DEFAULT_WATCHLIST))
    if clean in items:
        store[key] = [s for s in items if s != clean]
        _save_store(store)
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
