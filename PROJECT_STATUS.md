# Project status

## 4 December 2026

**Current milestone** — Phase 1 local foundation implemented. Acceptance remains open for authenticated DagsHub verification and review of the Phase 1 evidence. Phase 2 has not started.

## Phase 1 implementation

- The pinned public release covers 786 filtered India IT listing metadata records from Lynceus, 76 Jobspiq skill rows and 27 salary rows, 31,821 O*NET software links, and 108 ESCO links for the software developer occupation.
- The release is traceable through immutable raw manifests, DVC-tracked inputs and outputs, and transactional PostgreSQL loads. The runbook records the environment, commands and credential setup. [Pipeline documentation](PIPELINE_DOCUMENTATION.md)
- Prefect completed end to end, and a fresh Git clone retrieved the approved files from a local DVC remote, reproduced the lock and passed all 17 tests. [Phase 1 report](docs/PHASE1_REPORT.md)
- SkillSpan's original three splits are accessible from pinned files. Label validation flagged one orphan skill tag in test and logged overlap diagnostics. Resolve these checks before treating the splits as benchmark evidence. [Known limitations](KNOWN_LIMITATIONS.md)
- DagsHub's Git and DVC endpoints are configured for `priyxnshi/CoreNex`. The Git read check required authentication. Repository visibility and authenticated DVC push/pull and remote MLflow remain unverified.

## Repository inspection

- Baseline git commit is `be6dc49` on `main`, with a GitHub `origin` and a clean checkout at inspection. The checkout has existing Python scripts, Streamlit UI, screenshots, and tracked aggregate and forecast CSV files.
- The weekly CSV contains 11,779 rows across 252 skills and 53 week labels from 26 December 2022 to 25 December 2023. Its preparation script groups extracted list entries into weekly counts and depends on an absent raw CSV. Geography, distinct posting counts, collection completeness, and upstream rights require evidence.
- The forecast CSV contains 2,832 rows for 236 skills and 12 weeks dated 1 January through 18 March 2024. The forecasting code evaluates rolling one-week-ahead predictions. This evidence does not establish monthly India IT performance at the requested horizons.
- The previous UI report uses a separate phase numbering scheme and references test scripts and external artifact directories absent from this checkout. Its reported results are historical. The current checkout has no tracked test suite, DVC pipeline, or CI workflow.
- Python 3.13.9 and the PostgreSQL 18.6 client are available. Server connectivity, dependency resolution, and dashboard operation have yet to be checked. The ingestion script imports `ahocorasick`, whose distribution is missing from the tracked requirements. DVC and Docker were absent from the command path.

## Next phase prerequisites

1. Review Phase 1 acceptance. Confirm DagsHub visibility and configure contributor credentials outside Git.
2. Resolve SkillSpan upstream notices and label/overlap handling. Acquire the full English ESCO release and permissioned India IT text for annotation and evaluation.
3. Continue sourcing longer, comparable posting history and approved government education and labour tables for downstream phases. [Source research](DATA_SOURCE_RESEARCH.md)
