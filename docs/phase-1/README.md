# Phase 1 · Data foundation

Phase 1 builds a reproducible warehouse from approved India IT job-market data and occupation references. It preserves original source versions and file hashes, then validates and loads curated tables into PostgreSQL. A published release can be checked against its recorded inputs and outputs.

## Inputs and outputs

| Input | Published evidence |
| --- | --- |
| Lynceus | 786 India IT listing metadata records from a pinned inventory. Some records lack usable dates or locations, and the source does not supply descriptions. |
| Jobspiq | 76 skill rows and 27 salary rows from the 1 December 2026 release, with rolling-window definitions and provider attribution. |
| ESCO v1.2.0 | 108 skills linked to the software-developer occupation. |
| O*NET 31.0 | 31,821 software-related links used as reference data. |

The flow acquires approved inputs and verifies checksums, normalizes posting fields, records duplicates and missing values, writes versioned Parquet and quality outputs, and transactionally loads the `core` and `analytics` schemas. The warehouse retains release and per-asset provenance. DVC tracks approved raw files and the `phase1_prepare` stage. Restricted sources stay outside the shared cache.

## Run and verify

Run from the repository root in PowerShell. Configure the owner database connection and DagsHub access using the pipeline runbook first.

```powershell
& .\scripts\phase1.ps1 Setup
& .\scripts\phase1.ps1 Data
& .\scripts\phase1.ps1 Database
& .\scripts\phase1.ps1 Verify
```

`Database` applies versioned migrations and loads the validated release. `Verify` runs the Phase 1 checks. `Benchmark` separately inspects SkillSpan and can report source-label anomalies. Review the published validation report for missing dates, unresolved locations, near duplicates and the upstream label issue.

## Acceptance and handoff

The published warehouse, Prefect flow, DVC restoration and PostgreSQL replay were verified. The listing inventory supports source coverage and title-based sampling. Its missing job descriptions and limited historical coverage leave India skill extraction and longitudinal forecasting to separately approved sources. Phase 2 uses the warehouse references and Phase 3 uses the provenance and observation boundaries.

[Pipeline runbook](../../PIPELINE_DOCUMENTATION.md) · [Phase 1 report](../PHASE1_REPORT.md) · [Data dictionary](../../DATA_DICTIONARY.md) · [Phase 1 GitHub branch](https://github.com/priyxnshi/CoreNex/tree/codex/phase-1-data-foundation) · [DagsHub MLflow run](https://dagshub.com/priyxnshi/CoreNex.mlflow/#/experiments/0/runs/063de250620d487684c819c25a38eb6c)
