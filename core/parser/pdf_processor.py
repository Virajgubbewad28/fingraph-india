import requests
from bs4 import BeautifulSoup
from core.data_engine.screener_scraper import get_adjusted_headers


def fetch_statutory_and_concall_context(symbol: str) -> dict:
    """Fetches statutory pros, cons, and corporate disclosure links; never crashes."""
    symbol = symbol.upper().strip()
    try:
        url = f"https://www.screener.in/company/{symbol}/consolidated/"
        resp = requests.get(url, headers=get_adjusted_headers(), timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")

        pros, cons = [], []
        pros_div = soup.find("div", class_="pros")
        if pros_div:
            pros = [li.get_text(strip=True) for li in pros_div.find_all("li")]

        cons_div = soup.find("div", class_="cons")
        if cons_div:
            cons = [li.get_text(strip=True) for li in cons_div.find_all("li")]

        filings_list = []
        docs_section = soup.find("section", id="documents")
        if docs_section:
            for a_tag in docs_section.find_all("a", href=True):
                text = " ".join(a_tag.get_text(strip=True).split())
                href = a_tag["href"]
                if text and len(text) > 8 and not text.lower().startswith("all "):
                    filings_list.append(f"{text} ({href})")

        return {
            "available": True,
            "screener_pros": pros,
            "screener_cons": cons,
            "recent_statutory_filings": filings_list[:15],
        }
    except Exception:
        return {
            "available": False,
            "screener_pros": [],
            "screener_cons": [],
            "recent_statutory_filings": [],
        }
