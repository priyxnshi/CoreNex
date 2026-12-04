# Project architecture

The Phase 5 deployment integrates the warehouse, NLP, forecasts and supply services behind one authenticated FastAPI gateway, with Streamlit as the primary frontend. [Deployment architecture and data-flow diagrams](docs/PHASE5_REPORT.md)

**Status** — Phase 1 implementation began on 4 December 2026. [Current gate status](PROJECT_STATUS.md)

The first release covers India IT and software-related occupations. Each record carries source, geography, occupation, and methodology identifiers so later regions and industries can be added through source adapters and reference mappings. Use one Python repository and one deployed analytical API. Keep ingestion and training as jobs outside request handling.

```mermaid
flowchart LR
  S[Approved sources] --> R[Immutable source snapshots and manifests]
  R --> V[Validation and normalisation]
  V --> P[Versioned Parquet datasets]
  P --> N[BERT extraction and taxonomy mapping]
  P --> E[Education and labour evidence]
  N --> D[Monthly posting demand]
  D --> F[Forecasts and backtests]
  E --> G[Supply estimates and skill gaps]
  F --> G
  D --> DB[(PostgreSQL serving tables)]
  G --> DB
  F --> DB
  DB --> A[FastAPI]
  A --> U[Streamlit and Plotly]
```

## Data contracts

| Entity | Grain and lineage |
| --- | --- |
| Source and snapshot | Source and upstream revision, with retrieval time, SHA-256, licence decision, parser version, coverage and schema version. Keep permitted raw objects immutable. Record failed runs and quarantine invalid records with reason codes and controlled access. |
| Posting | Source record and version linked to a deduplication cluster. Preserve event date and precision separately from first seen and ingestion timestamps. Store title, text, employer, industry, location scope, salary bounds, currency and pay period where given. Map multi-location postings with explicit bridge rows, preserve remote and unknown, and deduplicate national totals independently of segment totals. |
| Skill and occupation | Versioned ESCO skill URI, source labels and aliases. Use NCO codes for Indian occupation grouping, with a reviewed crosswalk through ISCO where applicable. Keep O*NET and Indian qualification identifiers as linked references. Record ambiguous mappings and local emerging terms with stable internal identifiers. |
| Skill mention | Document revision, character offsets, extracted label, required/preferred/unspecified status, extractor version, mapping version, and separate extraction and mapping confidence. Record unmatched spans and their review outcome. |
| Demand observation | Calendar month, taxonomy version, skill, geography, occupation, source cohort and methodology version. Store distinct qualifying postings and total eligible postings, with coverage and completeness flags. Keep rolling provider snapshots in their own table at their original grain. |
| Education and supply | Source release, reporting year, institution/programme or published aggregate, geography and eligibility cohort. Store observed graduate counts, curriculum links, calibration evidence, modeled supply and uncertainty as distinct values. |
| Forecast and skill gap | Information cutoff, target month or window, skill, geography, occupation, units, model or method version, run ID, estimate, interval or scenario bounds, and availability/quality status. Keep backtest predictions by origin and horizon. |

For monthly demand, count a skill once per deduplicated posting within the relevant cohort. The denominator is all eligible postings for that same source cohort, region, occupation, and month. A verified complete month can contain zero mentions. A missing month or unknown coverage remains missing. Record cohort and extraction version changes as potential series breaks. Preserve language and the original text internally where permitted, then route supported languages explicitly and report exclusions. Record source-specific date formats, location mapping and salary parsing decisions.

Use PostgreSQL with migrations for curated entities and versioned serving tables. Load data by run, validate keys and counts, then promote the completed release in one transaction. Idempotency uses snapshot checksum and pipeline version, with uniqueness constraints for each grain. The API serves a pinned release and returns units, lineage and missing-data reasons with its values.

Phase 1 uses Python 3.13 on the available Windows environment, checked SQL migrations with psycopg, and Prefect local tasks for acquisition, build and load. These implement the Phase 1 brief's orchestration requirement. Scheduled deployment remains in Phase 5. [Phase 1 setup](PIPELINE_DOCUMENTATION.md)

