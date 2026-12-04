# CoreNex Phase 5 integration and release report

**Release v0.5.0-rc2 · 5 December 2026.** CoreNex is integrated for local evaluation, with a separate synthetic demonstration. Market forecast, supply-gap and expert acceptance remain evidence gated.

## Architecture

```mermaid
flowchart LR
  Browser -->|HTTPS in production| UI[Streamlit workspace]
  UI -->|Server-side bearer session| API[FastAPI v1]
  API --> Access[PostgreSQL access and audit]
  API --> Warehouse[PostgreSQL warehouse]
  API --> NLP[Phase 2 extractor and ESCO linker]
  API --> Forecast[Phase 3 forecast service]
  API --> Gap[Phase 4 supply and gaps]
  API --> Metrics[Prometheus metrics]
  Approved[Read-only approved DVC and local artifacts] --> NLP
  Approved --> Forecast
  Approved --> Gap
  Tracking[DagsHub MLflow] -. experiment and release metadata .-> Approved
```

Streamlit owns role-specific navigation and accessible chart presentation. FastAPI owns validation, session and authorisation, database boundary, evidence filtering, analytical service orchestration, and monitoring. Integration reuses Phase 2 NLP inference, Phase 3 and Phase 4 FastAPI applications within the gateway process, and the Phase 1 transactional warehouse pipeline. The release provides a Windows runbook and a Compose topology for API, UI, PostgreSQL, migrations and optional Prometheus.

## Evidence lifecycle

```mermaid
flowchart LR
  Sources[Approved job, taxonomy and curriculum sources] --> Raw[Source manifests and hashes]
  Raw --> Validated[Prefect and DVC validation]
  Validated --> DB[Versioned PostgreSQL warehouse]
  Validated --> Features[Extract mapped skills and build monthly features]
  Features --> Evaluate[Rolling origins and held-out evaluation]
  Evaluate --> Review[Rights, evaluation and model approval]
  Review --> Models[Approved versioned releases]
  Assess[Approved assessed entrant aggregates] --> Gap[Aligned supply and SGI]
  Models --> Gap
  Models --> API[Authenticated API]
  DB --> API
  Gap --> API
  API --> Dashboard[Role dashboards and exports]
  Evaluate --> MLflow[MLflow experiment lineage]
  Dashboard --> Monitor[Monitoring and matured-outcome review]
```

## Data and licensing

| Input | Integration and rights |
| --- | --- |
| Lynceus | 786 India IT listing metadata rows in Phase 1. CC BY 4.0 applies to the published metadata. Regional charts label it as a listing inventory. |
| Jobspiq | Three approved trailing-30-day skill snapshots in Phase 3, 76 rows each. The UI uses the provider's reported shares and source credit, under CC BY 4.0. |
| ESCO and O*NET | Linked software-developer ESCO v1.2.0 reference at the occupation and skill layer. O*NET 31.0 remains in the Phase 1 warehouse for reference under its published terms. |
| SkillSpan | Previously validated English NLP benchmark and attributed local model. The new release does not transfer the benchmark text or trained weights to Git or public DVC. |
| IISc DS286 | One historical outline documents exposure to C++ under CC BY 4.0. The Phase 4 curriculum artifact shows the reviewed pages and limitations. No private learner data was acquired during Phase 5. |

