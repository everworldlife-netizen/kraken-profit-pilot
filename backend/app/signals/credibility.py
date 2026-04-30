def credibility_score(account_age_days: int = 1200, followers: int = 5000, verified: bool = False) -> float:
    base = min(40, account_age_days / 40) + min(45, followers / 500)
    return min(100, base + (15 if verified else 0))
