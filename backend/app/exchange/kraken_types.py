PAIR_MAP = {
    "BTC/USD": "XXBTZUSD",
    "ETH/USD": "XETHZUSD",
    "SOL/USD": "SOLUSD",
}


def kraken_pair(pair: str) -> str:
    return PAIR_MAP.get(pair.upper(), pair.replace("/", "").upper())
