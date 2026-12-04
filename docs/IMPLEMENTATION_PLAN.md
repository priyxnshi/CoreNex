# CoreNex implementation plan

**Status** — Proposed for review. The approved scope, source strategy and repository layout are prerequisites for Phase 1.

## Repository layout

```text
CoreNex/
  app.py                    Streamlit entry point
  corenex/
    data_access.py          Existing UI boundary, migrates to API-backed reads
    ui.py                   Existing UI components
    ingestion/              Source adapters, manifests, validation and transforms
    storage/                Database models and loading
    nlp/                    Annotation utilities, extraction and taxonomy linking
    forecasting/            Aggregation, backtests, prediction and explainability
    supply/                 Supply estimates, SGI and recommendations
    api/                    FastAPI contracts, auth and serving
  config/                   Versioned source registry, pipeline and model settings
  migrations/               Alembic revisions
  tests/                    Transformation, contract and integration tests
  docs/                     Phase plans, reports and design records
  .github/workflows/        CI and release workflows
  .dvc/                     DVC configuration
  dvc.yaml, dvc.lock        Pipeline definitions, exact inputs and outputs
  data/                     Local data workspace for approved inputs and outputs
```

Create directories as their phase needs them. Review existing ingestion code, normalisation helpers, evaluation scripts and UI at the start of the relevant phase. Migrate useful behavior behind tested contracts. Preserve reference outputs with their provenance and audit their rights before external publication.

## Phase 1 — Data foundation

