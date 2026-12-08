import base64
import re
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image, ImageChops
from config import CACHE_DIR
from core.security import safe_cache_path

LOGO_DIR = CACHE_DIR / "logos"
LOGO_DIR.mkdir(parents=True, exist_ok=True)

ISIN_PATTERN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")

# Instant fallback ISIN map for flagship NIFTY stocks if NSE master CSV is temporarily unreachable
KNOWN_ISINS = {
    "RELIANCE": "INE002A01018",
    "TCS": "INE467B01029",
    "HDFCBANK": "INE040A01034",
    "INFY": "INE009A01021",
    "ICICIBANK": "INE090A01021",
    "ITC": "INE154A01025",
    "SBIN": "INE062A01020",
    "BEL": "INE263A01024",
    "HAL": "INE066F01020",
    "HCLTECH": "INE860A01027",
    "WIPRO": "INE075A01022",
    "TECHM": "INE669C01036",
    "LTIM": "INE214T01019",
    "LT": "INE018A01030",
    "MARUTI": "INE585B01010",
    "M&M": "INE101A01026",
    "BAJAJ-AUTO": "INE917I01010",
    "HINDUNILVR": "INE030A01027",
    "NESTLEIND": "INE239A01024",
    "NTPC": "INE733E01010",
    "ONGC": "INE213A01029",
    "BHEL": "INE257A01026",
    "AXISBANK": "INE238A01034",
    "KOTAKBANK": "INE237A01028",
    "INDUSINDBK": "INE095A01012",
    "BHARTIARTL": "INE397D01024",
}

JSDELIVR_BASE = "https://cdn.jsdelivr.net/gh/MrChartist/global-stock-logos@main"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}


def _resolve_isin(symbol: str, isin: str = None) -> str:
    sym = symbol.upper().strip()
    if isin and ISIN_PATTERN.match(isin.strip().upper()):
        return isin.strip().upper()
    if sym in KNOWN_ISINS:
        return KNOWN_ISINS[sym]
    try:
        from core.data_engine.screener_scraper import verify_nse_symbol
        meta = verify_nse_symbol(sym)
        cand = (meta.get("isin") or "").strip().upper()
        if ISIN_PATTERN.match(cand):
            return cand
    except Exception:
        pass
    return ""


def _is_safe_svg(text: str) -> bool:
    if not text or len(text) > 300_000:
        return False
    low = text.lower()
    if "<svg" not in low:
        return False
    if any(bad in low for bad in ("<script", "javascript:", "onload=", "onerror=")):
        return False
    return True


def _trim_margins(img: Image.Image) -> Image.Image:
    rgba = img.convert("RGBA")
    alpha_bbox = rgba.getbbox()
    if alpha_bbox:
        rgba = rgba.crop(alpha_bbox)
    white_bg = Image.new("RGB", rgba.size, (255, 255, 255))
    white_bg.paste(rgba, mask=rgba.split()[3])
    diff = ImageChops.difference(white_bg, Image.new("RGB", rgba.size, (255, 255, 255)))
    diff = diff.convert("L").point(lambda p: 255 if p > 12 else 0)
    content_bbox = diff.getbbox()
    if content_bbox:
        rgba = rgba.crop(content_bbox)
    return rgba


