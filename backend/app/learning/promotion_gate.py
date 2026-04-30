def promotion_eligible(candidate: dict, current: dict) -> tuple[bool, str]:
    if candidate.get("shadow_trades", 0) < 30:
        return False, f"Strategy {candidate.get('version')} needs {30 - candidate.get('shadow_trades', 0)} more shadow trades."
    if candidate.get("profit_factor", 0) <= current.get("profit_factor", 0):
        return False, "Rejected because profit factor is not higher than the current strategy."
    if candidate.get("drawdown", 100) > current.get("drawdown", 100):
        return False, "Rejected because drawdown was too high."
    return True, "Eligible for manual promotion. Live trading is never enabled automatically."
