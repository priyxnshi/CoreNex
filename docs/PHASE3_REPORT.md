# Phase 3 forecasting report

**4 December 2026.** The forecasting engine, temporal evaluation and API are implemented. Market forecast acceptance is pending genuine, comparable Indian IT posting history. The available releases support zero eligible calendar-month skill series, so there are zero market model fits, scores or published forecasts.

## Phase 2 follow-up

The National Career Service research repository publishes 100 randomly selected title–description–skill combinations. The public sample provides document-level skill lists, while the acceptance set requires adjudicated human spans. The repository has no declared licence. The Role Radar card does not establish downstream rights to employer-authored text, and Headcount Labs explicitly excludes that text from its data licence. The source review found no qualifying India corpus. English SkillSpan exact-span F1 remains **0.326** with the validation-selected confidence filter versus the **0.70** target. [Source review](PHASE2_INDIA_SOURCE_REVIEW.md) · [NCS sample repository](https://github.com/sugatc/job-skills) · [Phase 2 benchmark](PHASE2_REPORT.md)

## Data readiness

| Input audited | Observation | Forecast eligibility |
| --- | --- | --- |
| Phase 1 PostgreSQL and Parquet | `analytics.posting_skill` and `analytics.monthly_demand` have zero rows. The audited release contains 786 Lynceus listings from one India IT inventory pull and no descriptions or posting-level skill links. | Listing dates alone cannot establish comparable monthly coverage or skill demand. |
| Phase 2 taxonomy | The audited cut has 108 ESCO concepts linked to software developer. The English model and taxonomy do not supply India posting observations. | IDs can index future approved measurements, with extractor and taxonomy versions pinned. |
| Jobspiq | 76 reported skills on each of 18 October, 1 November and 1 December 2026. Each snapshot measures trailing 30-day active postings. The first two overlap. | The public release does not supply consistent calendar-month posting denominators by skill, occupation or region. Use the three snapshots for descriptive comparisons. [Provider release](https://github.com/jobspiq/jobspiq-public/tree/4935575c715ce0da61baaec11a23d487eecb35e2) |
| Repository legacy aggregates | 11,779 skill-mention rows over 53 weeks, 26 December 2022 through 25 December 2023. | No verified consistent India IT cohort, posting denominators or reconciliation to the current taxonomy. |

The public DVC release includes an interactive chart of the top ten reported skills in the latest Jobspiq release, an unconnected comparison of the five leading skills across snapshots, the CSV and a machine-readable quality and provenance report. The chart measures a provider's active-posting share. Comparable market growth, decline, seasonality, regional and occupational differences, and emerging skills remain unmeasured. The preceding [UI completion report](PHASE3_COMPLETION_REPORT.md) documents a historical prototype using a different phase numbering scheme.

### Leads for additional history

- The World Bank documents an India/South Asia Lightcast dataset covering 2020 Q1 through 2025 Q3. Its package excludes the proprietary input. [World Bank reproducibility package](https://reproducibility.worldbank.org/catalog/624)
- TheirStack publishes India coverage and aggregate monthly counts. Its commercial posting feed is a lead for investigating dates, text rights and cohort completeness. [India coverage](https://theirstack.com/en/job-postings-data/india)
- Techmap advertises an India feed from January 2020. Its marketplace listing is a lead for investigating collection coverage, deduplication and permitted downstream retention. [Marketplace listing](https://aws.amazon.com/marketplace/pp/prodview-lyuky6jgbneaw)
- Naukri JobSpeak is monthly hiring-index context. Its public indices do not provide aligned per-skill eligible-posting denominators. [Publisher reports](https://www.naukri.com/blog/naukri-jobspeak-report/)

No source in this review supplied a rights-approved Indian IT series with comparable coverage, standardized skill counts and denominators. Forecast training requires a versioned posting-level export and availability dates, or an equivalent contract that can establish those facts.

## Method and evaluation

The target is the fraction of eligible distinct postings in a calendar month with at least one matched standardized skill mention. Coverage is explicit per national, regional, occupation and combined cohort. Missing and incomplete months and complete months with an empty denominator carry null shares. A recorded zero needs a nonempty, fully scanned cohort. Postings represent advertisements and do not measure realized hiring or headcount.

Each horizon requires a minimum 24 contiguous complete training months, six positive training months, at least three earlier selection origins and three later evaluation origins. The earlier targeted observations must have been released by the first evaluation cutoff. Candidates see the same forecast origins per series and horizon. Selection minimizes earlier MAE. The report retains paired errors and MAE, RMSE, MAPE with the nonzero count, sMAPE, WAPE and signed forecast bias. The nominal 80% end-horizon interval uses at least ten selection residuals. Empirical coverage is reported on the separate evaluation windows where possible. The 15% top-100 three-month error and improvement over seasonal naive are unevaluated.

Candidates include last observation, same month one year earlier, trailing-three-month mean, fixed monthly Prophet, a recursive lagged XGBoost and a direct LSTM gated at 72 complete months in every fold and the final fit. Prophet emits trend and yearly components. XGBoost emits gain and first-step TreeSHAP contributions in unclipped share units. The LSTM stores train-only scaling, weights and validation losses. Deep-model training, tuning, ensembles and TFT have no market evidence to support them in this release. Vintage-safe volume projections and holiday effects were not available. The protocol uses independent cohort models and calendar-month features.

[Forecasting runbook](PHASE3_RUNBOOK.md) · [API contract](../API_DOCUMENTATION.md)

## Published evidence

The versioned evidence contains the three descriptive outputs and the two additional pinned Jobspiq snapshots with their manifests. The DagsHub MLflow audit records 228 descriptive rows, zero eligible monthly skill series and zero market models or forecasts. [MLflow readiness audit](https://dagshub.com/priyxnshi/CoreNex.mlflow/#/experiments/2/runs/67465e26f4bc423f9b06a72ca0fc91c4)
