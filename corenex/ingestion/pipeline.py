"""Build and validate traceable Parquet releases from the pinned snapshots."""

import csv
import hashlib
import json
import logging
import tempfile
from io import BytesIO
from pathlib import Path

import pandas as pd

from . import jobspiq, postings, skillspan, taxonomy
from .acquisition import (acquire_asset, approved_assets, digest, http_session,
                          read_registry, snapshot, write_json)
from .formats import read_table
from .quality import require

LOG = logging.getLogger(__name__)
ADAPTERS = {
    "jobspiq_skills": jobspiq.ingest,
    "jobspiq_salaries": jobspiq.ingest,
    "lynceus_jobs": postings.ingest,
    "onet_software": taxonomy.ingest,
    "esco_software_developer": taxonomy.ingest_esco,
    "skillspan_train": skillspan.ingest,
    "skillspan_validation": skillspan.ingest,
    "skillspan_test": skillspan.ingest,
}


def raw_root(root, group):
    return root / "raw" / ("approved" if group == "public" else "benchmark")


def acquire(config_path, root, group="public"):
    config = read_registry(config_path)
    with http_session() as session:
        for asset in approved_assets(config, group):
            acquire_asset(session, asset, raw_root(root, group))


def validate_benchmark(config_path, root):
    config = read_registry(config_path)
    groups = {}
    sentences = {}
    reports = {}
    for asset in approved_assets(config, "benchmark"):
        path, manifest = snapshot(asset, raw_root(root, "benchmark"))
        frame = read_table(path, asset["format"])
        validated, report = skillspan.ingest(frame, asset)
        group = set(validated[["source", "idx"]].itertuples(index=False, name=None))
        text_keys = set(validated["tokens"].map(tuple))
        report["split_overlap"] = {
            other: {"reused_source_idx": len(group & prior_groups),
                    "identical_token_sequences": len(text_keys & sentences[other])}
            for other, prior_groups in groups.items()
        }
        groups[asset["id"]] = group
        sentences[asset["id"]] = text_keys
        reports[asset["id"]] = {"manifest": manifest, "quality": report}
    directory = root / "reports"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "skillspan.json"
    write_json(path, reports)
    return path


def build(config_path, root):
    config = read_registry(config_path)
    version = config["pipeline"]["version"]
    assets = approved_assets(config, "public")
    root.mkdir(parents=True, exist_ok=True)
    # Prepare every file before replacing prior outputs. Loaders verify the manifest
    # against the Parquet bytes, so a partial publish cannot enter PostgreSQL.
    with tempfile.TemporaryDirectory(prefix=".phase1-", dir=root) as staging:
        staging = Path(staging)
        tables = {}
        reports = {}
        for asset in assets:
            key = asset["id"]
            try:
                source_path, manifest = snapshot(asset, raw_root(root, "public"))
                raw = read_table(source_path, asset["format"])
                if asset["format"] == "json_object":
                    # Preserve nested API members without relying on Arrow's inference
                    # for empty object values. The original response remains in raw.
                    raw.map(lambda value: json.dumps(value, ensure_ascii=False)).to_parquet(
                        staging / f"{key}.interim.parquet", index=False
                    )
                else:
                    raw.to_parquet(staging / f"{key}.interim.parquet", index=False)
                curated, report = ADAPTERS[key](raw, asset)
                curated = curated.assign(source_asset=key, source_version=asset["version"],
                                         source_sha256=manifest["sha256"])
                path = staging / f"{key}.parquet"
                curated.to_parquet(path, index=False)
                tables[key] = {"source": manifest, "rows": len(curated), "sha256": digest(path)}
                reports[key] = report
                LOG.info("Validated asset=%s raw_rows=%d processed_rows=%d", key, len(raw), len(curated))
            except (OSError, TypeError, ValueError, KeyError, IndexError, StopIteration, csv.Error) as error:
                failure_dir = root / "reports"
                failure_dir.mkdir(parents=True, exist_ok=True)
                write_json(failure_dir / f"{key}.failure.json",
                           {"asset": key, "version": asset["version"], "error": str(error)})
                raise ValueError(f"{key}: {error}") from error

        interim = root / "interim"
        processed = root / "processed"
        interim.mkdir(exist_ok=True)
        processed.mkdir(exist_ok=True)
        for key in tables:
            (staging / f"{key}.interim.parquet").replace(interim / f"{key}.parquet")
            (staging / f"{key}.parquet").replace(processed / f"{key}.parquet")
        write_json(staging / "quality.json", reports)
        write_json(staging / "release.json", {"pipeline_version": version, "datasets": tables})
        (staging / "quality.json").replace(processed / "quality.json")
        (staging / "release.json").replace(processed / "release.json")
    return processed


def read_release(processed):
    manifest = json.loads((processed / "release.json").read_text(encoding="utf-8"))
    frames = {}
    for key in sorted(manifest["datasets"]):
        record = manifest["datasets"][key]
        require(key in ADAPTERS, f"unknown release asset {key}")
        path = processed / f"{key}.parquet"
        # Hash the exact bytes that will be parsed, including during concurrent publication.
        contents = path.read_bytes()
        require(hashlib.sha256(contents).hexdigest() == record["sha256"], f"{key}: release checksum mismatch")
        frame = pd.read_parquet(BytesIO(contents))
        require(len(frame) == record["rows"], f"{key}: release row count mismatch")
        require(frame["source_asset"].eq(key).all()
                and frame["source_version"].eq(record["source"]["version"]).all()
                and frame["source_sha256"].eq(record["source"]["sha256"]).all(), f"{key}: bad lineage")
        frames[key] = frame
    return manifest, frames
