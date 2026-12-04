"""Prepare local Label Studio tasks and validate independent human span annotations."""

import argparse
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from corenex.ingestion.acquisition import digest
from .benchmark import scores
from .settings import DATA
from .text import prepare, words

ALLOWED_LABELS = {"hard_skill", "soft_skill"}
SPLITS = ("train", "validation", "test")


def restricted(path):
    return path.resolve().is_relative_to((DATA / "restricted").resolve())


def read_lines(path):
    if not restricted(path):
        raise ValueError("India posting and annotation files belong under data/restricted")
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def clean_records(records):
    output = []
    seen = set()
    for record in records:
        required = ("id", "role", "seniority", "employer_type", "region", "source", "rights_ref", "text")
        if (not all(isinstance(record.get(field), str) and record[field].strip() for field in required)
                or record.get("country") != "IN"
                or record.get("evaluation_and_annotation_allowed") is not True):
            raise ValueError("each posting requires India scope, role metadata and documented annotation/evaluation rights")
        if record["id"] in seen:
            raise ValueError("duplicate posting ID")
        seen.add(record["id"])
        normalized = prepare(record["text"])
        if len(words(normalized)) < 20:
            raise ValueError("an India evaluation description must contain at least 20 tokens")
        output.append({**record, "text": normalized,
                       "sha256": hashlib.sha256(normalized.encode("utf-8")).hexdigest()})
    return output


def shingle(record):
    values = ["".join(c for c in item.text.casefold() if c.isalnum()) for item in words(record["text"])]
    values = [value for value in values if value]
    return set(zip(values, values[1:], values[2:], values[3:], values[4:]))


def group(records):
    parents = list(range(len(records)))
    shingles = list(map(shingle, records))

    def root(index):
        while parents[index] != index:
            index = parents[index]
        return index

    for i, record in enumerate(records):
        for j in range(i):
            union = shingles[i] | shingles[j]
            if (record["sha256"] == records[j]["sha256"]
                    or (union and len(shingles[i] & shingles[j]) / len(union) >= 0.8)):
                parents[root(i)] = root(j)
    groups = defaultdict(list)
    for index, record in enumerate(records):
        groups[root(index)].append(record)
    return list(groups.values())


def assignments(records, seed=41):
    groups = group(sorted(records, key=lambda record: record["id"]))
    random.Random(seed).shuffle(groups)
    # Allocate whole duplicate groups, prioritizing slices absent in a split.
    sizes = Counter()
    balance = {split: Counter() for split in SPLITS}
    shares = {"train": 0.6, "validation": 0.2, "test": 0.2}
    output = {split: [] for split in SPLITS}
    for bundle in groups:
        first = bundle[0]
        key = (first["role"], first["seniority"], first["employer_type"])
        split = min(SPLITS, key=lambda label: (balance[label][key] / shares[label]
                                             + sizes[label] / (len(records) * shares[label])))
        for record in bundle:
            output[split].append(record)
        sizes[split] += len(bundle)
        balance[split][key] += len(bundle)
    return output


def prepare_tasks(source, destination):
    if not restricted(destination):
        raise ValueError("use a restricted annotation directory")
    records = clean_records(read_lines(source))
    if not records:
        raise ValueError("no permissioned India job descriptions supplied")
    partitions = assignments(records)
    if not all(partitions.values()):
        raise ValueError("the source needs enough distinct posting groups for train, validation and test")
    destination.mkdir(parents=True, exist_ok=False)
    seal = {"version": 1, "source_sha256": digest(source), "splits": {}}
    for split, postings in partitions.items():
        data = [{"data": {"posting_id": record["id"], "text": record["text"], "sha256": record["sha256"],
                          "role": record["role"], "seniority": record["seniority"],
                          "employer_type": record["employer_type"]}} for record in postings]
        path = destination / f"{split}.json"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        seal["splits"][split] = {"sha256": digest(path), "rows": len(data)}
    (destination / "seal.json").write_text(json.dumps(seal, indent=2), encoding="utf-8")
    return {name: len(postings) for name, postings in partitions.items()}


