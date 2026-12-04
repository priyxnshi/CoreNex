"""Normalize label embeddings, search with FAISS, and abstain on weak evidence."""

import json
import os
import re
import threading
from collections import defaultdict
from pathlib import Path

import faiss
import numpy as np
import torch
from sentence_transformers import SentenceTransformer

from corenex.ingestion.acquisition import digest
from .settings import CONFIG


def key(phrase):
    return " ".join(re.sub(r"(?<=\w)[-–](?=\w)", " ", phrase.casefold()).split())


def embedding_model():
    setup = CONFIG["embedding"]
    torch.set_num_threads(setup["threads"])
    local = os.getenv("CORENEX_SENTENCE_MODEL")
    if local:
        return SentenceTransformer(local, local_files_only=True, device="cpu",
                                   model_kwargs={"use_safetensors": True})
    return SentenceTransformer(setup["name"], revision=setup["revision"], device="cpu",
                               model_kwargs={"use_safetensors": True})


def encode(model, texts):
    result = np.ascontiguousarray(model.encode(texts, batch_size=64, normalize_embeddings=True,
                                               show_progress_bar=False), dtype="float32")
    if not np.isfinite(result).all() or not np.allclose(np.linalg.norm(result, axis=1), 1, atol=1e-4):
        raise ValueError("embedding matrix contains invalid or non-unit vectors")
    return result


def build_index(path: Path):
    concepts = json.loads((path / "concepts.json").read_text(encoding="utf-8"))
    variants = []
    owners = []
    for number, item in enumerate(concepts):
        forms = list(dict.fromkeys([item["label"], *item["aliases"]]))
        if item["description"]:
            forms.append(f"{item['label']}. {item['description']}")
        variants.extend(forms)
        owners.extend([number] * len(forms))
    vectors = encode(embedding_model(), variants)
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    np.save(path / "vectors.npy", vectors, allow_pickle=False)
    faiss.write_index(index, str(path / "index.faiss"))
    (path / "owners.json").write_text(json.dumps(owners) + "\n", encoding="utf-8")
    version = {
        "embedding": CONFIG["embedding"]["name"], "revision": CONFIG["embedding"]["revision"],
        "concepts": len(concepts), "vectors": len(vectors),
        "checksums": {name: digest(path / name)
                      for name in ("concepts.json", "source.json", "vectors.npy", "index.faiss", "owners.json")},
    }
    (path / "index-version.json").write_text(json.dumps(version, indent=2) + "\n", encoding="utf-8")
    return version


class Linker:
    def __init__(self, path, *, model=None):
        self.version = json.loads((path / "index-version.json").read_text(encoding="utf-8"))
        if any(digest(path / name) != sha for name, sha in self.version["checksums"].items()):
            raise ValueError("Taxonomy index checksum mismatch")
        if self.version["revision"] != CONFIG["embedding"]["revision"]:
            raise ValueError("Embedding checkpoint differs from the taxonomy index")
        self.concepts = json.loads((path / "concepts.json").read_text(encoding="utf-8"))
        self.source = json.loads((path / "source.json").read_text(encoding="utf-8"))
        self.owners = json.loads((path / "owners.json").read_text(encoding="utf-8"))
        self.index = faiss.read_index(str(path / "index.faiss"))
        if len(self.owners) != self.index.ntotal or len(self.concepts) != self.version["concepts"]:
            raise ValueError("Taxonomy index is inconsistent")
        self.forms = defaultdict(set)
        for index, concept in enumerate(self.concepts):
            for form in [concept["label"], *concept["aliases"]]:
                if key(form):
                    self.forms[key(form)].add(index)
        self.model = model if model is not None else embedding_model()
        self.model_lock = threading.Lock()
        self.threshold = CONFIG["embedding"]["initial_threshold"]
        self.margin = CONFIG["embedding"]["margin"]
        calibrated = path / "calibration.json"
        if calibrated.exists():
            calibration = json.loads(calibrated.read_text(encoding="utf-8"))
            if calibration["index_checksum"] != self.version["checksums"]["index.faiss"]:
                raise ValueError("Stale mapping threshold from another index")
            self.threshold = calibration["threshold"]
            self.margin = calibration["margin"]

    def candidates(self, phrases, limit=3):
        if not phrases:
            return []
        with self.model_lock:
            vectors = encode(self.model, phrases)
        count = min(self.index.ntotal, max(48, limit * 12))
        distances, neighbors = self.index.search(vectors, count)
        result = []
        for phrase, scores, ids in zip(phrases, distances, neighbors, strict=True):
            exact = self.forms.get(key(phrase), set())
            ranked = {index: (1.0, "exact_or_alias") for index in exact}
            for score, vector_id in zip(scores, ids, strict=True):
                owner = self.owners[vector_id]
                ranked.setdefault(owner, (float(np.clip(score, -1, 1)), "semantic"))
            best = sorted(ranked, key=lambda index: (-ranked[index][0],
                                                    ranked[index][1] != "exact_or_alias",
                                                    self.concepts[index]["uri"]))
            result.append([
                {"taxonomy_id": self.concepts[index]["uri"], "canonical_name": self.concepts[index]["label"],
                 "score": ranked[index][0], "method": ranked[index][1]}
                for index in best[:limit]
            ])
        return result


def decide(candidates, threshold=None, margin=None):
    config = CONFIG["embedding"]
    threshold = config["initial_threshold"] if threshold is None else threshold
    margin = config["margin"] if margin is None else margin
    if not candidates or (candidates[0]["method"] == "semantic" and candidates[0]["score"] < threshold):
        return "unmatched", None
    first = candidates[0]
    if len(candidates) > 1:
        second = candidates[1]
        if ((first["method"] == second["method"] == "exact_or_alias")
                or (first["method"] == "semantic" and first["score"] - second["score"] < margin)):
            return "ambiguous", None
    return "matched", first
