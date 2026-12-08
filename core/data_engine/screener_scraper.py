from core.security import safe_cache_path
import time
import re
import json
import requests
import pandas as pd
from bs4 import BeautifulSoup
from io import StringIO
from config import CACHE_DIR


def verify_nse_symbol(symbol: str) -> dict:
    """Resolves NSE company name and ISIN with 24h local cache; never crashes."""
    symbol = symbol.upper().strip()
    master_cache = CACHE_DIR / "nse_equity_master.csv"
    df = pd.DataFrame()

    if master_cache.exists() and (time.time() - master_cache.stat().st_mtime) < 86400:
        try:
            df = pd.read_csv(master_cache)
        except Exception:
            df = pd.DataFrame()

    if df.empty:
        try:
            nse_csv_url = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            }
            resp = requests.get(nse_csv_url, headers=headers, timeout=10)
            resp.raise_for_status()
            master_cache.write_text(resp.text, encoding="utf-8")
            df = pd.read_csv(StringIO(resp.text))
        except Exception:
            if master_cache.exists():
                try:
                    df = pd.read_csv(master_cache)
                except Exception:
                    df = pd.DataFrame()

    if not df.empty:
        df.columns = [c.strip() for c in df.columns]
        if "SYMBOL" in df.columns:
            match = df[df["SYMBOL"].astype(str).str.upper() == symbol]
            if not match.empty:
                row = match.iloc[0]
                return {
                    "symbol": str(row.get("SYMBOL", symbol)),
                    "name": str(row.get("NAME OF COMPANY", symbol)),
                    "isin": str(row.get("ISIN NUMBER", "")) or None,
                    "series": str(row.get("SERIES", "EQ")),
                }

    return {"symbol": symbol, "name": symbol, "isin": None, "series": "EQ"}


def get_adjusted_headers() -> dict:
    return {
        "Host": "www.screener.in",
        "User-Agent": "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:85.0) Gecko/20100101 Firefox/85.0",
        "Accept": "*/*",
        "Accept-Language": "en-US,en;q=0.5",
        "X-Requested-With": "XMLHttpRequest",
        "DNT": "1",
        "Connection": "keep-alive",
    }


def _clean_numeric(val):
    if pd.isna(val):
        return None
    s = re.sub(r"[^\d.\-]", "", str(val))
    try:
        return float(s) if s not in ("", "-", ".") else None
    except ValueError:
        return None


def _parse_section_table(soup: BeautifulSoup, section_id: str) -> pd.DataFrame:
    try:
        section = soup.find("section", id=section_id)
        if not section:
            return pd.DataFrame()
        table = section.find("table", class_="data-table")
        if not table:
            return pd.DataFrame()

        df = pd.read_html(StringIO(str(table)), flavor="lxml")[0]
        first_col = df.columns[0]
        df[first_col] = df[first_col].astype(str).str.replace(r"\+", "", regex=True).str.strip()
        df = df.set_index(first_col)

        for col in df.columns:
            df[col] = df[col].apply(lambda x: _clean_numeric(x) if _clean_numeric(x) is not None else 0.0)
        return df
    except Exception:
        return pd.DataFrame()


def _parse_cagr_tables(soup: BeautifulSoup) -> dict:
    """Extracts 10Y, 5Y, 3Y, TTM Sales and Profit Compounded Growth tables."""
    cagr = {"sales_growth": {}, "profit_growth": {}}
    try:
        for table in soup.find_all("table", class_="ranges-table"):
            th = table.find("th")
            if not th:
                continue
            header = th.get_text(strip=True).lower()
            target = None
            if "sales growth" in header:
                target = "sales_growth"
            elif "profit growth" in header:
                target = "profit_growth"

            if target:
                for tr in table.find_all("tr"):
                    tds = tr.find_all("td")
                    if len(tds) == 2:
                        period = tds[0].get_text(strip=True).replace(":", "").strip()
                        val = _clean_numeric(tds[1].get_text(strip=True))
                        if val is not None:
                            cagr[target][period] = val
    except Exception:
        pass
    return cagr