def verify_partition(tasks_path, expected_split):
    if expected_split not in SPLITS or tasks_path.name != f"{expected_split}.json":
        raise ValueError(f"expected the sealed {expected_split}.json partition")
    seal_path = tasks_path.parent / "seal.json"
    if not seal_path.is_file():
        raise ValueError("partition seal is missing; prepare the tasks again from the approved input")
    seal = json.loads(seal_path.read_text(encoding="utf-8"))
    record = seal.get("splits", {}).get(expected_split, {})
    contents = tasks_path.read_bytes()
    if seal.get("version") != 1 or hashlib.sha256(contents).hexdigest() != record.get("sha256"):
        raise ValueError(f"{expected_split} partition does not match its original seal")
    tasks = json.loads(contents)
    if not tasks or len(tasks) != record.get("rows"):
        raise ValueError(f"{expected_split} partition has an incorrect sealed posting count")
    return tasks, seal


def label_results(text, results):
    spans = set()
    # Label Studio offsets can count UTF-16 code units. Convert them to Python offsets.
    positions = {0: 0}
    position = 0
    for index, char in enumerate(text, start=1):
        position += 2 if ord(char) > 0xFFFF else 1
        positions[position] = index
    for item in results:
        if item["type"] != "labels":
            continue
        value = item["value"]
        labels = value["labels"]
        provided_start, provided_end = value["start"], value["end"]
        if 0 <= provided_start < provided_end <= len(text) and text[provided_start:provided_end] == value["text"]:
            start, end = provided_start, provided_end
        else:
            start, end = positions.get(provided_start), positions.get(provided_end)
        if (len(labels) != 1 or labels[0] not in ALLOWED_LABELS
                or start is None or end is None or end <= start
                or text[start:end] != value["text"]):
            raise ValueError("invalid Label Studio annotation text, offsets, or label")
        spans.add((labels[0], start, end))
    return spans


def validate_export(path, tasks_path, adjudicator=None, *, expected_split="test"):
    if not restricted(path) or not restricted(tasks_path):
        raise ValueError("annotation export and sealed tasks must stay in the restricted path")
    sealed, seal = verify_partition(tasks_path, expected_split)
    tasks = {x["data"]["posting_id"]: x["data"] for x in sealed}
    exported = json.loads(path.read_text(encoding="utf-8"))
    duplicates = set()
    agreement = [0, 0, 0]
    pairs = 0
    gold = []
    for task in exported:
        item = task["data"]
        posting_id = item["posting_id"]
        original = tasks.get(posting_id)
        if (original is None or posting_id in duplicates or item["text"] != original["text"]
                or item["sha256"] != original["sha256"]):
            raise ValueError("annotation text differs from the sealed task")
        duplicates.add(posting_id)
        by_annotator = {}
        for annotation in task["annotations"]:
            if annotation.get("was_cancelled"):
                continue
            annotator = annotation["completed_by"]
            if isinstance(annotator, dict):
                annotator = annotator["id"]
            if annotator in by_annotator:
                raise ValueError("multiple active annotations from one annotator")
            by_annotator[annotator] = label_results(item["text"], annotation["result"])
        official = by_annotator.pop(adjudicator, None) if adjudicator is not None else None
        submissions = list(by_annotator.values())
        if not submissions:
            raise ValueError("each exported task needs a completed annotation")
        if len(submissions) > 1:
            pairs += 1
            left, right = submissions[:2]
            for i, count in enumerate((len(left & right), len(left - right), len(right - left))):
                agreement[i] += count
            if official is None and not all(current == left for current in submissions[1:]):
                raise ValueError(f"adjudication required for posting {posting_id}")
        gold.append((item["text"], official if official is not None else submissions[0]))
    if duplicates != tasks.keys():
        raise ValueError("annotation export is missing sealed tasks")
    return gold, {"paired_documents": pairs, "exact_span_agreement": scores(*agreement) if pairs else None,
                  "partition_sha256": seal["splits"][expected_split]["sha256"],
                  "corpus_source_sha256": seal["source_sha256"], "annotation_export_sha256": digest(path)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    options = parser.parse_args()
    print(prepare_tasks(options.source, options.destination))
