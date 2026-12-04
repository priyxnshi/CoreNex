"""Coverage-aware descriptive diagnostics for eligible monthly series."""

from statistics import StatisticsError, correlation, mean, median, pstdev


def describe(rows):
    values = [row.share for row in rows if row.share is not None]
    result = {
        "observed_months": len(values), "calendar_months": len(rows),
        "missing_months": [row.month.isoformat() for row in rows if row.coverage == "missing"],
        "partial_months": [row.month.isoformat() for row in rows if row.coverage == "partial"],
        "nonzero_months": sum(value > 0 for value in values),
        "mean_share": mean(values) if values else None,
        "volatility": pstdev(values) if values else None,
        "annual_lag_correlation": None, "trend_per_month": None, "spike_months": [],
        "direction": "insufficient_evidence", "emerging": False,
    }
    annual_pairs = [(left.share, right.share) for left, right in zip(rows, rows[12:])
                    if left.share is not None and right.share is not None]
    if len(annual_pairs) >= 12:
        try:
            result["annual_lag_correlation"] = correlation(*zip(*annual_pairs))
        except StatisticsError:
            pass
    past = []
    for item in rows:
        value = item.share
        if value is not None and len(past) >= 6:
            center = median(past[-12:])
            deviation = median(abs(previous - center) for previous in past[-12:])
            if abs(value - center) > max(0.005, 4 * 1.4826 * deviation):
                result["spike_months"].append(item.month.isoformat())
        if value is not None:
            past.append(value)
        else:
            past.clear()
    if len(past) < 12:
        return result
    recent = past[-12:]
    midpoint = 5.5
    slope = sum((index - midpoint) * value for index, value in enumerate(recent)) / 143
    a, b, c = (mean(recent[begin:begin + 4]) for begin in (0, 4, 8))
    change = c - a
    result.update(trend_per_month=slope, trailing_12_absolute_change=change,
                  trailing_12_relative_change=change / a if a else None,
                  recent_acceleration=(c - b) - (b - a),
                  direction="rising" if change > 0.005 else "declining" if change < -0.005 else "stable")
    result["emerging"] = (a + 0.001 < b < c and change >= 0.005 and c - b >= b - a
                          and sum(value > a for value in recent[-4:]) >= 3
                          and sum(value > 0 for value in recent) >= 6)
    return result
