"""Acquire pinned inputs and preserve their original bytes."""

import hashlib
import json
import logging
import os
import re
import shutil
import tempfile
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

LOG = logging.getLogger(__name__)
MAX_BYTES = 128 * 1024 * 1024


def read_registry(path: Path):
    config = tomllib.loads(path.read_text(encoding="utf-8"))
    ids = [asset["id"] for asset in config["assets"]]
    if len(ids) != len(set(ids)) or any(not re.fullmatch(r"[a-z0-9_]+", key) for key in ids):
        raise ValueError("Asset IDs must be unique lowercase identifiers")
    return config


def digest(path: Path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def write_json(path: Path, record):
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                    encoding="utf-8")


def http_session():
    policy = Retry(total=4, backoff_factor=0.5, allowed_methods={"GET"},
                   status_forcelist=(408, 429, 500, 502, 503, 504),
                   respect_retry_after_header=True)
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=policy))
    return session


def approved_assets(config, group):
    decision = {"public": "approved", "benchmark": "benchmark_local"}[group]
    return [asset for asset in config["assets"] if asset["decision"] == decision]


def asset_filename(asset):
    url = urlsplit(asset["url"])
    name = unquote(url.path.rsplit("/", 1)[-1])
    if url.scheme != "https" or not name or Path(name).name != name or name in {".", ".."}:
        raise ValueError(f"{asset['id']}: expected HTTPS and a safe original filename")
    return name


def verify_snapshot(asset, destination):
    path = destination / asset_filename(asset)
    manifest = json.loads((destination / "manifest.json").read_text(encoding="utf-8"))
    for field in ("id", "version", "url", "format", "licence", "decision"):
        if manifest[field] != asset[field]:
            raise ValueError(f"{asset['id']}: immutable snapshot metadata differs at {field}")
    if (manifest["filename"] != path.name or manifest["bytes"] != path.stat().st_size
            or manifest["sha256"] != digest(path)):
        raise ValueError(f"{asset['id']}: raw snapshot integrity check failed")
    return path, manifest


def acquire_asset(session, asset, raw_root):
    if asset["decision"] not in {"approved", "benchmark_local"}:
        raise PermissionError(f"{asset['id']}: acquisition is not approved")
    filename = asset_filename(asset)
    # Release hash prevents two independent upstream versions from sharing an immutable path.
    release = hashlib.sha256(asset["version"].encode()).hexdigest()[:20]
    parent = raw_root / asset["id"]
    destination = parent / release
    if destination.exists():
        return verify_snapshot(asset, destination)
    parent.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix=".download-", dir=parent))
    try:
        payload = directory / filename
        with session.get(asset["url"], stream=True, timeout=(10, 60)) as response:
            response.raise_for_status()
            content_type = response.headers.get("Content-Type", "").lower()
            if "text/html" in content_type:
                raise ValueError("expected a dataset file, received an HTML page")
            size = 0
            with payload.open("xb") as output:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise ValueError("input exceeds acquisition size limit")
                    output.write(chunk)
        if not size:
            raise ValueError("empty upstream file")
        manifest = dict(asset, filename=filename, bytes=size, sha256=digest(payload),
                        acquired_at=datetime.now(timezone.utc).isoformat())
        write_json(directory / "manifest.json", manifest)
        # Rename complete directory into place. A concurrent acquisition is verified below.
        try:
            os.rename(directory, destination)
        except OSError:
            if not destination.is_dir():
                raise
        LOG.info("Acquired asset=%s version=%s bytes=%d time=%s", asset["id"],
                 asset["version"], size, manifest["acquired_at"])
        return verify_snapshot(asset, destination)
    except requests.RequestException as error:
        status = error.response.status_code if error.response is not None else "unavailable"
        raise RuntimeError(f"{asset['id']}: acquisition failed ({status})") from None
    finally:
        shutil.rmtree(directory, ignore_errors=True)


def snapshot(asset, raw_root):
    release = hashlib.sha256(asset["version"].encode()).hexdigest()[:20]
    return verify_snapshot(asset, raw_root / asset["id"] / release)
