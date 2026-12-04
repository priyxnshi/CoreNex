import json
import shutil
from pathlib import Path
from unittest.mock import MagicMock, Mock

import pandas as pd
import pytest
import requests
from openpyxl import Workbook

from corenex.ingestion.acquisition import acquire_asset, http_session, read_registry
from corenex.ingestion.formats import read_table
from corenex.ingestion.jobspiq import ingest as ingest_jobspiq
from corenex.ingestion.pipeline import build, read_release
from corenex.ingestion.postings import clean_text, ingest as ingest_postings, is_india_location, location
from corenex.ingestion.skillspan import ingest as ingest_skillspan

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def asset():
    return {"id": "jobspiq_skills", "url": "https://example.org/names.csv", "format": "csv",
            "version": "2026-12-01@pin", "licence": "CC-BY-4.0", "decision": "approved"}


def response_for(payload=b"name\nTest\n"):
    response = Mock()
    response.headers = {"Content-Type": "text/csv"}
    response.iter_content.return_value = iter([payload])
    session = MagicMock()
    session.get.return_value.__enter__.return_value = response
    return session


def test_acquisition_immutability(asset, tmp_path):
    session = response_for()
    path, first = acquire_asset(session, asset, tmp_path)
    assert first["filename"] == "names.csv"
    assert first["url"] == asset["url"]
    assert first["acquired_at"]
    assert first["sha256"]
    assert acquire_asset(session, asset, tmp_path) == (path, first)
    assert session.get.call_count == 1
    path.write_bytes(b"corruption")
    with pytest.raises(ValueError, match="integrity"):
        acquire_asset(session, asset, tmp_path)


def test_acquisition_failure_and_retry_policy(asset, tmp_path):
    session = Mock()
    session.get.side_effect = requests.ConnectionError("unreachable")
    with pytest.raises(RuntimeError, match="unavailable"):
        acquire_asset(session, asset, tmp_path)
    assert not list(tmp_path.rglob("manifest.json"))
    with http_session() as client:
        retry = client.get_adapter("https://example.org").max_retries
        assert retry.total == 4 and 429 in retry.status_forcelist and retry.respect_retry_after_header
    with pytest.raises(PermissionError):
        acquire_asset(session, dict(asset, decision="hold"), tmp_path)


@pytest.mark.parametrize(("format_name", "payload"), [
    ("csv", "field\nvalue\n"),
    ("json", '[{"field": "value"}]'),
    ("jsonl", '{"field": "value"}\n'),
    ("api_json", '{"results": [{"field": "value"}]}'),
])
def test_read_table(tmp_path, format_name, payload):
    source = tmp_path / "data"
    source.write_text(payload, encoding="utf-8")
    assert read_table(source, format_name).to_dict("records") == [{"field": "value"}]


def test_excel_and_parquet(tmp_path):
    book = Workbook()
    book.active.append(["field"])
    book.active.append(["value"])
    source = tmp_path / "source.xlsx"
    book.save(source)
    frame = read_table(source, "excel")
    assert frame.to_dict("records") == [{"field": "value"}]
    result = tmp_path / "result.parquet"
    frame.to_parquet(result)
    pd.testing.assert_frame_equal(frame, read_table(result, "parquet"), check_dtype=False)


