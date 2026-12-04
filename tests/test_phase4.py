import hashlib
import json
from datetime import date
from types import SimpleNamespace
from uuid import uuid4
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from corenex.supply.curriculum import Decision, Document, analyze, coverage, extract_lines, sections
from corenex.supply.estimate import Band, SupplyInput, UNIT, compare, estimate_supply, sgi
from corenex.supply.learner import Batch, summarize
from corenex.supply.pipeline import TARGET, build
from corenex.supply.recommend import emerging, ranked, recommendation
from corenex.supply.service import create_app

AS_OF = date(2026, 10, 1)
SKILL = "https://example.org/skill"
FILTER = {"geography": "IN-KA", "occupation": "software", "month": "2026-12-01", "horizon": 3,
          "taxonomy": "v1", "crosswalk": "entry-v1"}


def fixture_inputs():
    common = {"geography": "IN-KA", "occupation": "software", "taxonomy_version": "v1", "month": "2026-12-01",
              "skill_id": SKILL, "crosswalk_version": "entry-v1", "population": "entry_level_new_entrants",
              "available_on": "2026-09-20", "evidence_ref": "fixture-research"}
    supply = {**common, "source_version": "assessment-1", "assessment_end": "2026-08-31", "deduplicated": True,
              "cohort_complete": True, "method": "representative_assessment_of_available_entrants",
              "strata": [{"id": "part-a", "available_people": {"point": 100, "low": 98, "high": 102},
                          "assessed": 400, "passed": 160}]}
    calibration = {**common, "source_version": "calibration-1", "posting_source_version": "posting-1",
                   "observed_through": "2026-08-31", "estimated_eligible_postings": {"low": 195, "point": 200, "high": 205},
                   "entrant_seats_per_matching_posting": {"low": .98, "point": 1, "high": 1.02},
                   "audited_matching_postings": 80, "method": "audited_entry_level_seats_per_skill_matching_posting"}
    data = {"status": "available", "model": "fixture-naive", "model_version": "fixture-abc",
            "forecast": [{"month": f"2026-{month}-01", "share": .4} for month in (10, 11, 12)],
            "end_horizon_interval": [.38, .42]}
    series = {"key": {"skill_id": SKILL, "geography": "IN-KA", "occupation": "software"},
              "history": [{"share": .25, "available_on": f"2026-0{month}-01", "mentions": 50} for month in range(1, 8)],
              "horizons": {"3": data}, "diagnostics": {"emerging": True}}
    forecast = {"pipeline_version": "phase3-monthly-v1", "target": TARGET, "as_of": AS_OF.isoformat(),
                "source": {"taxonomy_version": "v1", "source_version": "posting-1", "rights_ref": "fixture-forecast"},
                "series": [series]}
    return supply, calibration, forecast


def write_bundle(root, supply, calibration, forecast):
    files = {"supply.jsonl": json.dumps(supply), "calibration.jsonl": json.dumps(calibration)}
    if forecast is not None:
        files["forecast.json"] = json.dumps(forecast)
    hashes = {}
    for name, content in files.items():
        raw = content.encode()
        (root / name).write_bytes(raw)
        hashes[name] = hashlib.sha256(raw).hexdigest()
    (root / "manifest.json").write_text(json.dumps({"release_version": "fixture-1", "aggregate_only": True,
                                                    "scope": "india_it_aggregate_evidence", "analysis_approved": True,
                                                    "rights_ref": "fixture-rights", "hashes": hashes}), encoding="utf-8")


@pytest.mark.parametrize(("demand", "supply", "expected"), [(80, 40, 1 / 3), (40, 80, -1 / 3), (4, 4, 0),
                         (1, 0, 1), (0, 1, -1), (0, 0, None), (None, 3, None), (1e308, 1e308, 0)])
def test_sgi_manual_cases(demand, supply, expected):
    assert sgi(demand, supply) == (None if expected is None else pytest.approx(expected))


def test_sgi_rejects_mixed_units_invalid_values_and_invalid_bands():
    with pytest.raises(ValueError, match="comparable"):
        sgi(.5, 10, "posting_share", UNIT)
    for bad in (-1, True, float("inf"), float("nan")):
        with pytest.raises(ValueError):
            sgi(bad, 10)
    with pytest.raises(ValidationError):
        Band(low=1, point=12, high=2)
    with pytest.raises(ValidationError):
        Band(low=False, point=1, high=2)