1. Review the baseline Git history, tracked CSVs, screenshots and reported results. Confirm rights before copying history or artifacts to a new remote. Record source scope, publisher, revision, rights, approved uses, owners, and acquisition schedule. Get a sample and coverage history from any permissioned posting provider.
2. Resolve and lock the ingestion environment. Set up a development PostgreSQL database and migrations. Initialise DVC, connect the approved DagsHub repository and configure MLflow tracking. Prove Git access, a DVC push/pull round trip with a permitted artifact, and an MLflow run linked to a Git revision and DVC lock. Keep the GitHub origin and use DagsHub as the approved collaboration and data remote. Store credentials through local-only configuration and CI secrets. [DagsHub Git setup](https://dagshub.com/docs/quick_start/connect_existing_project/), [DVC integration](https://dagshub.com/docs/integration_guide/dvc/), [MLflow setup](https://dagshub.com/docs/feature_guide/experiment_tracking/)
3. Start the descriptive pilot with a pinned Jobspiq snapshot. Save its bytes and checksum separately from processed outputs. Assign each snapshot a stable identity. Add approved posting, taxonomy and official-table adapters as rights and formats are confirmed. Capture acquisition failures and quarantine outcomes in the manifests.
4. Validate file format and schema. Profile missing/invalid dates, geography, text, salary and skills. Normalize entities, detect language, preserve text offsets, and deduplicate within and across sources with a reviewed match sample. Report row counts, exclusions, field-level missingness, duplicates, geographic ambiguity, time coverage and schema drift.
5. Write curated Parquet, validate and load PostgreSQL idempotently, and expose an auditable inventory of coverage by month and source cohort. Define DVC acquisition, validation, transformation and materialisation stages. Capture tool versions, commands, decisions and source checksums. Test a clean-checkout replay and a failed-run retry.

**Acceptance** — Approved pilot data replay from a clean clone, verified DagsHub/DVC and MLflow integration, PostgreSQL migration and load checks, and documented provenance, rights, quality and coverage. Phase 2 requires a cleared SkillSpan release and a lawful route to India-specific evaluation text. If the posting feed is still unavailable, the pilot can validate ingestion infrastructure, with longitudinal forecasting tracked as a separate unmet dependency.

## Phase 2 — NLP and taxonomy

1. Pin SkillSpan and reproduce its official splits. Validate posting grouping across splits and report release differences. Write Label Studio guidelines for hard skills, soft skills, tools, knowledge, required versus preferred status and ambiguous mentions. Sample permitted Indian postings by provider, region and role. Use two annotators with adjudication, report agreement, and seal the evaluation partition by posting/deduplication group. Obtain separate labelled test sets before reporting transfer to curricula or resumes.
2. Implement a deterministic alias baseline and BERT token classification. Use a fast tokenizer to align word labels to subtokens, ignore special tokens in loss, and reconstruct offsets and spans across windows. Use separate skill and knowledge BIO outputs to retain possible overlap. Tune on validation only.
3. Link extracted spans to versioned ESCO entries via exact aliases and MiniLM cosine candidates. Tune decision thresholds on annotated mappings, abstain for ambiguous cases, and track unmapped phrases for review. Keep extraction confidence and mapping confidence separate.
4. Report exact-span precision, recall and F1 by label and domain, mapping top-k accuracy and acceptance/abstention, and end-to-end performance on the sealed India set. Log seed, parameters, source revisions, metrics and model artifacts to MLflow. Publish a model card with failure slices and known limitations.

**Acceptance** — Reproducible benchmark and documented India evaluation against a baseline. Release thresholds for extraction and linking are set using sample size and downstream error costs before opening the evaluation set.

## Phase 3 — Demand forecasting

1. Materialise separate calendar-month series by skill, occupation and region with recorded denominators and coverage. Analyse trend, seasonality, outliers, sparsity and cohort breaks. Maintain a history ledger of when observations and revisions were available.
2. Use expanding rolling origins with a later untouched evaluation period. Compare last observed value and 12-month seasonal-naive forecasts whenever eligible. Evaluate Prophet and XGBoost with within-fold transformations and lagged inputs. Evaluate LSTM if training coverage and compute permit a fair comparison, and document eligibility and benchmark results. Consider TFT only after simpler models show a clear limitation. Build features and tune models within the information cutoff for each origin.
3. Compare forecasts on the same origins at 3, 6 and 12 months. Track MAE, scale-aware error where defined, bias and errors by volume tier. Assess interval coverage and width by horizon using errors from earlier origins or model-supported intervals. Record feature importance, component behavior and stability. Select a model per eligible cohort and horizon against the baseline, with fallback to the simpler model where lift is weak.
4. Publish an API contract for demand, forecast curves, target horizon, observed coverage, uncertainty and model version. Return an explicit unavailable status where data fails eligibility. Implement serving integration in Phase 5.

**Proposed readiness** — At least 24 comparable training months for testing annual seasonality and at least three eligible held-out rolling origins per published horizon, with distinct tuning and evaluation evidence. A practical 12-month track starts with roughly 38 comparable months for three consecutive origins after 24 training months, before allowing extra history for tuning, missingness or separate holdout periods. Freeze segment-specific thresholds using observed coverage before model comparison. Insufficient history leaves descriptive analytics available while forecasts remain unavailable.

## Phase 4 — Supply, gaps and recommendations

1. Load approved AISHE tables, map programme and curriculum versions to taxonomy concepts, and record observed graduate counts separately from exposure and competence assumptions. Add lawful assessment or volunteer profile evidence when available, measure sampling bias, and calibrate uncertainty across cohorts. Use PLFS for context.
2. Align supply to forecast cohorts and windows, validate conversion parameters, propagate uncertainty and compute SGI from comparable inputs. Test edge cases, scaling invariance, ranks and sensitivity to adjustment factors. Compare approved supply proxies against independent observations where available.
3. Generate student learning paths, institution curriculum priority reports and policy skill-gap rankings with rules and supporting evidence. Validate explanations with representative domain users and review emerging-skill alerts against alias changes and provider coverage.

**Acceptance** — Documented, traceable estimates with sensitivity checks. Publish an SGI only for evidence-backed comparable cohorts. Report uncalibrated supply evidence and missing inputs separately.

## Phase 5 — Application and production operations

1. Extend the existing Streamlit entry point and Plotly components into student, institution, policy and administrator experiences. Deliver trends, emerging skills, skill comparisons, regional and occupation filters, forecasts and uncertainty, shortage/surplus, learning paths, curriculum gaps and model-performance views with honest empty states.
2. Implement FastAPI serving, database reads, identity integration, role checks and release metadata. Test permissions across roles and data restrictions. Package with Docker and wire CI with lint, tests, migration checks, artifact validation and explicit deploy promotion.
3. Schedule ingestion, quality checks and eligible model runs. Monitor availability, latency, pipeline freshness, missingness, mapping coverage, forecast error and interval coverage as actuals arrive. Verify deployment and rollback with versioned artifacts and retention rules.

**Acceptance** — Verified integration and role journeys, reproducible release with deployment and recovery instructions, monitored scheduled runs, versioned model and data artifacts, and an end-to-end report covering all enabled capabilities and their limits.

## Review and documentation throughout

At phase entry, inspect the checkout, documentation, previous outputs and missing requirements. Present the phase-specific plan, dependencies, risks and external approvals. Work through the plan in order and verify outputs before promoting releases. Use `codex/<scope>` branches and descriptive, scoped commits with review before landing on `main`. Push approved changes and permitted DVC artifacts to the configured destinations.

Maintain the README, PROJECT_STATUS, PROJECT_ARCHITECTURE, DATASET_CATALOG, and DATA_LICENSES from planning. Start DATA_DICTIONARY, PIPELINE_DOCUMENTATION, TESTING_REPORT, KNOWN_LIMITATIONS, CHANGELOG and EXPERIMENT_LOG in Phase 1. Introduce MODEL_CARD as models are evaluated, API_DOCUMENTATION as contracts are designed, and DEPLOYMENT_GUIDE as environments are made reproducible. Each completion report records changed files, commands, actual test results, data and model versions, unresolved risks and next prerequisites.

| Dependency | Required evidence |
| --- | --- |
| DagsHub | Owner/repository URL, intended visibility, contributor credentials configured outside Git, and consent for the audited Git history and permitted artifacts to be hosted. |
| Longitudinal demand | Repeatable and permissioned coverage with enough comparable months. Jobspiq supports the initial descriptive pilot while this dependency is investigated. |
| India-specific NLP | Permission to use posting text, access to annotators and reviewers, and adequate sample sizes across supported sources and segments. |
| Supply and privacy | Publisher and institution permissions, cohort definitions, evidence for competence and availability assumptions, and approved handling of learner data. |
| Production | Hosting and deployment permissions, identity provider, runtime budget, alert owners and a rollback target. |
