"""Origin-safe features for recursive and direct monthly models."""

import math
from statistics import mean, pstdev

LAGS = (1, 2, 3, 6, 12)
FEATURE_NAMES = (
    *(f"lag_{lag}" for lag in LAGS), "rolling_mean_3", "rolling_mean_6", "rolling_sd_6",
    "change_1", "change_12", "month_sin", "month_cos", "trend",
)


def row(past, target_month):
    if len(past) < max(LAGS):
        raise ValueError("12 immediately preceding months are required")
    radians = 2 * math.pi * (target_month.month - 1) / 12
    return [*(past[-lag] for lag in LAGS), mean(past[-3:]), mean(past[-6:]), pstdev(past[-6:]),
            past[-1] - past[-2], past[-1] - past[-12], math.sin(radians), math.cos(radians), len(past)]


def supervised(months, values):
    if len(months) != len(values):
        raise ValueError("monthly labels and values must align")
    return ([row(values[:index], months[index]) for index in range(12, len(values))],
            list(values[12:]))
