def mention_velocity_score(count_now: int, baseline: int) -> float:
    if baseline <= 0:
        return min(100, count_now * 10)
    return min(100, (count_now / baseline) * 50)
