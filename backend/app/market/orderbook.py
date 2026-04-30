def orderbook_imbalance(book: dict) -> float:
    try:
        data = next(iter(book.values()))
        bid_size = sum(float(row[1]) for row in data["bids"][:10])
        ask_size = sum(float(row[1]) for row in data["asks"][:10])
        total = bid_size + ask_size
        return 0 if total == 0 else (bid_size - ask_size) / total
    except Exception:
        return 0.0
