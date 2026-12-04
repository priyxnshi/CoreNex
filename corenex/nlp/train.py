"""Train locally on the licensed benchmark view and report held-out results."""

import argparse
import json
import os
import platform
import random
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

import mlflow
import numpy as np
import torch
from transformers import AutoTokenizer

from corenex.ingestion.acquisition import digest
from .benchmark import LABELS, TAG_IDS, evaluate, from_tags, load_skillspan, write_report
from .bert import TAGS, BertForSkillSpans, batch, encode, infer
from .lexicon import baseline
from .settings import CONFIG, LOCAL
from .taxonomy import phase1_concepts


def decode(probabilities):
    rows = []
    for sequence in probabilities:
        labels = sequence.argmax(-1).T.tolist()
        rows.append({(label, start, end) for label, layer in zip(LABELS, labels)
                     for start, end in from_tags([TAGS[tag] for tag in layer])})
    return rows


def evaluate_model(model, tokenizer, windows, rows):
    predictions = infer(model, tokenizer, windows, [len(row.tokens) for row in rows])
    return evaluate(rows, decode(predictions))


def training_batches(windows, size, generator):
    indices = list(range(len(windows)))
    generator.shuffle(indices)
    batches = []
    bucket = size * 8
    for start in range(0, len(indices), bucket):
        ordered = sorted(indices[start:start + bucket], key=lambda index: len(windows[index].ids))
        batches.extend(ordered[index:index + size] for index in range(0, len(ordered), size))
    generator.shuffle(batches)
    return batches


def run(checkpoint: Path, *, epochs=None):
    settings = dict(CONFIG["bert"])
    if epochs is not None:
        settings["epochs"] = epochs
    if settings["epochs"] < 1:
        raise ValueError("epochs must be positive")
    if checkpoint.exists():
        raise FileExistsError(f"Choose an empty checkpoint destination: {checkpoint}")
    mlflow_enabled = bool(os.environ.get("MLFLOW_TRACKING_URI"))
    if not mlflow_enabled:
        raise RuntimeError("Set MLFLOW_TRACKING_URI (a local SQLite store is sufficient).")
    seed = settings["seed"]
    torch.set_num_threads(settings["threads"])
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    started = perf_counter()
    splits, dataset = load_skillspan()
    concepts, software, dictionary_source = phase1_concepts()
    dictionary = baseline(concepts, software)
    baseline_validation = evaluate(splits["validation"],
                                   (dictionary.predict(row.tokens) for row in splits["validation"]))
    write_report("skillspan-profile.json", dataset)
    write_report("baseline-validation.json", baseline_validation)
    print(f"Dictionary validation F1 {baseline_validation['micro']['f1']:.4f}", flush=True)

    tokenizer = AutoTokenizer.from_pretrained(settings["name"], revision=settings["revision"], use_fast=True)
    model = BertForSkillSpans.from_pretrained(settings["name"], revision=settings["revision"],
                                              use_safetensors=True).to(device)
    model.config.inside_weight = settings["inside_weight"]
    model.config.corenex_max_length = settings["max_length"]
    model.config.corenex_version = "skillspan-bert-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    encoded = {}
    for split in ("train", "validation"):
        rows = splits[split]
        targets = [[tuple(TAG_IDS[tag] for tag in layer) for layer in row.tags] for row in rows]
        encoded[split] = encode(tokenizer, [list(row.tokens) for row in rows], settings["max_length"],
                                targets if split == "train" else None)
    train = encoded["train"]
    optimizer = torch.optim.AdamW(model.parameters(), lr=settings["learning_rate"])
    best = -1.0
    history = []
    mlflow.set_experiment("CoreNex Phase 2 SkillSpan")
    with mlflow.start_run(run_name=model.config.corenex_version) as active:
        mlflow.log_params({**settings, "dataset_revision": dataset["revision"], "device": str(device),
                           "platform": platform.platform(), "artifact_location": str(checkpoint.relative_to(LOCAL))
                           if checkpoint.is_relative_to(LOCAL) else "local_checkpoint",
                           **{f"{name}_sha256": sha for name, sha in dataset["sha256"].items()},
                           **{f"{name}_rows": len(rows) for name, rows in splits.items()}})
        mlflow.log_metric("baseline_validation_f1", baseline_validation["micro"]["f1"])
        generator = random.Random(seed)
        for epoch in range(1, settings["epochs"] + 1):
            model.train()
            total_loss = 0.0
            for indices in training_batches(train, settings["batch_size"], generator):
                group = [train[index] for index in indices]
                ids, mask, tags = batch(group, tokenizer.pad_token_id, device)
                optimizer.zero_grad(set_to_none=True)
                loss = model(ids, mask, tags)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                optimizer.step()
                total_loss += loss.item() * len(group)
            validation = evaluate_model(model, tokenizer, encoded["validation"], splits["validation"])
            f1 = validation["micro"]["f1"]
            mean_loss = total_loss / len(train)
            history.append({"epoch": epoch, "loss": mean_loss, "validation": validation["micro"]})
            mlflow.log_metrics({"loss": mean_loss, "validation_f1": f1}, step=epoch)
            print(f"Epoch {epoch} loss {mean_loss:.4f} validation F1 {f1:.4f}", flush=True)
            if f1 > best:
                model.save_pretrained(checkpoint, safe_serialization=True)
                tokenizer.save_pretrained(checkpoint)
                best = f1
                best_epoch = epoch

        # The test labels are scored after selection using validation only.
        model = BertForSkillSpans.from_pretrained(checkpoint, use_safetensors=True).to(device)
        test = splits["test"]
        windows = encode(tokenizer, [list(row.tokens) for row in test], settings["max_length"])
        result = evaluate_model(model, tokenizer, windows, test)
        baseline_test = evaluate(test, (dictionary.predict(row.tokens) for row in test))
        duration = perf_counter() - started
        report = {
            "benchmark": "SkillSpan English posting sentences", "dataset": dataset,
            "dictionary_sources": dictionary_source, "training": settings, "device": str(device),
            "training_seconds": duration, "checkpoint_version": model.config.corenex_version,
            "checkpoint_sha256": digest(checkpoint / "model.safetensors"),
            "best_epoch": best_epoch, "history": history, "mlflow_run_id": active.info.run_id,
            "dictionary_validation": baseline_validation, "dictionary_test": baseline_test, "bert_test": result,
            "india_test": {"status": "unavailable", "reason": "permissioned annotated corpus not supplied"},
        }
        mlflow.log_metrics({"test_f1": result["micro"]["f1"], "baseline_test_f1": baseline_test["micro"]["f1"],
                            "training_seconds": duration, "best_epoch": best_epoch})
        report_path = write_report("skillspan-evaluation.json", report)
        # Keep source text and learned weights off public remotes until redistribution is reviewed.
        print(json.dumps({"benchmark_report": str(report_path), "test": result["micro"],
                          "baseline": baseline_test["micro"], "mlflow_run_id": active.info.run_id}),
              flush=True)
    return checkpoint


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, default=LOCAL / "bert")
    parser.add_argument("--epochs", type=int)
    args = parser.parse_args()
    run(args.checkpoint, epochs=args.epochs)