def fetch_valuation_chart_api(company_id: str, cookies: dict, consolidated: bool = True) -> dict:
    cons_flag = "true" if consolidated else "false"
    pb_url = (
        f"https://www.screener.in/api/company/{company_id}/chart/"
        f"?q=Price+to+book+value-Median+PBV-Book+value&days=1825&consolidated={cons_flag}"
    )
    pe_url = (
        f"https://www.screener.in/api/company/{company_id}/chart/"
        f"?q=Price+to+Earning-Median+PE-EPS&days=1825&consolidated={cons_flag}"
    )
    valuation_summary = {}
    headers = get_adjusted_headers()

    for url in (pb_url, pe_url):
        try:
            r = requests.get(url, timeout=15, headers=headers, cookies=cookies)
            if r.status_code == 200:
                for ds in r.json().get("datasets", []):
                    metric_name = ds.get("label", ds.get("metric", "Unknown"))
                    values = ds.get("values", [])
                    if values:
                        valuation_summary[metric_name] = values[-1][1]
        except Exception:
            pass
    return valuation_summary


def _empty_fallback(symbol: str, nse_meta: dict, reason: str) -> dict:
    return {
        "symbol": symbol,
        "available": False,
        "data_status": "DATA_UNAVAILABLE",
        "error": reason,
        "nse_meta": nse_meta,
        "company_id": None,
        "top_ratios": {},
        "cagr_tables": {"sales_growth": {}, "profit_growth": {}},
        "historical_valuation_api": {},
        "profit_loss": {},
        "balance_sheet": {},
        "cash_flow": {},
        "shareholding": {},
        "statutory_context": {"available": False, "screener_pros": [], "screener_cons": [], "recent_statutory_filings": []},
        "raw_dfs": {
            "pnl": pd.DataFrame(),
            "bs": pd.DataFrame(),
            "cf": pd.DataFrame(),
            "sh": pd.DataFrame(),
        },
    }


