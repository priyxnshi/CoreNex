# Phase 4 runbook

The Windows commands run from CoreNex with Python 3.13. Reuse the Phase 2 CPU environment or install the Phase 4 requirements in a separate one. Retrieve the Phase 2 taxonomy and Phase 3 public evidence through DVC, with access configured as in the Phase 1 runbook. Pull the generated approved Phase 4 evidence with `dvc pull -r dagshub data/phase4-public.dvc`.

```powershell
py -3.13 -m venv .venv-phase4
$python = '.\.venv-phase4\Scripts\python.exe'
& $python -m pip install -r requirements-phase4.txt
& $python -m pytest -q tests/test_phase4.py

$pilot = 'data/phase4-local/iisc-pilot'
New-Item -ItemType Directory -Force -Path $pilot | Out-Null
Invoke-WebRequest -Uri 'https://cds.iisc.ac.in/wp-content/uploads/DS286.AUG2016.L1.Introduction.pdf' -OutFile (Join-Path $pilot 'DS286.pdf')
$env:CORENEX_EXTRACTOR = 'dictionary'
& $python -m corenex.supply.curriculum config/phase4-curriculum-pilot.json --asset-dir $pilot
& $python -m corenex.supply.evidence --as-of 2026-12-05
& $python -m uvicorn corenex.supply.service:app --host 127.0.0.1 --port 8012
```

The pinned curriculum manifest validates source rights, version, institution, academic year, file SHA-256 and pages. PDF text, DOCX paragraphs including table cells, UTF-8 text and Markdown are supported. Scanned sources require reviewed OCR. Verify extracted page sections against the document before treating them as a full curriculum. The parser selects recognized units, topics and outcomes and skips recognized prerequisite or reference sections. The model reads the approved text in memory. The local review file records ambiguous and unmatched items. Give it to the approved reviewer and rerun with `--decisions` alongside the manifest. A decision includes `review_id`, `reviewer_ref`, `rationale`, `action` (`accept` or `dismiss`) and `skill_id` for acceptance. A fresh model, taxonomy or file can invalidate prior decisions. Public pilot output excludes the reviewer queue and raw files. `--track` on the evidence command uploads only the public readiness record to an explicitly configured MLflow URI.

## Comparable aggregate bundle

Use a controlled path and register a versioned rights decision. The bundle contains `manifest.json` with `release_version`, `scope` set to `india_it_aggregate_evidence`, `aggregate_only` and `analysis_approved` set to true, `rights_ref`, and `hashes` mapping each exact filename below to its SHA-256. Require the approved sources to measure matched coverage of the entrant market and supply. A source could meet its own criteria and still be unsuitable for comparing both sides.

| File | Required contract |
| --- | --- |
| `supply.jsonl`, `calibration.jsonl` | Every row identifies `skill_id`, `geography`, `occupation`, first-of-month `month`, `taxonomy_version`, `crosswalk_version`, `population` (`entry_level_new_entrants`), `available_on`, `source_version`, `evidence_ref`, and a method string. A geography of `ALL` means the explicitly scoped India total. An occupation of `ALL` is a documented India IT cohort total. |
| `supply.jsonl` | Method `representative_assessment_of_available_entrants`, `assessment_end`, `cohort_complete=true`, and `deduplicated=true`. `strata` is a list of disjoint strata with `id`, `available_people` (`low`, `point`, `high`), `assessed`, and `passed`. Provide weighted-representativeness evidence where needed and use disjoint strata with unweighted counts suitable for the Wilson calculation. |
| `calibration.jsonl` | Method `audited_entry_level_seats_per_skill_matching_posting`, `posting_source_version`, `observed_through`, `estimated_eligible_postings` and `entrant_seats_per_matching_posting` (`low`, `point`, `high`), and `audited_matching_postings`. These fields refer to the same posting cohort and skill as the forecast. |
| `forecast.json` | The versioned Phase 3 forecast artifact for the same cutoff. The last forecast month at the requested horizon is the comparison month. The artifact must carry the model version and end-horizon interval. Omit this input to build and inspect supply estimates alone. |
| `guidance.json` | Optional taxonomy-version object keyed by standardized skill ID. Each entry carries `label`, `why_it_matters`, an ordered `prerequisites` list, `resources` with `title`, HTTPS `url` and `verified_on`, and an `evidence` list. A source-checked C++ example is available in `config/phase4-guidance.json` and can be supplied with its SHA-256. |

```powershell
& $python -m corenex.supply.pipeline 'C:\approved\phase4-aggregate' --as-of 2026-10-01 --horizon 3
$env:CORENEX_GAP_RELEASE = (Resolve-Path 'data/phase4-local/gap-release.json').Path
& $python -m uvicorn corenex.supply.service:app --host 127.0.0.1 --port 8012
```

For institution recommendations, point `CORENEX_CURRICULUM_CATALOG` to the approved complete reviewed curriculum JSON catalog. Supply one reviewed record per institution and year with `institution`, `academic_year`, `curriculum_version`, `reviewed_complete_curriculum=true`, `geography`, `occupation`, `taxonomy_version`, ISO `valid_from` and `valid_through`, a `skills` list of `skill_id` and `label` objects, and the `evidence` URL list. Exposure-only pilot records are safe for the curriculum endpoint and are excluded from institutional gap recommendations.

## Learner privacy

This release processes structured, consented skills tags in an access-controlled local batch. An institution's authorized steward must obtain explicit consent, manage identities and withdrawals, and produce a copy with only random per-cohort UUIDv4 tokens and tags selected from the approved non-sensitive vocabulary. Strip all resume text, direct identifiers, links and free-form fields at the collection stage. The adapter consumes no resume documents, removes expired and withdrawn consent before counting, maps tags using the pinned taxonomy, deduplicates people and skills, and suppresses cells and complements under 20. The fixed-release process leaves raw resumes with the originating steward. There is no learner-data endpoint. Avoid intersecting cohorts and repeated releases that enable differencing.

For lawful processing, run `python -m corenex.supply.learner <private-batch.json> <approved-vocabulary.json> --as-of <date>`. Provide `version`, `cohort`, `consent_scope=core_nex_aggregate_only`, `retention_until`, `approved`, and `records` with `subject_token`, `consented`, `withdrawn`, `consent_valid_through`, `skill_tags`. The vocabulary maps short tag codes to reviewed phrases. Keep both the batch and its aggregates in restricted storage with steward and analyst access controls. If a person withdraws, regenerate any permitted aggregate from the updated batch. At retention expiry, the steward deletes restricted inputs, derived batches, temporary outputs and managed backups under the institution's policy. The adapter refuses expired batches. `data/phase4-local` is excluded from Git and DVC. MLflow audit logs contain counts about public curriculum/readiness only.