def test_malformed_csv(tmp_path):
    source = tmp_path / "bad.csv"
    source.write_text("name\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="field count"):
        read_table(source, "csv")


def test_jobspiq_checks(asset):
    row = dict(rank="1", skill="C++", active_jobs="10", share_of_tech_jobs_pct="0.3",
               page_url="https://jobspiq.in", as_of="2026-12-01", window_days="30", attribution="Jobspiq")
    result, report = ingest_jobspiq(pd.DataFrame([row]), asset)
    assert result.iloc[0]["active_jobs"] == 10
    assert report["rows"] == 1
    with pytest.raises(ValueError, match="invalid posting share"):
        ingest_jobspiq(pd.DataFrame([dict(row, share_of_tech_jobs_pct="101")]), asset)
    with pytest.raises(ValueError, match="duplicate"):
        ingest_jobspiq(pd.DataFrame([row, row]), asset)
    with pytest.raises(ValueError, match="observation date"):
        ingest_jobspiq(pd.DataFrame([dict(row, as_of="2026-02-30")]), asset)


def test_cleaning_preserves_punctuation():
    assert clean_text("<p>C++ &amp; .NET</p><script>ignore</script><p>C#</p>") == "C++ & .NET C#"
    assert clean_text("a < b &gt; c") == "a < b > c"
    assert location("Bangalore, IN") == ("Bengaluru", "IN-KA")
    assert location("Bengaluru, India; Singapore") == (None, None)
    assert not is_india_location("Indianapolis, IN")


def test_posting_scope_reconciliation():
    row = dict(title="Software Engineer C++", company="Firm", location="Bangalore, IN",
               remote="false", posted="2026-09-30")
    rows = [row, row, dict(row, title="Software Engineer C++ II"),
            dict(row, location="London, GB"), dict(row, posted="")]
    result, report = ingest_postings(pd.DataFrame(rows), {"version": "pin", "snapshot_date": "2026-10-05"})
    assert len(result) == 3
    assert report["duplicates"] == [2]
    assert report["scope"]["out_of_scope"] == 1
    assert report["processed_missing_dates"] == 1
    assert result["source_posting_id"].is_unique
    assert "description" not in result
    assert report["near_duplicate_pairs"] == [(1, 3)]


def test_invalid_posting_date_stops_bad_release():
    row = dict(title="QA Engineer", company="Firm", location="Bangalore, IN", remote="true",
               posted="2026-11-30")
    with pytest.raises(ValueError, match="2% invalid"):
        ingest_postings(pd.DataFrame([row]), {"version": "pin", "snapshot_date": "2026-10-05"})


def test_skillspan_bad_tag():
    row = dict(idx=1, tokens=["Test"], tags_skill=["X"], tags_knowledge=["O"], source="tech")
    with pytest.raises(ValueError, match="invalid BIO"):
        ingest_skillspan(pd.DataFrame([row]), {"id": "skillspan_train"})


def test_dvc_configuration():
    config = read_registry(ROOT / "config" / "phase1.toml")
    assert {a["decision"] for a in config["assets"]} == {"approved", "benchmark_local"}
    stage = (ROOT / "dvc.yaml").read_text()
    assert "data/raw/approved" in stage
    assert "data/raw/benchmark" not in stage
    assert "data/restricted" not in stage


def test_build_validates_before_publishing(asset, tmp_path):
    root = tmp_path / "data"
    config = tmp_path / "sources.toml"
    config.write_text(
        '[pipeline]\nversion = "test"\n\n[[assets]]\n'
        + "\n".join(f"{key} = {json.dumps(value)}" for key, value in asset.items()),
        encoding="utf-8",
    )
    header = b"rank,skill,active_jobs,share_of_tech_jobs_pct,page_url,as_of,window_days,attribution\n"
    valid = b"1,Python,10,20,https://example.org,2026-12-01,30,Jobspiq\n"
    target = root / "raw" / "approved"
    acquire_asset(response_for(header + valid), asset, target)
    processed = build(config, root)
    manifest, tables = read_release(processed)
    assert len(tables["jobspiq_skills"]) == manifest["datasets"]["jobspiq_skills"]["rows"] == 1
    assert (root / "interim" / "jobspiq_skills.parquet").is_file()

    new_asset = dict(asset, version="2026-12-01@new")
    acquire_asset(response_for(header + valid.replace(b",20,", b",110,")), new_asset, target)
    config.write_text(config.read_text().replace(asset["version"], new_asset["version"]), encoding="utf-8")
    with pytest.raises(ValueError, match="invalid posting share"):
        build(config, root)
    assert read_release(processed)[0] == manifest
    assert (root / "reports" / "jobspiq_skills.failure.json").is_file()


def test_real_release_integrity(tmp_path):
    source = ROOT / "data" / "processed"
    if not (source / "release.json").exists():
        pytest.skip("real pinned release is not built")
    shutil.copytree(source, tmp_path / "release")
    target = tmp_path / "release"
    manifest, tables = read_release(target)
    assert set(tables) == set(manifest["datasets"])
    assert len(tables["jobspiq_skills"]) == 76
    assert len(tables["lynceus_jobs"]) > 0
    raw_metadata = json.loads((target / "release.json").read_text(encoding="utf-8"))
    assert raw_metadata["datasets"]["lynceus_jobs"]["source"]["filename"] == "jobs.csv"
    with (target / "lynceus_jobs.parquet").open("ab") as output:
        output.write(b"corruption")
    with pytest.raises(ValueError, match="checksum"):
        read_release(target)
