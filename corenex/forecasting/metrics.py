"""Comparable percentage-share forecasting errors."""

from math import sqrt
from statistics import mean


def score(actual, predicted):
    pairs = list(zip(actual, predicted, strict=True))
    if not pairs:
        raise ValueError("at least one paired outcome is required")
    errors = [guess - observed for observed, guess in pairs]
    present = [abs(guess - observed) / abs(observed) for observed, guess in pairs if observed > 0]
    denominators = sum(abs(value) for value, _ in pairs)
    return {
        "count": len(pairs), "mae": mean(abs(value) for value in errors),
        "rmse": sqrt(mean(value * value for value in errors)), "bias": mean(errors),
        "mape_pct": 100 * mean(present) if present else None, "mape_nonzero_count": len(present),
        "smape_pct": 100 * mean(2 * abs(guess - observed) / (abs(guess) + abs(observed))
                                 if guess or observed else 0 for observed, guess in pairs),
        "wape_pct": 100 * sum(abs(value) for value in errors) / denominators if denominators else None,
    }
