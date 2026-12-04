# CoreNex Phase 1 test report

**Environment** — Windows, Python 3.13.9, PostgreSQL 18.6, pandas 3.1.2, PyArrow 26.0.1, Prefect 3.9.6, DVC 3.67.1. PostgreSQL tests used a dedicated local database and exercised migration, release replay and a rejected invalid update under database constraints.

| Check | Observed result |
| --- | --- |
| `python -m pip check` | No broken requirements. |
| `python -m corenex.ingestion acquire` | Pinned approved raw files and manifests stored. Replays verify hashes and reuse snapshots. |
| `dvc repro` and `dvc status` | Phase 1 build ran, generated its lock and reported data and pipelines up to date. |
| `python -m pytest -q` | 17 passed, including fixture acquisition, formats, posting cleanup and deduplication, validation failure, prior release preservation, real release checksum and PostgreSQL replay. |
| `dvc push -r phase1-smoke` | 19 objects transferred to the disposable local DVC remote. |
| Fresh clone and `dvc pull -r phase1-smoke` | Retrieved 19 cache objects and checked out 17 files. `dvc repro` rebuilt interim data while preserving the lock. All 17 tests passed in the fresh checkout. |
| `python -m corenex.ingestion flow --with-db` | Prefect acquisition, validation and database loading completed for all five public assets. |
| `python -m corenex.ingestion track` | Local SQLite MLflow run `b977d783a1084739bba462d3014a99d7` completed against Git revision `47539ff`. |
| `python -m corenex.ingestion benchmark` | Downloaded and verified three pinned files. The quality check exited 1 for an orphan skill `I` tag in the test split. The report also records duplicate token sequence and source-index overlap across splits. |
| Authenticated DagsHub | OAuth authenticated as `priyxnshi` and confirmed the repository is public. Pushed 19 approved DVC cache objects. A fresh DagsHub Git clone fetched 19 objects, materialised 17 files, reproduced the lock and passed all 17 tests with disposable PostgreSQL. Remote MLflow verified the five row counts and ten source parameters in a finished run. [DagsHub MLflow run](https://dagshub.com/priyxnshi/CoreNex.mlflow/#/experiments/0/runs/063de250620d487684c819c25a38eb6c) |
| Fresh PowerShell and VS Code | Verified the Data action in PowerShell 7.6.9 and the Database and Verify actions in Windows PowerShell with 17 tests passing. The workspace opened in VS Code and is configured for the Phase 1 interpreter. Published the Phase 1 branch to GitHub and verified the upstream branch. |

### Data-quality results

| Asset | Observations |
| --- | --- |
| Lynceus | 234,605 raw records, 5,962 with explicit India evidence, and 811 in both India and indicative IT scope. Removed 25 exact duplicates, leaving 786. Flagged 10 near-duplicate pairs. 16 selected records have no posting date, 152 have an unresolved city, and none of the scoped records had invalid nonblank dates. Valid selected dates run from 24 August 2021 to 4 October 2026 within a single open-listing snapshot. |
| Jobspiq | 76 skill rows and 27 salary rows at 1 December 2026. All passed required-field, grain, range, window and uniqueness checks. |
| O*NET | 31,821 linked software examples and occupations from 31.0 passed code, flag and uniqueness checks. |
| ESCO | One v1.2.0 occupation response. 24 essential and 84 optional skill links, and 13 alternate English occupation labels retained. |
| SkillSpan | 4,800 train, 3,174 validation and 3,569 test rows. Unique identical token sequences across pairs were 151 train/validation, 174 train/test and 159 validation/test. Reused source-index keys do not establish whether the underlying posting was shared. |

The [phase checklist](docs/PHASE1_CHECKLIST.md) captures intended steps. [Pipeline documentation](PIPELINE_DOCUMENTATION.md) includes the reproducible commands and credential configuration. [Known limitations](KNOWN_LIMITATIONS.md) records remaining evidence gaps.

## Phase 2 checks

| Check | Result |
| --- | --- |
| `python -m pip check` in Phase 2 environment | No broken requirements. |
| `python -m pytest -q tests/test_phase2.py` with artifact tests enabled | 8 passed, including real BERT and ESCO index loading, API schema, offsets, input validation, overlap, annotation grouping and abstention. Dependency deprecation warnings from Starlette and FAISS were observed. |
| Phase 1 tests with PostgreSQL | 17 passed. |
| ESCO full skills extraction and linked index | 14,359 normalized active skills and 108 active indexed concepts. File hashes verified. |
| Authenticated DagsHub cache push and fresh pull | 11 cache objects fetched and nine output files materialized. Both pointers reported up to date. |
| Six-epoch BERT and dictionary | BERT 0.294 and dictionary 0.176 test micro F1 on 3,568 SkillSpan rows. [Exact metrics](reports/phase2/skillspan-evaluation.json) |
| Phase 2 follow-up | 9 tests passed with the real model and index. The suite rejects a training partition substituted for the sealed holdout. The filtered model reached F1 0.326 on the previously used English test set. [Metrics](reports/phase2/skillspan-confidence-followup.json) |

## Phase 3 checks

| Check | Result |
| --- | --- |
| Phase 3 Python 3.13 environment | `pip check` found no broken requirements. `tests/test_phase3.py` passed 15 tests, including Prophet and XGBoost fixture fits and chart generation. The separate LSTM fixture passed in the existing CPU PyTorch environment. |
| Temporal and aggregation fixtures | Verified release-time filtering, rolling selection and later evaluation at 3, 6 and 12 months, common model origins, cohort denominators, duplicate and missing handling, and sparse or stale history. |
| Live FastAPI on loopback | The real-data audit reported zero eligible series. Requests at 3, 6 and 12 months returned `insufficient_history`; horizon 4 returned HTTP 422. |
| DagsHub | DVC transferred nine approved cache objects and reported the forecast evidence pointers in sync. MLflow stored the public data-readiness audit. [Audit run](https://dagshub.com/priyxnshi/CoreNex.mlflow/#/experiments/2/runs/67465e26f4bc423f9b06a72ca0fc91c4) |

## Phase 4 checks

| Check | Result |
| --- | --- |
| Formula, consistency, API and privacy tests | 22 tests passed. Known values include the illustrative 80 demand and 40 supply case, zero and missing denominators, extreme valid numbers, incompatible units, alignment failures, scenario-sensitive rankings, curriculum review and privacy suppression. |
| Real curriculum pipeline | Pinned IISc outline PDF pages 3 and 24 processed with the Phase 2 dictionary and ESCO v1.2.0. One distinct skill, C++, was confirmed by spot checking the source. |
| Live FastAPI on loopback | The institution endpoint returned historical IISc evidence. Current supply, gap and recommendation endpoints reported insufficient evidence. |
| DagsHub | Four approved DVC cache objects transferred, covering the three public deliverables and directory entry. MLflow recorded the data and curriculum audit. [Audit run](https://dagshub.com/priyxnshi/CoreNex.mlflow/#/experiments/3/runs/114587150d3e4f5b843071107a6ffb22) |
| Faculty and user acceptance | No review or trial results were available. [Evaluation protocol](docs/PHASE4_REPORT.md) |

## Phase 5 checks

| Check | Result |
| --- | --- |
| Phase 1 ingestion | 16 unit checks passed. The disposable PostgreSQL warehouse load used the real published Phase 1 DVC release. |
| Phase 2, Phase 4 and Phase 5 combined | 39 tests passed in Windows, including the real NLP model and linked index, SGI fixtures, integrated PostgreSQL roles/sessions, chart dispatch, and drift separation. |
| Phase 3 | 15 tests passed with Prophet and XGBoost. The optional LSTM fixture is verified separately in the CPU PyTorch environment. |
| Running Streamlit | Verified sign-in to student, institution, policy and admin views through the Streamlit agent API. Also verified the labelled synthetic scenario. |
| Integrated NLP | The CPU BERT checkpoint returned five spans for the Phase 2 smoke description. Python and SQL mapped in the subsequent authenticated API call. |
| Small concurrent API check | 16 authenticated regional queries succeeded with four concurrent callers. On this workstation median latency was approximately 160 ms and maximum latency 187 ms. |
| Docker and cloud | Docker Engine was unavailable on the Windows verification host. The repository supplies a Compose deployment and GitHub workflows. Public service deployment and infrastructure load testing remain open. |
