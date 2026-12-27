"""Learn-this links: which free Master Investor lesson explains the numbers on a page or behind a command.
Every id below was opened on 26 Dec 2026 and exists (an unknown id answers 404 there). Links open in a new tab."""

BASE = "https://masterinvestor.yourupskill.com/lessons/"
TITLES = {
    "technical-analysis": "Technical analysis, honestly", "risk-metrics": "Measuring risk", "backtesting": "Backtesting without fooling yourself",
    "backtest-overfitting": "Multiple testing and backtest overfitting", "earnings-calls": "Reading earnings releases and calls",
    "annual-report": "Reading an annual report", "rebalancing-and-taxes": "Rebalancing, costs and taxes", "research-workflow": "A research workflow",
    "where-to-get-data": "Where to get investing data", "data-pitfalls": "Data pitfalls that ruin research", "how-a-trade-happens": "How a trade happens",
    "compounding": "Compounding and the time value of money", "risk-and-return": "Risk, return and diversification",
    "rates-and-central-banks": "Interest rates and central banks", "behaviour": "Your brain on markets", "trading-process": "Plan, journal, review",
    "yield-curve": "Reading the yield curve", "crypto-risks": "Crypto assets: how they work and the risks", "alternatives": "Beyond stocks and bonds",
    "asset-allocation": "Asset allocation",
}
PAGES = {"markets": "asset-allocation", "chart": "technical-analysis", "news": "behaviour", "backtest": "backtesting", "risk": "risk-metrics",
         "holdings": "compounding", "watch": "research-workflow", "club": "research-workflow", "paper": "trading-process", "earnings": "earnings-calls",
         "find": "where-to-get-data", "help": "where-to-get-data", "layout": "risk-and-return", "drill": "where-to-get-data"}
SECTIONS = {"rates": "yield-curve", "crypto": "crypto-risks", "cmdty": "alternatives", "fx": "rates-and-central-banks"}
# the command list on the Help page and the trainer
COMMANDS = {"NVDA": "technical-analysis", "NVDA N": "behaviour", "NVDA BT": "backtesting", "AAPL VS MSFT": "compounding", "NVDA NOTE": "research-workflow",
            "NVDA FIL": "annual-report", "MAP": "risk-and-return", "HOLD": "compounding", "WEI": "asset-allocation", "FX": "rates-and-central-banks",
            "CMDTY": "alternatives", "RATES": "yield-curve", "CRYPTO": "crypto-risks", "PORT": "risk-metrics", "SPY BT": "backtesting", "PAPER": "trading-process",
            "EARN": "earnings-calls", "CLUB": "research-workflow", "FIND costco": "where-to-get-data"}


def link(lesson):
    return BASE + lesson


def for_page(page, args=()):
    """(address, title) of the lesson behind a page, or None (front page, sign-in, account pages)."""
    lesson = SECTIONS.get(args[0]) if page == "markets" and args else None
    lesson = lesson or PAGES.get(page)
    return (link(lesson), TITLES[lesson]) if lesson else None


def for_command(command):
    lesson = COMMANDS.get(command)
    return (link(lesson), TITLES[lesson]) if lesson else None