def fetch_screener_fundamentals(symbol: str) -> dict:
    """Scrapes fundamentals with automatic cache failover. Never raises unhandled exceptions."""
    symbol = symbol.upper().strip()
    nse_meta = verify_nse_symbol(symbol)
    cache_file = safe_cache_path(CACHE_DIR, f"{symbol}_fundamentals.json")

    try:
        url = f"https://www.screener.in/company/{symbol}/consolidated/"
        is_consolidated = True
        resp = requests.get(url, headers=get_adjusted_headers(), timeout=15)
        if resp.status_code == 404:
            raise ValueError(f"Ticker '{symbol}' was not found on fundamental data source.")
        resp.raise_for_status()
        cookies = resp.cookies.get_dict()
        soup = BeautifulSoup(resp.text, "lxml")

        pnl_df = _parse_section_table(soup, "profit-loss")
        if pnl_df.empty:
            url = f"https://www.screener.in/company/{symbol}/"
            is_consolidated = False
            resp = requests.get(url, headers=get_adjusted_headers(), timeout=15)
            resp.raise_for_status()
            cookies = resp.cookies.get_dict()
            soup = BeautifulSoup(resp.text, "lxml")
            pnl_df = _parse_section_table(soup, "profit-loss")

        company_id = None
        company_info_div = soup.find("div", id="company-info")
        if company_info_div and company_info_div.get("data-company-id"):
            company_id = company_info_div.get("data-company-id")
        if not company_id:
            match_id = re.search(r'data-company-id="(\d+)"', resp.text)
            if match_id:
                company_id = match_id.group(1)

        # Fallback company name from H1 if NSE CSV lacked it
        if nse_meta.get("name") == symbol:
            h1 = soup.find("h1")
            if h1 and h1.get_text(strip=True):
                nse_meta["name"] = h1.get_text(strip=True)

        # Extract official corporate website URL for dynamic company logo fetching
        website_url = None
        links_div = soup.find("div", class_="company-links")
        if links_div:
            for a_tag in links_div.find_all("a", href=True):
                href = a_tag["href"].strip()
                if href.startswith("http") and not any(
                    ex in href.lower() for ex in ("bseindia.com", "nseindia.com", "screener.in")
                ):
                    website_url = href
                    break
        if website_url:
            nse_meta["website"] = website_url

        top_ratios = {}
        ratios_ul = soup.find("ul", id="top-ratios")
        if ratios_ul:
            for li in ratios_ul.find_all("li"):
                name_el = li.find("span", class_="name")
                val_el = li.find("span", class_="number")
                if name_el and val_el:
                    val = _clean_numeric(val_el.get_text(strip=True))
                    if val is not None:
                        top_ratios[name_el.get_text(strip=True)] = val

        cagr_tables = _parse_cagr_tables(soup)
        historical_valuation = (
            fetch_valuation_chart_api(company_id, cookies, is_consolidated) if company_id else {}
        )

        pros, cons, filings_list = [], [], []
        pros_div = soup.find("div", class_="pros")
        if pros_div:
            pros = [li.get_text(strip=True) for li in pros_div.find_all("li")]
        cons_div = soup.find("div", class_="cons")
        if cons_div:
            cons = [li.get_text(strip=True) for li in cons_div.find_all("li")]
        docs_section = soup.find("section", id="documents")
        if docs_section:
            for a_tag in docs_section.find_all("a", href=True):
                text = " ".join(a_tag.get_text(strip=True).split())
                href = a_tag["href"]
                if text and len(text) > 8 and not text.lower().startswith("all "):
                    filings_list.append(f"{text} ({href})")
        statutory_bundle = {
            "available": True,
            "screener_pros": pros,
            "screener_cons": cons,
            "recent_statutory_filings": filings_list[:15],
        }

        bs_df = _parse_section_table(soup, "balance-sheet")
        cf_df = _parse_section_table(soup, "cash-flow")
        sh_df = _parse_section_table(soup, "shareholding")

        if pnl_df.empty and not top_ratios:
            raise ValueError(f"No financial tables returned for {symbol}.")

        payload = {
            "symbol": symbol,
            "available": True,
            "data_status": "LIVE",
            "error": None,
            "nse_meta": nse_meta,
            "company_id": company_id,
            "top_ratios": top_ratios,
            "cagr_tables": cagr_tables,
            "historical_valuation_api": historical_valuation,
            "profit_loss_full": pnl_df.to_dict() if not pnl_df.empty else {},
            "balance_sheet_full": bs_df.to_dict() if not bs_df.empty else {},
            "cash_flow_full": cf_df.to_dict() if not cf_df.empty else {},
            "shareholding_full": sh_df.to_dict() if not sh_df.empty else {},
            "profit_loss": pnl_df.iloc[:, -5:].to_dict() if not pnl_df.empty else {},
            "balance_sheet": bs_df.iloc[:, -5:].to_dict() if not bs_df.empty else {},
            "cash_flow": cf_df.iloc[:, -5:].to_dict() if not cf_df.empty else {},
            "shareholding": sh_df.iloc[:, -4:].to_dict() if not sh_df.empty else {},
            "statutory_context": statutory_bundle,
        }
        try:
            cache_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except Exception:
            pass

        payload["raw_dfs"] = {"pnl": pnl_df, "bs": bs_df, "cf": cf_df, "sh": sh_df}
        return payload

    except Exception as e:
        # Failover to local cache if available
        if cache_file.exists():
            try:
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                cached["data_status"] = "CACHED"
                cached["raw_dfs"] = {
                    "pnl": pd.DataFrame(cached.get("profit_loss_full", {})),
                    "bs": pd.DataFrame(cached.get("balance_sheet_full", {})),
                    "cf": pd.DataFrame(cached.get("cash_flow_full", {})),
                    "sh": pd.DataFrame(cached.get("shareholding_full", {})),
                }
                return cached
            except Exception:
                pass
        return _empty_fallback(symbol, nse_meta, str(e))