[Dataset catalogue](../DATASET_CATALOG.md) · [Rights and access](../DATA_LICENSES.md) · [IISc outline](https://cds.iisc.ac.in/wp-content/uploads/DS286.AUG2016.L1.Introduction.pdf)

## Models, evaluation and gap methodology

- **NLP** uses the Phase 2 lexical baseline or CPU compact BERT `skillspan-bert-20261204T125722Z`, with the pinned all-MiniLM-L6-v2 embedding snapshot, linked ESCO v1.2.0 and abstention for unsupported mappings. Real artifact inference was exercised through the integrated API. The filtered exact-span English test F1 is **0.326**. The India-specific gold benchmark and target remain open. [NLP model card](../MODEL_CARD.md)
- **Forecasting** reuses versioned naive, seasonal-naive, trailing mean, Prophet, XGBoost and an LSTM option gated by deep observed history. It requires contiguous comparable history and rolling selection and later evaluation at months 3, 6 and 12. The market audit has no eligible series. The synthetic sandbox exercises fitted baselines, a forecast curve, an uncertainty band and metrics. Market performance and the synopsis error targets remain unevaluated. [Forecast methodology](PHASE3_REPORT.md)
- **Supply** combines estimated available entrants with representative assessment prevalence within disjoint strata. Demand converts forecast shares to audited equivalent entry-level seats in the same market and period. SGI is `(D − S) / (D + S)` on the normalized flows. Rankings depend on a scenario interval preserving direction. Missing or incompatible evidence abstains. The public release contains zero measured market SGIs and recommendations. [Supply and SGI methodology](PHASE4_REPORT.md)

## Dashboard, security and monitoring

Students have profiles and skill extraction, linked occupation requirements, forecast queries, emerging skills and learning recommendations. Institution accounts access scoped curriculum evidence, text extraction and report exports. Policymakers see actual geographic coverage and can query aligned forecasts, shortages and surpluses. Administrators inspect releases, quality, models, metrics, account state and administrative audit. Missing values remain visible. Enabling demonstration mode opens a separately labelled synthetic forecast and gap workspace.

PostgreSQL stores individual Argon2id password hashes and SHA-256 digests of expiring random bearer sessions. The frontend keeps bearer tokens in its server-side session. The backend enforces role scopes, restricts warehouse privileges and revokes sessions on disable. Profiles contain ESCO IDs. Text inference omits the source text from responses and request bodies from logs. Rate limits are per gateway process, and a deployed public system requires HTTPS and infrastructure-side limits. Manager actions record an actor and target. No cloud identity provider is configured for this release.

Prometheus exposes response volume, latency, runtime metrics and warehouse health through an authenticated scrape endpoint. `corenex.platform.monitor` compares pinned aggregate input, feature and prediction distributions with Jensen–Shannon divergence. When a comparable matured outcome arrives, it reports errors by horizon separately. Drift and degradation have different interpretations. Grafana can query the Prometheus metrics on a deployment that already runs it. [Deployment guide](DEPLOYMENT_PHASE5.md)

## Workflow, testing and delivery

DVC links approved input and output releases. DagsHub MLflow records Phase 1 warehouse loads, Phase 2 evaluations, Phase 3/4 readiness and Phase 5 integration evidence. The production loader requires explicit artifact fingerprints and approval references. The manual release workflow publishes reviewed images through the GitHub production environment after operator configuration. There is a separate validation workflow for local/integration tests, code formatting, dependency audits and Docker builds.

Verification exercised the actual PostgreSQL warehouse load, database role restrictions, all four live Streamlit sign-in routes, the synthetic scenario, the gateway, BERT and ESCO mapping, analytical abstention, and role restrictions. The cold CPU BERT request on this machine took about 29 seconds including initialization and returned five spans on a Phase 2 smoke example. The subsequent two-phrase mapping call took about 181 ms. These are one-off local timings. Docker deployment requires a Docker host; a public instance was not provisioned. [Testing report](../TESTING_REPORT.md)

The next acceptance work is to collect the approved India job-description holdout, comparable posting series, audited entrant-seat calibration and representative assessed entrant flows. Faculty agreement, dashboard usefulness ratings, production container deployment, concurrency at scale and model promotion await those evaluations and deployment approval.

[GitHub release](https://github.com/priyxnshi/CoreNex/releases/tag/v0.5.0-rc2) · [DagsHub repository](https://dagshub.com/priyxnshi/CoreNex) · [DagsHub experiments](https://dagshub.com/priyxnshi/CoreNex.mlflow/#/experiments) · [Deployment](DEPLOYMENT_PHASE5.md) · [User guide](USER_GUIDE_PHASE5.md)
