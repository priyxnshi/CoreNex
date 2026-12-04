"""Compare approved aggregate distributions and score matured forecast outcomes."""

import argparse
import json
from math import isfinite, log2
from pathlib import Path

from corenex.forecasting.metrics import score
from corenex.ingestion.acquisition import write_json


def probability(counts):
    if (
        not counts
        or any(type(item) is not int or item < 0 for item in counts)
        or sum(counts) == 0
    ):
        raise ValueError("Supply nonempty aggregate count histograms")
    total = sum(counts)
    return [count / total for count in counts]


def divergence(reference, current):
    a, b = probability(reference), probability(current)
    return sum(
        0.5 * (left * log2(2 * left / (left + right)) if left else 0)
        + 0.5 * (right * log2(2 * right / (left + right)) if right else 0)
        for left, right in zip(a, b, strict=True)
    )


def review(reference, current):
    if reference["schema_version"] != current["schema_version"]:
        raise ValueError("Monitoring snapshots have incompatible feature definitions")
    distribution = []
    for kind in ("inputs", "features", "predictions"):
        earlier, later = reference.get(kind, {}), current.get(kind, {})
        for name in sorted(earlier.keys() | later.keys()):
            if (
                name not in earlier
                or name not in later
                or earlier[name]["bins"] != later[name]["bins"]
            ):
                distribution.append(
                    {"kind": kind, "name": name, "status": "incomparable"}
                )
                continue
            if len(earlier[name]["counts"]) != len(earlier[name]["bins"]):
                raise ValueError("Histogram bins and counts must align")
            value = divergence(earlier[name]["counts"], later[name]["counts"])
            distribution.append(
                {
                    "kind": kind,
                    "name": name,
                    "status": "measured",
                    "js_divergence_bits": max(0.0, value),
                }
            )
    groups = {}
    seen = set()
    for row in current.get("matured_outcomes", []):
        key = row["forecast_id"], row["horizon"]
        if key in seen or row["horizon"] not in (3, 6, 12):
            raise ValueError("Outcome keys must be unique and use supported horizons")
        actual, predicted = row["actual"], row["predicted"]
        if any(
            not isfinite(value) or not 0 <= value <= 1 for value in (actual, predicted)
        ):
            raise ValueError("Matured outcome shares must be between zero and one")
        seen.add(key)
        groups.setdefault(str(row["horizon"]), []).append((actual, predicted))
    return {
        "reference_version": reference["version"],
        "current_version": current["version"],
        "distribution_comparison": distribution,
        "matured_forecast_metrics": {
            key: score(*zip(*pairs, strict=True)) for key, pairs in groups.items()
        },
        "interpretation": "Distribution changes require investigation. Measured errors need matured ground truth.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    inputs = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in (args.reference, args.current)
    ]
    write_json(args.output, review(*inputs))


if __name__ == "__main__":
    main()
