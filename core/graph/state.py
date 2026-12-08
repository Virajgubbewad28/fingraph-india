from typing import TypedDict, List, Dict, Any

class ResearchState(TypedDict):
    ticker: str
    company_name: str
    market_data: Dict[str, Any]         # Upstox LTP, 200 EMA, 50 SMA, RSI, MACD, ATR
    financial_tables: Dict[str, Any]    # Screener 5-Yr P&L, Balance Sheet, Cash Flow, Shareholding
    computed_metrics: Dict[str, Any]    # Piotroski F-Score, CFO/PAT, D/E, 5-Yr Median PE discount
    statutory_context: Dict[str, Any]   # Filings, Credit Ratings, Pros/Cons, PDF Concall text
    bull_thesis: str                    # Bullish Researcher structured argument
    bear_thesis: str                    # Bearish / Forensic Researcher structured argument
    final_memo: str                     # Arbiter / Fund Manager synthesized investment memo
    audit_passed: bool                  # Deterministic Regex Verification Gate status
    audit_discrepancies: List[str]      # Numerical discrepancies or missing citations
    revision_count: int                 # Tracks reflection loops
