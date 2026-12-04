# Project status

## 4 December 2026

**Current milestone** — Phase 2 English benchmark, API and taxonomy pilot verified. India-specific acceptance remains open pending a permissioned annotated corpus. Phase 3 has not started.

## Phase 2 implementation

- Phase 2 uses the Phase 1 validated Parquet release and the pinned SkillSpan source files. Phase 1 title metadata supports sampling, and its posting records lack full descriptions.
- A separate Label Studio workflow supports permissioned India IT descriptions with a duplicate-group split and adjudicated holdout. [Annotation protocol](docs/PHASE2_ANNOTATION.md)
- A compact two-head BERT and dictionary baseline share an exact-span benchmark. The [runbook](docs/PHASE2_RUNBOOK.md) covers preprocessing, local training and the versioned ESCO index.
- Held-out SkillSpan F1 is 0.294 for BERT and 0.176 for the dictionary. The 0.70 BERT target remains unmet. FastAPI loaded the real checkpoint and index in tests. GitHub and DagsHub carry the code and aggregate evidence. [Phase 2 report](docs/PHASE2_REPORT.md)

## Phase 1 implementation

- The pinned public release covers 786 filtered India IT listing metadata records from Lynceus, 76 Jobspiq skill rows and 27 salary rows, 31,821 O*NET software links, and 108 ESCO links for the software developer occupation.
- The release is traceable through immutable raw manifests, DVC-tracked inputs and outputs, and transactional PostgreSQL loads. The runbook records the environment, commands and credential setup. [Pipeline documentation](PIPELINE_DOCUMENTATION.md)
- Prefect completed end to end, and a fresh Git clone retrieved the approved files from a local DVC remote, reproduced the lock and passed all 17 tests. [Phase 1 report](docs/PHASE1_REPORT.md)
- SkillSpan's original three splits are accessible from pinned files. Label validation flagged one orphan skill tag in test and logged overlap diagnostics. Resolve these checks before treating the splits as benchmark evidence. [Known limitations](KNOWN_LIMITATIONS.md)
- GitHub tracks the Phase 1 branch. Authenticated checks confirmed that the DagsHub repository is public and carries the same branch. DagsHub accepted the approved DVC objects and completed remote MLflow tracking. A fresh DagsHub clone pulled the data and reproduced the lock. [Testing report](TESTING_REPORT.md)

## Repository inspection

- Baseline git commit is `be6dc49` on `main`, with a GitHub `origin` and a clean checkout at inspection. The checkout has existing Python scripts, Streamlit UI, screenshots, and tracked aggregate and forecast CSV files.
- The weekly CSV contains 11,779 rows across 252 skills and 53 week labels from 26 December 2022 to 25 December 2023. Its preparation script groups extracted list entries into weekly counts and depends on an absent raw CSV. Geography, distinct posting counts, collection completeness, and upstream rights require evidence.
- The forecast CSV contains 2,832 rows for 236 skills and 12 weeks dated 1 January through 18 March 2024. The forecasting code evaluates rolling one-week-ahead predictions. This evidence does not establish monthly India IT performance at the requested horizons.
- The previous UI report uses a separate phase numbering scheme and references test scripts and external artifact directories absent from this checkout. Its reported results are historical. The current checkout has no tracked test suite, DVC pipeline, or CI workflow.
- Python 3.13.9 and the PostgreSQL 18.6 client are available. Server connectivity, dependency resolution, and dashboard operation have yet to be checked. The ingestion script imports `ahocorasick`, whose distribution is missing from the tracked requirements. DVC and Docker were absent from the command path.

## Next phase prerequisites

1. Obtain permissioned full India IT job descriptions and completed, adjudicated human labels. Review split overlap before scoring the untouched test set.
2. Review the English benchmark performance and the limited ESCO relationship and retrieval scope before Phase 2 acceptance.
3. Confirm longer, comparable posting history and official table access before starting downstream forecasting or supply work. [Source research](DATA_SOURCE_RESEARCH.md)
