"""Resolve benchmark error coordinates to local, attributable text examples."""

import json

from .benchmark import load_skillspan, write_report
from .settings import LOCAL


def inspect():
    report = json.loads((LOCAL / "reports" / "skillspan-evaluation.json").read_text(encoding="utf-8"))
    splits, manifest = load_skillspan()
    if manifest["sha256"] != report["dataset"]["sha256"]:
        raise ValueError("benchmark evidence refers to different source files")
    test = {row.row: row for row in splits["test"]}
    local_examples = {}
    for model in ("dictionary_test", "bert_test"):
        local_examples[model] = {}
        for category, records in report[model]["examples"].items():
            examples = []
            for record in records:
                row = test[record["row"]]
                start, end = record["token_span"]
                examples.append({**record, "phrase": " ".join(row.tokens[start:end]),
                                 "context": " ".join(row.tokens[max(0, start - 7):end + 7])})
            local_examples[model][category] = examples
    return write_report("skillspan-error-text-local-only.json", {
        "source": "SkillSpan, Zhang et al. (2022), HOUSE and TECH", "models": local_examples,
    })


if __name__ == "__main__":
    print(inspect())