## Tools and rationale

| Layer | Proposed choices |
| --- | --- |
| Runtime and data | Python 3.12 proposed for the maintained environment, with the lock resolved on Windows and Linux CI. pandas, NumPy and PyArrow handle columnar transformations. Use Pandera or explicit typed contracts with pytest for schema and property checks. Use Polars if profiling identifies a material bottleneck. |
| Acquisition and orchestration | Use file exports and approved APIs first. Use BeautifulSoup for permitted HTML parsing and Scrapy only where permitted collection needs it. DVC defines reproducible local stages. Add Prefect in Phase 5 for schedules, retries, and observable execution. |
| Storage and lineage | PostgreSQL with SQLAlchemy, psycopg and Alembic for serving and migrations. DagsHub Git, DVC storage and MLflow start in Phase 1. Keep restricted source objects in an access-controlled location with a retention policy, using S3-compatible object storage when operating a shared environment. |
| NLP | Hugging Face Datasets and Transformers with PyTorch BERT, Label Studio for annotation, and Sentence Transformers with MiniLM for mapping candidates. Start with NumPy cosine search and measure retrieval quality. Add FAISS if scale calls for it. Use deterministic alias matching as a baseline. |
| Forecasting | pandas, scikit-learn metrics, seasonal-naive and last-value baselines, then Prophet and XGBoost. Evaluate PyTorch LSTM with adequate data. Consider TFT and Optuna after baseline results and compute review. Use Prophet components and XGBoost feature attribution or SHAP where applicable. |
| Serving and operations | FastAPI and PostgreSQL provide typed, versioned endpoints. Streamlit with Plotly is the sole frontend and builds on the existing prototype. Use an external identity provider with OIDC and enforce roles in the API. Use Docker, GitHub Actions and release gates. Monitor jobs and API via Prometheus/Grafana and evaluate drift via versioned reports, with Evidently if it fits the deployed workflow. |

The main operational path is snapshot → validation → curated data → reproducible experiment → release → dashboard. Every released result links to its versioned inputs and evaluation. Docker Compose is the proposed initial integration setup. Infrastructure decisions depend on hosting, scale, and access requirements.

## Skill gap and recommendations

Estimate cohorts entering the relevant labour market over the forecast window. Use AISHE graduate output as a cohort prior, map curricula to skills, and use legitimately collected assessments or consented profile evidence to estimate skill prevalence and availability where defensible. Track each factor, its sampling limitations and uncertainty. Without within-year timing evidence, report annual supply at annual grain.

Publish `SGI = (D_hat - S) / (D_hat + S)` only after aligning skill, region, occupation, time window and effective units. A proposed pilot is estimated hiring opportunities versus available skill-qualified entrants within a defined entry-level cohort, with an evidence-backed conversion from covered postings to hiring opportunities. Apply the same positive scale to both inputs if scaling is necessary. Independent normalisation of each side would change the meaning of the gap. If comparable coverage or conversion parameters are unavailable, publish the inputs and reason code with SGI unavailable.

Both inputs must be finite and nonnegative. Two zero inputs give an undefined gap. One zero with a positive counterpart gives an endpoint of the index when both inputs are supported. Report scenario sensitivity or uncertainty, and withhold direction labels when the uncertainty crosses the selected balance threshold. A positive value indicates modeled shortage and a negative value indicates modeled surplus within the defined cohort. Entrants-only estimates cannot establish shortages for the whole workforce.

Use explainable rules to produce role- and region-filtered learning paths, curriculum priorities, and shortage rankings. Show the evidence, cohort, confidence and taxonomy links behind each recommendation. Detect emerging skills through repeated support and rising share in comparable observed windows, with manual checks for aliases and source or extraction changes. Include programme version and mapped learning outcomes in curriculum comparisons. Student, institution, policy and administrator views use the same serving contracts and independent API role checks.
