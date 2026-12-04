# CoreNex Phase 1 implementation report

**Date** — 4 December 2026. **Status** — Local implementation delivered. Phase acceptance is open.

## Acceptance

| Criterion | Result |
| --- | --- |
| A suitable and permitted posting source | The licensed Lynceus metadata release produced 786 India IT records. Jobspiq contributes 76 skill rows and 27 salary rows. Full descriptions and long-run comparable coverage remain acquisition priorities. |
| Reproducible SkillSpan access | Three pinned files are accessible under the local benchmark path. Validation found one orphan tag in test and recorded overlap diagnostics. The benchmark requires review before training. |
| Relevant taxonomy | O*NET 31.0 Software Skills and the ESCO v1.2.0 software developer resource are versioned. Full English ESCO is a Phase 2 prerequisite. |
| Labour and education research | PLFS, AISHE, NCS/NCO and NSQF/NQR were reviewed. The registry keeps official tables out of ingestion until exact files and intended uses are cleared. |
| Traceable cleaning and validation | Immutable input manifests, row reconciliation, Parquet release hashes, automated validation, and quality reports are present. |
| PostgreSQL and orchestration | Migrations, release load, replay and integrity checks passed. The Prefect workflow completed with database load on all five public assets. |
| DVC and DagsHub | A fresh clone pulled from a local DVC remote, reproduced the lock and passed all 17 tests. DagsHub is configured. Its authenticated DVC and MLflow transfer gate is open. |
| Test suite and documentation | 17 tests passed. Setup, source, licence, schema, and limits are documented. |

## Verification record

Commands exercised include `python -m pip check`, `python -m corenex.ingestion acquire`, `python -m corenex.ingestion benchmark`, `python -m corenex.ingestion migrate`, `python -m corenex.ingestion load`, `python -m corenex.ingestion flow --with-db`, `python -m corenex.ingestion track`, `dvc add data/raw/approved`, `dvc repro`, `dvc push -r phase1-smoke`, `dvc pull -r phase1-smoke`, `dvc status`, `dvc status -c -r dagshub`, Git remote read checks, and `python -m pytest -q`. Exact outcomes and quality counts are in the [testing report](../TESTING_REPORT.md).

The [source registry](../config/phase1.toml) records exact versions. The raw DVC directory hash is `3e7169862813bfed7a3ebd3b278e5805.dir`. PostgreSQL loaded release `68be02aa4770fa27b3d4408756069ee0ffa8f5ed4bb9e9e45103c073082fa9a7`. Phase 1 created only data artifacts and preparation tracking runs.

## Delivered files

- Acquisition, parsing, source adapters, validators, database loading, orchestration, and tracking are under [corenex/ingestion](../corenex/ingestion).
- PostgreSQL migration scripts are under [migrations](../migrations). Database and dataset contracts are in the [data dictionary](../DATA_DICTIONARY.md).
- Reproduction uses the [DVC stage](../dvc.yaml), [DVC lock](../dvc.lock), [approved raw pointer](../data/raw/approved.dvc), [DagsHub config](../.dvc/config), [Phase 1 lock](../requirements-phase1.txt) and [dependency inputs](../requirements-phase1.in). Workspace and DVC ignore rules exclude local benchmark and private data.
- [Tests](../tests) cover source acquisition, formats, cleanup, validation, DVC configuration, Parquet integrity and PostgreSQL replay.
- The documentation set includes [setup](../PIPELINE_DOCUMENTATION.md), [architecture](../PROJECT_ARCHITECTURE.md), [status](../PROJECT_STATUS.md), [catalogue](../DATASET_CATALOG.md), [licences](../DATA_LICENSES.md), [source investigation](../DATA_SOURCE_RESEARCH.md), [run log](../EXPERIMENT_LOG.md), [limitations](../KNOWN_LIMITATIONS.md), and [changelog](../CHANGELOG.md).

## Remaining actions

Configure DagsHub contributor credentials and verify visibility, then test real DVC push/pull and remote MLflow access. Review the inherited prototype's lineage before any new external copy of Git history. Review the SkillSpan and taxonomy evidence, then obtain permissioned India IT text for Phase 2. [Project gate checklist](PHASE1_CHECKLIST.md)
