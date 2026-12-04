# Phase 1 pipeline

## Setup

Run from the repository root. The Windows installation was tested on Python 3.13.9. The phase-specific lock captures the resolved Windows environment. Keep the prototype requirements separate.

```powershell
py -3.13 -m venv .venv-phase1
.\.venv-phase1\Scripts\Activate.ps1
python -m pip install -r requirements-phase1.txt
python -m pip check
```

## Acquire, validate and load

```powershell
python -m corenex.ingestion acquire
dvc repro
python -m corenex.ingestion benchmark
python -m corenex.ingestion migrate
python -m corenex.ingestion load
```

After first acquisition for a changed registry, regenerate the raw DVC pointer with `dvc add data/raw/approved` before `dvc repro`. The benchmark command is separate and reports upstream label anomalies with a nonzero exit code. It downloads the three pinned files, preserves them and writes `data/reports/skillspan.json`. Treat that report as a Phase 2 input review.

For PostgreSQL, set `CORENEX_DATABASE_URL` through the session or secret store to a disposable or designated CoreNex database. In deployment, use a migration owner and a runtime account with only its required schema grants. The commands use transactional migrations and a transactional load. The advisory lock protects migration and load from overlapping database operations. Source checksums and the processed content determine the load identity. A replay of the same release returns the existing release ID.

Run `python -m pytest -q` after a build. Set `CORENEX_TEST_DATABASE_URL` to a disposable PostgreSQL database to include the migration and replay test. The database test deliberately attempts an invalid SQL update inside a rolled-back transaction.

To run the same local steps with Prefect task state and logs, use `python -m corenex.ingestion flow --with-db`. Without `--with-db`, the flow stops after the validated Parquet release. Run one build writer per workspace because local Parquet publication updates files individually. A database reader verifies the checksum of each parsed file before opening its transaction. Use separate workspaces for concurrent runs. `--root` and `--config` can be supplied before the command.

| Layer | Purpose |
| --- | --- |
| `data/raw/approved` | Exact source bytes and JSON manifest under source and hashed release key. DVC tracks the approved directory. |
| `data/raw/benchmark` | Local original SkillSpan files and manifests. Kept out of version-control payloads. |
| `data/interim` | Parsed Parquet for each public asset. The nested ESCO response uses JSON strings in interim. DVC can rebuild these files. |
| `data/processed` | DVC-tracked release Parquet, lineage/checksum manifest and quality report. |
| `data/reports` | Local failure details and benchmark quality. |
| `data/external` and `data/features` | Reserved paths for reference expansions and model-ready data. The acquired reference release follows raw → interim → processed. Features begin in later phases. |
| `data/input` and `data/restricted` | Excluded local paths. A production restricted source requires separate encrypted storage, access, and retention configuration. |

The HTTP transport retries transient status codes and honours rate limits. Temporary download files are replaced by a verified snapshot only after complete transfer. The active adapters read static pinned files or one ESCO resource. A paginated feed adapter belongs with a future approved provider and must retain each page and its cursor before merging records. CSV, Excel, JSON Lines, JSON arrays, Parquet and JSON result envelopes have tested readers.

### DagsHub and MLflow

The named DVC remote is `dagshub`. The S3 endpoint is `https://dagshub.com/priyxnshi/CoreNex.s3`, and the tracking URI is `https://dagshub.com/priyxnshi/CoreNex.mlflow`. Configure contributor access before using it. DVC uses the process credentials `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` for its DagsHub-backed S3 endpoint. Supply the DagsHub token as both values, following DagsHub's S3 setup. Set MLflow credentials through `MLFLOW_TRACKING_USERNAME` and `MLFLOW_TRACKING_PASSWORD`, with a DagsHub token stored as the latter in the secret store. Git authentication uses the credential manager or a secured CI credential.

```powershell
$env:MLFLOW_TRACKING_URI = 'https://dagshub.com/priyxnshi/CoreNex.mlflow'
dvc push -r dagshub
python -m corenex.ingestion track
```

Run `track` from the committed revision after `dvc repro`. It logs row counts and source, Git and DVC references. Verify retrieval in a fresh clone with `dvc pull -r dagshub`, then run `dvc repro`, `python -m corenex.ingestion load` and the integration tests. Audit the branch ancestry and prototype artifacts before pushing Git history to DagsHub. [DVC configuration](https://dagshub.com/docs/integration_guide/dvc/), [MLflow authentication](https://dagshub.com/docs/feature_guide/experiment_tracking/)
