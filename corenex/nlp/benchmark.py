"""Read the verified SkillSpan snapshot and keep benchmark and adaptation evidence separate."""

import hashlib
import json
from collections import Counter
from dataclasses import dataclass

import numpy as np
from datasets import load_dataset

from corenex.ingestion.acquisition import approved_assets, read_registry, snapshot
from .settings import CONFIG, DATA, LOCAL, REGISTRY

LABELS = ("skill", "knowledge")
TAG_IDS = {"O": 0, "B": 1, "I": 2}
SIZES = {"train": 4800, "validation": 3174, "test": 3569}


@dataclass(frozen=True)
class Sentence:
    tokens: tuple[str, ...]
    tags: tuple[tuple[str, ...], tuple[str, ...]]
    source: str
    posting_id: int
    row: int

    def identity(self):
        text = " ".join(" ".join(self.tokens).casefold().split())
        return hashlib.sha256(text.encode()).hexdigest()


def orphan(tags):
    return any(tag == "I" and (index == 0 or tags[index - 1] == "O")
               for index, tag in enumerate(tags))


def load_skillspan():
    files = {}
    hashes = {}
    for item in approved_assets(read_registry(REGISTRY), "benchmark"):
        if item["version"] != CONFIG["skillspan"]["revision"]:
            raise ValueError("SkillSpan registry revision differs from Phase 2")
        split = item["id"].removeprefix("skillspan_")
        path, manifest = snapshot(item, DATA / "raw" / "benchmark")
        files[split] = str(path)
        hashes[split] = manifest["sha256"]
    raw = load_dataset("json", data_files=files, cache_dir=str(LOCAL / "datasets"))
    accepted = {}
    split_notes = {}
    for split, count in SIZES.items():
        source = raw[split]
        if len(source) != count or set(source.column_names) != {
            "idx", "source", "tokens", "tags_skill", "tags_knowledge"
        }:
            raise ValueError(f"Unexpected SkillSpan {split} schema or count")
        valid = []
        excluded = []
        for line, row in enumerate(source, 1):
            tokens = tuple(row["tokens"])
            tags = tuple(tuple(row[f"tags_{name}"]) for name in LABELS)
            if not tokens or any(not isinstance(word, str) or not word for word in tokens):
                raise ValueError(f"SkillSpan {split} row {line}: missing token")
            if any(len(layer) != len(tokens) or set(layer) - TAG_IDS.keys() for layer in tags):
                raise ValueError(f"SkillSpan {split} row {line}: invalid BIO shape or label")
            if any(orphan(layer) for layer in tags):
                excluded.append(line)
                continue
            valid.append(Sentence(tokens, tags, row["source"], row["idx"], line))
        lengths = [len(row.tokens) for row in valid]
        split_notes[split] = {
            "published_rows": len(source), "orphan_i_excluded": excluded,
            "posting_groups": len({(row.source, row.posting_id) for row in valid}),
            "sources": dict(Counter(row.source for row in valid)),
            "word_length_p50_p95_max": [float(v) for v in np.percentile(lengths, [50, 95, 100])],
            "labels": {name: dict(Counter(tag for row in valid for tag in row.tags[index]))
                       for index, name in enumerate(LABELS)},
        }
        accepted[split] = valid
    # Preserve held-out priority. Inspect only token identities of held-out rows here.
    forbidden = set()
    for split in ("test", "validation", "train"):
        rows = accepted[split]
        kept = [row for row in rows if row.identity() not in forbidden]
        split_notes[split]["cross_split_text_excluded"] = len(rows) - len(kept)
        split_notes[split]["used"] = len(kept)
        accepted[split] = kept
        forbidden.update(row.identity() for row in rows)
    return accepted, {"revision": CONFIG["skillspan"]["revision"], "sha256": hashes, "splits": split_notes}


def from_tags(tags):
    """Return half-open token spans. Inference orphan I starts a predicted span."""
    start = None
    output = set()
    for index, tag in enumerate([*tags, "O"]):
        if start is not None and tag in {"B", "O"}:
            output.add((start, index))
            start = None
        if start is None and tag in {"B", "I"}:
            start = index
    return output


def gold_spans(row):
    return {(name, start, end) for name, layer in zip(LABELS, row.tags) for start, end in from_tags(layer)}


def scores(tp, fp, fn):
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0
    return dict(precision=precision, recall=recall, f1=f1, tp=tp, fp=fp, fn=fn)


def evaluate(rows, predictions):
    counts = {name: [0, 0, 0] for name in LABELS}
    confusion = Counter()
    examples = {"false_positive": [], "false_negative": []}
    for row, predicted in zip(rows, predictions, strict=True):
        actual = gold_spans(row)
        for index, spans in enumerate((predicted & actual, predicted - actual, actual - predicted)):
            for label, start, end in sorted(spans):
                counts[label][index] += 1
                if index and len(examples[list(examples)[index - 1]]) < 12:
                    examples[list(examples)[index - 1]].append({
                        "row": row.row, "source": row.source, "label": label, "token_span": [start, end]
                    })
        gold_by_bounds = {(start, end): set() for _, start, end in actual | predicted}
        pred_by_bounds = {bounds: set() for bounds in gold_by_bounds}
        for label, start, end in actual:
            gold_by_bounds[start, end].add(label)
        for label, start, end in predicted:
            pred_by_bounds[start, end].add(label)
        for bounds, labels in gold_by_bounds.items():
            gold = "+".join(sorted(labels)) or "none"
            pred = "+".join(sorted(pred_by_bounds[bounds])) or "none"
            confusion[f"{gold} -> {pred}"] += 1
    return {"micro": scores(*(sum(values) for values in zip(*counts.values()))),
            "classes": {name: scores(*values) for name, values in counts.items()},
            "boundary_confusion": dict(confusion), "examples": examples}


def write_report(name, data):
    location = LOCAL / "reports" / name
    location.parent.mkdir(parents=True, exist_ok=True)
    location.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return location