def test_pipeline_joins_only_aligned_and_supported_forecasts(tmp_path):
    supply, cal, forecast = fixture_inputs()
    write_bundle(tmp_path, supply, cal, forecast)
    output = build(tmp_path, AS_OF, 3)
    row = output["rows"][0]
    assert row["demand"]["point"] == pytest.approx(80)
    assert row["supply"]["point"] == pytest.approx(40)
    assert row["gap"]["sgi"] == pytest.approx(1 / 3)
    assert row["gap"]["classification"] == "shortage"
    assert ranked(output["rows"], "shortage") == emerging(output["rows"]) == [row]
    student = recommendation(row, "student", {SKILL: {"prerequisites": ["intro"], "evidence": ["catalog"]}})
    assert student["learning_sequence"] == ["intro", SKILL]
    assert student["growth_share_points"] == pytest.approx(15)
    assert student["evidence"] == ["fixture-forecast", "fixture-research", "catalog"]


@pytest.mark.parametrize("change", ["low_volume", "cutoff", "month", "taxonomy", "interval", "phase3_missing"])
def test_gap_abstains_when_a_required_input_is_missing_or_misaligned(tmp_path, change):
    supply, cal, forecast = fixture_inputs()
    if change == "low_volume":
        cal["audited_matching_postings"] = 2
    if change == "cutoff":
        cal["available_on"] = "2026-11-01"
    if change == "month":
        forecast["series"][0]["horizons"]["3"]["forecast"][-1]["month"] = "2027-01-01"
    if change == "taxonomy":
        forecast["source"]["taxonomy_version"] = "another"
    if change == "interval":
        forecast["series"][0]["horizons"]["3"]["end_horizon_interval"] = None
    if change == "phase3_missing":
        forecast = None
    write_bundle(tmp_path, supply, cal, forecast)
    row = build(tmp_path, AS_OF, 3)["rows"][0]
    assert row["supply"]["status"] == "available"
    assert row["gap"]["status"] == "insufficient_evidence" and row["gap"]["sgi"] is None


def test_supply_alternative_and_scenario_sensitivity():
    supply, _, _ = fixture_inputs()
    supply["strata"] = [{"id": "a", "available_people": {"low": 10, "point": 10, "high": 10},
                         "assessed": 100, "passed": 100},
                        {"id": "b", "available_people": {"low": 90, "point": 90, "high": 90},
                         "assessed": 100, "passed": 0}]
    estimate = estimate_supply(SupplyInput.model_validate(supply), AS_OF)
    assert estimate["point"] == 10 and estimate["alternative_pooled"] == 50
    outcome = compare({"status": "available", "unit": UNIT, "low": 35, "point": 40, "high": 45}, estimate)
    assert outcome["classification"] == "uncertain" and outcome["sensitivity"]["pooled_sgi"] < 0
    supply["strata"][1]["assessed"] = 4
    assert estimate_supply(SupplyInput.model_validate(supply), AS_OF)["status"] == "insufficient_evidence"


def test_fingerprints_and_privacy_fields_fail_closed(tmp_path):
    supply, cal, forecast = fixture_inputs()
    write_bundle(tmp_path, supply, cal, forecast)
    (tmp_path / "supply.jsonl").write_text("{}")
    with pytest.raises(ValueError, match="checksum mismatch"):
        build(tmp_path, AS_OF, 3)
    supply["email"] = "private-field"
    write_bundle(tmp_path, supply, cal, forecast)
    with pytest.raises(ValidationError):
        build(tmp_path, AS_OF, 3)


def test_syllabi_extract_course_units_and_outcomes_while_skipping_prerequisites(tmp_path):
    source = "Course Plan\nUnit 1: SQL\nLearning Outcomes\nWrite queries\nPrerequisites: private note"
    file = tmp_path / "outline.docx"
    with ZipFile(file, "w") as archive:
        paragraphs = "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in source.splitlines())
        archive.writestr("word/document.xml", f'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{paragraphs}</w:body></w:document>')
    assert sections(extract_lines(file)) == [{"page": None, "unit": "Unit 1", "role": "topic", "text": "SQL"},
                                           {"page": None, "unit": "Unit 1", "role": "outcome", "text": "Write queries"}]


