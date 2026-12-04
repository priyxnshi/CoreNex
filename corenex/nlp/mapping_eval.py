"""Evaluate retrieval against a small, human-authored ESCO concept fixture."""

import json

from .linking import Linker, decide
from .settings import CONFIG, ROOT


def evaluate_mapping(path):
    linker = Linker(path)
    fixture = ROOT / "config" / "phase2-mapping-cases.json"
    cases = json.loads(fixture.read_text(encoding="utf-8"))
    relation_uris = {item["uri"] for item in linker.concepts if item["occupations"]}
    label_to_id = {item["label"]: item["uri"] for item in linker.concepts if item["uri"] in relation_uris}
    inferred = {}
    for split, examples in cases.items():
        predictions = linker.candidates([phrase for phrase, _ in examples])
        inferred[split] = [(label_to_id[gold] if gold is not None else None, ranked)
                           for (_, gold), ranked in zip(examples, predictions, strict=True)]

    def summary(rows, cutoff, margin):
        positives = sum(gold is not None for gold, _ in rows)
        top1 = sum(bool(rank and rank[0]["taxonomy_id"] == gold) for gold, rank in rows if gold)
        top3 = sum(any(gold == result["taxonomy_id"] for result in rank) for gold, rank in rows if gold)
        decisions = [(gold, decide(rank, threshold=cutoff, margin=margin)[1]) for gold, rank in rows]
        correct = sum(item is not None and item["taxonomy_id"] == gold for gold, item in decisions)
        accepted = sum(item is not None for _, item in decisions)
        negative_accepts = sum(item is not None and gold is None for gold, item in decisions)
        return dict(rows=len(rows), positives=positives, top1=top1 / positives, top3=top3 / positives,
                    accepted=accepted, negative_accepts=negative_accepts,
                    exact_accept_precision=correct / accepted if accepted else None, coverage=accepted / len(rows))

    search = [{"threshold": step / 100, "margin": gap / 100,
               **summary(inferred["validation"], step / 100, gap / 100)}
              for step in range(35, 91, 5) for gap in (4, 8, 12)]
    eligible = [row for row in search if row["accepted"] >= 3 and row["exact_accept_precision"] >= 0.85
                and row["negative_accepts"] == 0]
    selected = max(eligible, key=lambda row: (row["coverage"], row["threshold"], row["margin"])) if eligible else {
        "threshold": 1.01, "margin": CONFIG["embedding"]["margin"],
    }
    cutoff, margin = selected["threshold"], selected["margin"]
    report = {
        "scope": "human-authored paraphrase and negative fixtures for the ESCO software developer subset",
        "threshold": cutoff, "margin": margin, "validation_grid": search,
        "validation": summary(inferred["validation"], cutoff, margin),
        "test": summary(inferred["test"], cutoff, margin),
        "index_checksum": linker.version["checksums"]["index.faiss"], "taxonomy": linker.source,
    }
    (path / "calibration.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report
