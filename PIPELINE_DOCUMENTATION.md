# Phase 1 pipeline

## Setup

Run from the repository root in PowerShell or the VS Code terminal. The Windows installation was tested on Python 3.13.9. The Phase 1 runner invokes the workspace tools directly and supplies the virtual environment to DVC subprocesses.

```powershell
Set-Location 'C:\CoreNex'
& .\scripts\phase1.ps1 Setup
& .\scripts\phase1.ps1 Verify
```

## Acquire, validate and load

```powershell
& .\scripts\phase1.ps1 Data
```

If you intentionally change the source registry, acquire the revised assets and update their DVC pointer with `& .\.venv-phase1\Scripts\dvc.exe add data/raw/approved` before reproducing the new revision. The separate `& .\scripts\phase1.ps1 Benchmark` command preserves the three pinned SkillSpan files and writes `data/reports/skillspan.json`. The pinned test split contains an upstream label anomaly, so this benchmark check returns a nonzero exit code and needs review. The public data build can run independently.

For PostgreSQL, set `CORENEX_DATABASE_URL` through the session or secret store to a disposable or designated CoreNex database, then run `& .\scripts\phase1.ps1 Database`. The commands use transactional migrations and a transactional load. The advisory lock protects migration and load from overlapping database operations. Source checksums and the processed content determine the load identity. A replay of the same release returns the existing release ID.

Run `& .\scripts\phase1.ps1 Verify` after a build. Set `CORENEX_TEST_DATABASE_URL` to a disposable PostgreSQL database to include the migration and replay test. The database test deliberately attempts an invalid SQL update inside a rolled-back transaction.

To run the same local steps with Prefect task state and logs, use `& .\.venv-phase1\Scripts\python.exe -m corenex.ingestion flow --with-db`. Without `--with-db`, the flow stops after the validated Parquet release. Run one build writer per workspace because local Parquet publication updates files individually. A database reader verifies the checksum of each parsed file before opening its transaction. Use separate workspaces for concurrent runs. `--root` and `--config` can be supplied before the command.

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

For interactive sign-in, install the official client separately from the Phase 1 lock. The connection check uses the client's local sign-in and verifies the Git, DVC and MLflow endpoints. In CI, supply `DAGSHUB_USER_TOKEN` through the secret store and set `MLFLOW_TRACKING_USERNAME` if the authenticated contributor differs from the repository owner.

```powershell
& .\.venv-phase1\Scripts\python.exe -m venv .venv-phase1\dagshub-auth
& .\.venv-phase1\dagshub-auth\Scripts\python.exe -m pip install dagshub==0.7.3
$env:PYTHONIOENCODING = 'utf-8'
& .\.venv-phase1\dagshub-auth\Scripts\dagshub.exe login
& .\.venv-phase1\dagshub-auth\Scripts\python.exe .\scripts\connect-dagshub.py
```

After the connection check succeeds, add `--publish-data` to push the approved DVC targets and record the Phase 1 run in MLflow. [Official DagsHub sign-in](https://dagshub.com/docs/client/reference/auth/)

For an environment that already supplies separate DVC and MLflow credentials, use the executables directly.

```powershell
$env:MLFLOW_TRACKING_URI = 'https://dagshub.com/priyxnshi/CoreNex.mlflow'
$env:PYTHONIOENCODING = 'utf-8'
& .\.venv-phase1\Scripts\dvc.exe push -r dagshub data/raw/approved.dvc phase1_prepare
& .\.venv-phase1\Scripts\python.exe -m corenex.ingestion track
```

Run `track` from the committed revision after `& .\scripts\phase1.ps1 Data`. It logs row counts and source, Git and DVC references. Verify retrieval in a fresh clone with `& .\.venv-phase1\Scripts\dvc.exe pull -r dagshub`, then run the Data, Database and Verify actions. Audit the branch ancestry and prototype artifacts before pushing Git history to DagsHub. [DVC configuration](https://dagshub.com/docs/integration_guide/dvc/), [MLflow authentication](https://dagshub.com/docs/feature_guide/experiment_tracking/)
# Phase 5 release orchestration

Use the pinned Phase 1 DVC stage for acquired/validated warehouse data, Phase 2 for benchmark, extraction and taxonomy review, Phase 3 for approved monthly features and evaluation, and Phase 4 for aligned supply and gap releases. The migration command integrates the latest pinned warehouse into the deployed PostgreSQL instance. Keep rights-gated training inputs in the documented local stores. The release auditor records only public evidence and versions. [Production lifecycle and operational commands](docs/DEPLOYMENT_PHASE5.md)
