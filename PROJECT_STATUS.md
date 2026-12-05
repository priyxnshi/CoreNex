# Project status

## 5 December 2026

**Portal redesign** — The public pages and four authenticated workspaces now share a server-rendered CoreNex design system, evidence-aware filters, source notes, exports and accessibility controls. Chromium verified all four journeys at responsive widths. Full Hindi content, independent assistive-technology review, and live market forecasts and supply gaps remain open. [UI/UX guidelines](UI_UX_GUIDELINES.md) · [Portal verification](docs/UI_TESTING_REPORT.md)

**Phase 5 release candidate** — The integrated workspace, role controls, PostgreSQL deployment path, monitoring and synthetic demonstration are implemented. Real market forecasting, supply validation and faculty/user acceptance remain open. [Phase 5 report](docs/PHASE5_REPORT.md)

**Current milestone** — Phase 4 implementation and curriculum pilot. The IISc outline documents C++ exposure in one historical course. No comparable assessed entrant supply or Phase 3 market forecasts were available for a real SGI. Faculty agreement and user rating remain unmeasured. [Phase 4 report](docs/PHASE4_REPORT.md)

## 4 December 2026

**Current milestone** — Phase 3 forecasting implementation and data-readiness audit. India-specific Phase 2 model acceptance and genuine Phase 3 market evaluation remain open.

## Phase 3 implementation

- The audited releases contain zero eligible calendar-month skill series. Three public Jobspiq snapshots support descriptive comparisons. The time-series engine and API surface insufficient history for live Indian IT forecasts. [Forecasting report](docs/PHASE3_REPORT.md)
- Monthly aggregation, cohort coverage, rolling-origin evaluation, three horizon gates, model selection, diagnostic output and the forecasting API are available. [Forecasting runbook](docs/PHASE3_RUNBOOK.md)

## Phase 2 implementation

- Phase 2 uses the Phase 1 validated Parquet release and the pinned SkillSpan source files. Phase 1 title metadata supports sampling, and its posting records lack full descriptions.
- A separate Label Studio workflow supports permissioned India IT descriptions with a duplicate-group split and adjudicated holdout. [Annotation protocol](docs/PHASE2_ANNOTATION.md)
- A compact two-head BERT and dictionary baseline share an exact-span benchmark. The [runbook](docs/PHASE2_RUNBOOK.md) covers preprocessing, local training and the versioned ESCO index.
- Held-out SkillSpan F1 is 0.294 for unfiltered BERT and 0.176 for the dictionary. The validation-selected filter raised BERT F1 to 0.326 on the previously used test set. The 0.70 target remains unmet. [Phase 2 report](docs/PHASE2_REPORT.md)
- The online source review found no public India corpus meeting the rights, diversity and annotation requirements. The local annotation workflow now verifies an immutable test partition hash and supports export preflight. [India corpus source review](docs/PHASE2_INDIA_SOURCE_REVIEW.md)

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
3. Obtain comparable, rights-approved posting history before fitting or evaluating an Indian IT demand forecast. [Forecasting source review](docs/PHASE3_REPORT.md)