def test_curriculum_mapping_review_controls_coverage(tmp_path):
    raw = b"Course Plan\nUnit 1: SQL"
    (tmp_path / "outline.txt").write_bytes(raw)
    manifest = Document(document_id="sample", institution="Example", academic_year="2026-27", course_id="cs1",
                        course_title="Example", course_scope="outline", filename="outline.txt",
                        sha256=hashlib.sha256(raw).hexdigest(), url="https://example.org/outline",
                        licence="fixture", attribution="fixture", rights_ref="fixture", analysis_approved=True)

    class Candidate:
        def model_dump(self):
            return {"taxonomy_id": SKILL, "canonical_name": "SQL", "score": .78}

    skill = SimpleNamespace(mapping_status="ambiguous", phrase="SQL", review_reason="ambiguous",
                            alternatives=[Candidate()], extraction_confidence=.61)
    engine = SimpleNamespace(extract=lambda _: SimpleNamespace(skills=[skill]), version="fake",
                             linker=SimpleNamespace(source={"version": "v1"}))
    report, review = analyze(tmp_path, [manifest], engine)
    assert coverage(report)[0]["skills"] == []
    assert report["documents"][0]["unresolved_mentions"] == 1
    approved = Decision(review_id=review[0]["review_id"], reviewer_ref="test", rationale="manual fixture check",
                        action="accept", skill_id=SKILL)
    report, _ = analyze(tmp_path, [manifest], engine, [approved])
    assert coverage(report)[0]["skills"][0]["reviewed_course_fraction"] == 1
    assert report["documents"][0]["skills"][0]["occurrences"][0]["adjudication"] == "manual_accept"


def test_learner_cells_and_complements_are_suppressed():
    pytest.importorskip("faiss")
    cohort = [{"subject_token": uuid4(), "consented": True, "withdrawn": False, "consent_valid_through": "2027-01-01",
               "skill_tags": ["sql", "all"] if index < 20 else ["all"]} for index in range(42)]
    cohort[-1]["withdrawn"] = True
    batch = Batch(version="t1", cohort="fixed", consent_scope="core_nex_aggregate_only", retention_until="2027-01-01",
                  approved=True, records=cohort)
    linker = SimpleNamespace(source={"version": "v1"}, threshold=.8, margin=.1,
                             candidates=lambda phrases: [[{"taxonomy_id": p, "method": "exact_or_alias", "score": 1}]
                                                         for p in phrases])
    result = summarize(batch, AS_OF, linker, {"sql": SKILL, "all": "other"})
    assert result["cohort_size"] == 41
    assert result["skills"] == [{"skill_id": SKILL, "count": 20}]
    assert "subject_token" not in json.dumps(result)
    batch.retention_until = date(2026, 1, 1)
    with pytest.raises(ValueError, match="expired"):
        summarize(batch, AS_OF, linker, {})


def test_aggregate_api_handles_missing_inputs_and_all_audiences(tmp_path, monkeypatch):
    supply, cal, forecast = fixture_inputs()
    write_bundle(tmp_path, supply, cal, forecast)
    output = build(tmp_path, AS_OF, 3)
    programme = {"institution": "Fixture", "academic_year": "2026-27", "reviewed_complete_curriculum": True,
                 "skills": [], "evidence": ["https://example.org/fixture-curriculum"], "taxonomy_version": "v1",
                 "curriculum_version": "fixture-curriculum-v1",
                 "geography": "IN-KA", "occupation": "software", "valid_from": "2026-06-01", "valid_through": "2027-05-31"}
    catalog = tmp_path / "curriculum.json"
    catalog.write_text(json.dumps([programme]), encoding="utf-8")
    monkeypatch.setenv("CORENEX_CURRICULUM_CATALOG", str(catalog))
    with TestClient(create_app(output, {}, [])) as client:
        for path in ("/v1/gaps/rankings/shortage", "/v1/gaps/emerging", "/v1/recommendations/students", "/v1/policy/regions"):
            assert client.get(path, params=FILTER).json()["items"][0]["skill_id"] == SKILL
        institutional = client.get("/v1/recommendations/institutions", params={**FILTER, "institution": "Fixture",
                                                                                "academic_year": "2026-27"})
        assert "https://example.org/fixture-curriculum" in institutional.json()["items"][0]["evidence"]
        query = {**FILTER, "skill_id": SKILL}
        assert client.get("/v1/supply/estimates", params=query).json()["items"][0]["point"] == 40
        assert client.get("/v1/gaps", params=query).json()["items"][0]["gap"]["sgi"] == pytest.approx(1 / 3)
        assert client.get("/v1/gaps", params={**query, "month": "2026-12-02"}).status_code == 422
        assert client.get("/v1/gaps", params={**query, "horizon": 5}).status_code == 422
        assert client.get("/v1/gaps", params={**query, "geography": "ALL"}).json()["status"] == "insufficient_evidence"
        assert client.get("/v1/supply/readiness").json()["loaded_skill_gaps"] == 1