def _save_normalized_png(raw_bytes: bytes, out_path: Path, min_px: int = 60) -> bool:
    """Saves a crisp 256x256 white-backed PNG; rejects blurry low-res icons (< min_px)."""
    try:
        img = Image.open(BytesIO(raw_bytes))
        if img.width < min_px or img.height < min_px:
            return False
        trimmed = _trim_margins(img)
        w, h = trimmed.size
        if w < 16 or h < 16:
            return False

        canvas_size = 256
        max_inner = 216
        scale = min(max_inner / float(w), max_inner / float(h), 2.0)
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))
        resized = trimmed.resize((new_w, new_h), Image.Resampling.LANCZOS)

        canvas = Image.new("RGBA", (canvas_size, canvas_size), (255, 255, 255, 255))
        offset = ((canvas_size - new_w) // 2, (canvas_size - new_h) // 2)
        canvas.paste(resized, offset, resized)
        canvas.convert("RGB").save(out_path, format="PNG", optimize=True)
        return True
    except Exception:
        return False


def _collect_asset_urls(obj, found=None):
    """Recursively collects .svg and .png URLs/paths from the jsDelivr company metadata JSON."""
    if found is None:
        found = []
    if isinstance(obj, dict):
        for v in obj.values():
            _collect_asset_urls(v, found)
    elif isinstance(obj, list):
        for v in obj:
            _collect_asset_urls(v, found)
    elif isinstance(obj, str):
        s = obj.strip()
        if s.lower().endswith((".svg", ".png")):
            if s.startswith(("http://", "https://")):
                found.append(s)
            elif "/" in s:
                found.append(f"{JSDELIVR_BASE}/{s.lstrip('/')}")
    return found


def _fetch_from_jsdelivr(symbol: str, svg_path: Path, png_path: Path) -> tuple:
    """Fetches official HD SVG & PNG from MrChartist/global-stock-logos on jsDelivr CDN."""
    got_svg, got_png = False, False
    svg_urls, png_urls = [], []

    try:
        meta_url = f"{JSDELIVR_BASE}/api/v1/companies/in/{symbol}.json"
        r = requests.get(meta_url, headers=HEADERS, timeout=6)
        if r.status_code == 200:
            urls = _collect_asset_urls(r.json())
            # Prefer full/HD or square SVG & larger PNGs (256/512)
            for u in urls:
                if u.lower().endswith(".svg") and u not in svg_urls:
                    svg_urls.append(u)
                elif u.lower().endswith(".png") and u not in png_urls:
                    png_urls.append(u)
            png_urls.sort(key=lambda u: ("512" in u or "256" in u or "hd" in u.lower()), reverse=True)
            svg_urls.sort(key=lambda u: ("logos-hd" not in u.lower()), reverse=True)
    except Exception:
        pass

    # Direct CDN path fallbacks in case JSON structure omits paths
    for u in (
        f"{JSDELIVR_BASE}/logos/in/{symbol}.svg",
        f"{JSDELIVR_BASE}/logos/IN/{symbol}.svg",
    ):
        if u not in svg_urls:
            svg_urls.append(u)

    for u in svg_urls:
        try:
            r = requests.get(u, headers=HEADERS, timeout=6)
            if r.status_code == 200 and _is_safe_svg(r.text):
                svg_path.write_text(r.text, encoding="utf-8")
                got_svg = True
                break
        except Exception:
            continue

    for u in png_urls:
        try:
            r = requests.get(u, headers=HEADERS, timeout=6)
            if r.status_code == 200 and r.content and _save_normalized_png(r.content, png_path, min_px=64):
                got_png = True
                break
        except Exception:
            continue

    return got_svg, got_png


def _fetch_from_shareperks(isin: str, svg_path: Path) -> bool:
    """Fetches vector SVG from Indian Listed Company Logos API (3,156 NSE/BSE companies)."""
    if not isin:
        return False
    for scheme in ("https", "http"):
        try:
            url = f"{scheme}://company-logo.shareperks.in/logo/{isin}/icon.svg"
            r = requests.get(url, headers=HEADERS, timeout=6)
            if r.status_code == 200 and "X-Logo-Fallback" not in r.headers and _is_safe_svg(r.text):
                svg_path.write_text(r.text, encoding="utf-8")
                return True
        except Exception:
            continue
    return False


def _fetch_from_groww(symbol: str, isin: str, png_path: Path) -> bool:
    """Fetches crisp PNG logo from Groww stock-assets CDN (never falls back to website favicons)."""
    candidates = []
    if isin:
        candidates.append(f"https://assets-netstorage.groww.in/stock-assets/logos/{isin}.png")
        candidates.append(f"https://assets-netstorage.groww.in/stock-assets/logos2/{isin}.png")
    candidates.append(f"https://assets-netstorage.groww.in/stock-assets/logos2/{symbol}.png")

    for url in candidates:
        try:
            r = requests.get(url, headers=HEADERS, timeout=6)
            if r.status_code == 200 and r.content and _save_normalized_png(r.content, png_path, min_px=48):
                return True
        except Exception:
            continue
    return False


def fetch_company_logo(symbol: str, website_url: str = None, isin: str = None) -> str:
    """
    Fetches & caches crisp equity logos from curated Indian stock CDNs only (zero blurry favicons).
    Returns path for PDF embedding (PNG preferred, SVG fallback), or None if unavailable.
    """
    sym = symbol.upper().strip()
    png_path = safe_cache_path(LOGO_DIR, f"{sym}.png")
    svg_path = safe_cache_path(LOGO_DIR, f"{sym}.svg")

    has_png = png_path.exists() and png_path.stat().st_size > 300
    has_svg = svg_path.exists() and svg_path.stat().st_size > 150

    if not has_png or not has_svg:
        resolved_isin = _resolve_isin(sym, isin)

        # Tier 1: MrChartist/global-stock-logos (jsDelivr official HD SVG + PNG)
        if not has_svg or not has_png:
            j_svg, j_png = _fetch_from_jsdelivr(sym, svg_path, png_path)
            has_svg = has_svg or j_svg
            has_png = has_png or j_png

        # Tier 2: Shareperks ISIN Vector SVG (3,156 NSE/BSE listed companies)
        if not has_svg and resolved_isin:
            has_svg = _fetch_from_shareperks(resolved_isin, svg_path)

        # Tier 3: Groww Stock Assets High-Res PNG (for PDF header & raster fallback)
        if not has_png:
            has_png = _fetch_from_groww(sym, resolved_isin, png_path)

    if has_png:
        return str(png_path)
    if has_svg:
        return str(svg_path)
    return None


def get_cached_logo_path(symbol: str):
    sym = symbol.upper().strip()
    png_p = safe_cache_path(LOGO_DIR, f"{sym}.png")
    if png_p.exists() and png_p.stat().st_size > 300:
        return png_p
    svg_p = safe_cache_path(LOGO_DIR, f"{sym}.svg")
    if svg_p.exists() and svg_p.stat().st_size > 150:
        return svg_p
    return None


def get_logo_data_uri(symbol: str):
    """Returns vector SVG data URI first for razor-sharp Web UI, falling back to high-res PNG."""
    sym = symbol.upper().strip()
    svg_p = safe_cache_path(LOGO_DIR, f"{sym}.svg")
    if svg_p.exists() and svg_p.stat().st_size > 150:
        try:
            return f"data:image/svg+xml;base64,{base64.b64encode(svg_p.read_bytes()).decode()}"
        except Exception:
            pass
    png_p = safe_cache_path(LOGO_DIR, f"{sym}.png")
    if png_p.exists() and png_p.stat().st_size > 300:
        try:
            return f"data:image/png;base64,{base64.b64encode(png_p.read_bytes()).decode()}"
        except Exception:
            pass
    return None
