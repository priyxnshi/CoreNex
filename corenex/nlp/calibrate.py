"""Measure a validation-selected confidence filter for the frozen SkillSpan checkpoint."""

import json

import torch
from transformers import AutoTokenizer

from corenex.ingestion.acquisition import digest
from .benchmark import LABELS, evaluate, from_tags, load_skillspan, write_report
from .bert import TAGS, BertForSkillSpans, encode, infer
from .settings import CONFIG, LOCAL

THRESHOLDS = (0, 0.30, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95)


def predict(model, tokenizer, rows):
    windows = encode(tokenizer, [list(row.tokens) for row in rows], model.config.corenex_max_length)
    probabilities = infer(model, tokenizer, windows, [len(row.tokens) for row in rows])
    output = []
    for sequence in probabilities:
        spans = []
        for index, label in enumerate(LABELS):
            values, tags = sequence[:, index].max(-1)
            for start, end in from_tags([TAGS[tag] for tag in tags.tolist()]):
                spans.append((label, start, end, float(values[start:end].mean())))
        output.append(spans)
    return output


def apply_thresholds(predictions, thresholds):
    return [{(label, start, end) for label, start, end, confidence in spans
             if confidence >= thresholds.get(label, 0)} for spans in predictions]


def run():
    torch.set_num_threads(CONFIG["bert"]["threads"])
    checkpoint = LOCAL / "bert"
    original = json.loads((LOCAL / "reports" / "skillspan-evaluation.json").read_text(encoding="utf-8"))
    weights_sha256 = digest(checkpoint / "model.safetensors")
    if original["checkpoint_sha256"] != weights_sha256:
        raise ValueError("Checkpoint differs from the original benchmark")
    model = BertForSkillSpans.from_pretrained(checkpoint, local_files_only=True, use_safetensors=True)
    tokenizer = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True, use_fast=True)
    rows, source = load_skillspan()
    if source["sha256"] != original["dataset"]["sha256"]:
        raise ValueError("Source differs from the original benchmark")
    validation = rows["validation"]
    predictions = predict(model, tokenizer, validation)
    thresholds = {}
    for layer in LABELS:
        trials = []
        for threshold in THRESHOLDS:
            filtered = apply_thresholds(predictions, {name: threshold if name == layer else 2 for name in LABELS})
            stats = evaluate(validation, filtered)["classes"][layer]
            trials.append((stats["f1"], stats["precision"], threshold))
        thresholds[layer] = max(trials)[-1]
    report = {
        "setting": "follow-up on the previously benchmarked test split; thresholds selected on validation only",
        "checkpoint_sha256": weights_sha256, "skillspan_sha256": source["sha256"],
        "thresholds": thresholds, "candidate_thresholds": THRESHOLDS,
        "validation": {
            "original": evaluate(validation, apply_thresholds(predictions, {}))["micro"],
            "filtered": evaluate(validation, apply_thresholds(predictions, thresholds))["micro"],
        },
    }
    test = rows["test"]
    baseline = original["bert_test"]["micro"]
    test_predictions = predict(model, tokenizer, test)
    unfiltered = evaluate(test, apply_thresholds(test_predictions, {}))["micro"]
    if baseline != unfiltered:
        raise ValueError("Unfiltered test scores differ from the original benchmark")
    filtered = evaluate(test, apply_thresholds(test_predictions, thresholds))
    report["test"] = {"rows": len(test), "original": baseline,
                      "filtered": filtered["micro"], "filtered_classes": filtered["classes"]}
    return write_report("skillspan-confidence-followup.json", report)


if __name__ == "__main__":
    print(run())
