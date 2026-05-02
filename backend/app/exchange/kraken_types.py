PAIR_MAP = {
    "BTC/USD": "XXBTZUSD",
    "ETH/USD": "XETHZUSD",
    "SOL/USD": "SOLUSD",
}


def register_pair_map(pair: str, kraken_code: str) -> None:
    PAIR_MAP[pair.upper()] = kraken_code


def kraken_pair(pair: str) -> str:
    return PAIR_MAP.get(pair.upper(), pair.replace("/", "").upper())
