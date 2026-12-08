import re
import time
from pathlib import Path
from urllib.parse import urlparse

# Official NSE equity tickers contain only uppercase letters, digits, hyphens (BAJAJ-AUTO), or ampersands (M&M)
TICKER_PATTERN = re.compile(r"^[A-Z0-9&-]{1,20}$")


def sanitize_ticker(raw_ticker: str) -> str:
    """
    Validates and normalizes an NSE ticker symbol.
    Blocks path traversal (../), script tags, SQL/shell characters, and oversized strings.
    Raises ValueError if invalid.
    """
    if not isinstance(raw_ticker, str):
        raise ValueError("Invalid ticker format.")
    cleaned = raw_ticker.upper().strip()
    if not cleaned or not TICKER_PATTERN.match(cleaned):
        raise ValueError(
            "Invalid NSE symbol. Use 1-20 characters containing only letters, numbers, '-' or '&' (e.g., TCS, M&M, BAJAJ-AUTO)."
        )
    return cleaned


def safe_cache_path(base_dir: Path, filename: str) -> Path:
    """Guarantees resolved cache file stays strictly inside base_dir (blocks path traversal)."""
    base_resolved = base_dir.resolve()
    target = (base_resolved / Path(filename).name).resolve()
    if not target.is_relative_to(base_resolved):
        raise ValueError("Blocked unsafe file path outside cache directory.")
    return target


def sanitize_external_url(raw_href: str, default_host: str = "https://www.screener.in") -> str:
    """Allows ONLY http:// or https:// URLs; blocks javascript:, data:, vbscript:, and file: URIs."""
    if not raw_href or not isinstance(raw_href, str):
        return ""
    href = raw_href.strip()
    if href.startswith("/"):
        href = f"{default_host}{href}"
    parsed = urlparse(href)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return ""
    return href


def check_rate_limit(timestamps: list, min_interval_sec: float = 4.0, max_per_hour: int = 40) -> tuple:
    """
    Sliding-window per-session rate limiter to prevent scraping abuse and CPU exhaustion.
    Returns (allowed: bool, message: str, updated_timestamps: list).
    """
    now = time.time()
    recent = [ts for ts in (timestamps or []) if (now - ts) < 3600.0]
    if recent and (now - recent[-1]) < min_interval_sec:
        wait = round(min_interval_sec - (now - recent[-1]), 1)
        return False, f"Please wait {wait}s before running another equity analysis.", recent
    if len(recent) >= max_per_hour:
        return False, "Hourly analysis limit reached for this session. Please try again shortly.", recent
    recent.append(now)
    return True, "", recent
