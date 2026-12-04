"""Validation primitives and text-free profiling for source data."""

from collections import Counter

import numpy as np
import pandas as pd


def require(condition, message):
    if not bool(condition):
        raise ValueError(message)


def required(frame, fields):
    missing = set(fields) - set(frame.columns)
    require(not missing, f"missing columns: {', '.join(sorted(missing))}")
    require(len(frame) > 0, "dataset has no records")


def integer(frame, column, minimum=0):
    values = pd.to_numeric(frame[column], errors="coerce")
    require((values.notna() & np.isfinite(values) & (values % 1 == 0)
             & (values >= minimum)).all(), f"{column}: expected integers >= {minimum}")
    frame[column] = values.astype("int64")


def dates(values):
    strings = values.astype("string")
    return pd.to_datetime(strings.where(strings.str.fullmatch(r"\d{4}-\d{2}-\d{2}")),
                          format="%Y-%m-%d", errors="coerce")


def profile(frame, *, numeric=(), text=(), categories=(), time_column=None):
    as_text = frame.map(lambda value: str(value) if pd.api.types.is_list_like(value) else value)
    missing = as_text.isna() | as_text.eq("").fillna(False)
    result = {
        "rows": len(frame),
        "columns": len(frame.columns),
        "dtypes": {key: str(value) for key, value in frame.dtypes.items()},
        "missing_count": {key: int(value) for key, value in missing.sum().items()},
        "missing_percent": {key: round(float(value) * 100, 4) for key, value in missing.mean().items()},
        "unique_nonmissing": {
            key: int(as_text[key].mask(missing[key]).nunique()) for key in frame.columns
        },
        "duplicate_rows": int(as_text.duplicated().sum()),
        "distributions": {
            key: {str(label): int(count) for label, count in frame[key].value_counts().head(20).items()}
            for key in categories
        },
        "text_lengths": {},
        "numeric": {},
    }
    for key in text:
        lengths = frame[key].mask(missing[key]).dropna().map(len)
        if len(lengths):
            result["text_lengths"][key] = {
                "min": int(lengths.min()), "median": float(lengths.median()), "max": int(lengths.max())
            }
    for key in numeric:
        values = pd.to_numeric(frame[key], errors="coerce").dropna()
        values = values[np.isfinite(values)]
        if len(values):
            q1, q3 = values.quantile([0.25, 0.75])
            spread = q3 - q1
            result["numeric"][key] = {
                "min": float(values.min()), "median": float(values.median()), "max": float(values.max()),
                "iqr_outliers": int(((values < q1 - 1.5 * spread) | (values > q3 + 1.5 * spread)).sum()),
            }
    if time_column:
        parsed = dates(frame[time_column])
        result["time"] = {
            "invalid_nonmissing": int((parsed.isna() & ~missing[time_column]).sum()),
            "start": parsed.min().date().isoformat() if parsed.notna().any() else None,
            "end": parsed.max().date().isoformat() if parsed.notna().any() else None,
        }
    return result


def tag_counts(values):
    return dict(sorted(Counter(tag for sequence in values for tag in sequence).items()))
