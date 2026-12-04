# Phase 3 forecasting runbook

Run from the CoreNex repository in PowerShell with Python 3.13. Retrieve the Phase 1 approved DVC outputs before rebuilding the evidence. `scripts/connect-dagshub.py` documents the authenticated verification path and the Phase 1 runbook describes DVC setup.

```powershell
py -3.13 -m venv .venv-phase3
$python = '.\.venv-phase3\Scripts\python.exe'
& $python -m pip install -r requirements-phase3.txt
& $python -m corenex.forecasting.evidence
& $python -m pytest -q tests/test_phase3.py
& $python -m uvicorn corenex.forecasting.service:app --host 127.0.0.1 --port 8011
```

The evidence command writes `data/phase3-public/readiness.json`, `jobspiq-descriptive.csv` and `jobspiq-snapshots.html`. `--track` writes only the public audit to a configured MLflow server. Pull the versioned evidence directly with `dvc pull -r dagshub data/phase3-public.dvc data/raw/phase3-jobspiq.dvc` once access is configured. The forecast API exposes the coverage report and returns `insufficient_history` for real-market forecasts in this release. Use the optional CPU Torch environment for the LSTM fixture or `--model lstm`.

## Approved input bundle

Place the bundle outside files designated for public Git and DVC storage. `manifest.json` records `source_id`, `source_version`, `licence`, `rights_ref`, `taxonomy_version`, `methodology_version`, `genuine_postings`, `forecast_use_approved` and a `sha256` object keyed by each exact JSON Lines filename. Both approval flags must be true. Pin a coherent extract and archive the source material separately under its terms. Record the extraction and mapping configuration in the methodology version.

| JSON Lines file | Required fields |
| --- | --- |
| `postings.jsonl` | `posting_id` (canonical across duplicates), `posted_date` (ISO date or null), `geography` and `occupation` (code or null), `scanned` (boolean). Restrict inputs to eligible India IT jobs. |
| `mentions.jsonl` | `posting_id`, `skill_id`, `mapping_status` (`matched`, `ambiguous` or `unmatched`), `taxonomy_version`. |
| `coverage.jsonl` | `month` (ISO first of month), `available_on` (ISO date or null), `coverage` (`complete`, `partial` or `missing`), `geography`, and `occupation`. Use `ALL` for explicit whole-market or segment totals. |
| `skills.jsonl` | `skill_id`, `taxonomy_version`. |

`available_on` is when the counted observation was available in that form. A row marked complete certifies one deduplicated, scanned cohort with post-close availability under the same collection and taxonomy policy. Use immutable point-in-time inputs. Backfilled or retrospectively remapped observations must carry their actual later availability. Unscanned postings downgrade a cohort-month to partial. Unknown region or occupation can contribute to the national denominator, and undated postings are excluded. Unmatched and ambiguous skills do not enter the numerator. Later corrections or definition changes require a new version. A traceable monthly extract must provide enough months for the training and separate selection and evaluation gates at each horizon, which exceeds 24 months even with uninterrupted coverage.

```powershell
& $python -m corenex.forecasting.pipeline 'C:\approved\india-it-bundle' --as-of 2026-12-04 --model prophet --model xgboost
$env:CORENEX_FORECAST_RELEASE = (Resolve-Path '.\data\phase3-local\forecast-release.json').Path
& $python -m uvicorn corenex.forecasting.service:app --host 127.0.0.1 --port 8011
```

The output JSON stores observed cohorts, diagnostics, matched window forecasts and metrics, coverage, selected model artifacts and artifact fingerprints. `--charts data/phase3-local/monthly.html` generates an interactive exploration with a region and occupation selector when measured shares exist. Use `--track` with an MLflow endpoint authorized for that source to log provenance and run-level metrics. Approved generated releases can be separately registered in DVC after the source rights review. `data/phase3-local` is intentionally outside public tracking. The optional LSTM can be enabled by supplying `--model lstm` in an environment with PyTorch. The default compares the three simple baselines. Tests use temporary synthetic data to verify mechanics.
