# Experiment log

Phase 1 tracks data preparation versions and quality. Model experiments begin after the Phase 1 review. The `track` command records the Git revision, DVC lock checksum, source revisions, raw hashes and dataset counts in the configured MLflow store. [Reproduction and credentials](PIPELINE_DOCUMENTATION.md)

The local MLflow SQLite run for the reproduced Phase 1 code and DVC lock at commit `47539ff` completed as `b977d783a1084739bba462d3014a99d7`. DagsHub records a finished remote run for revision `31fb69f` with five row-count metrics and ten source parameters. [Remote MLflow run](https://dagshub.com/priyxnshi/CoreNex.mlflow/#/experiments/0/runs/063de250620d487684c819c25a38eb6c)

## Phase 2

- Frozen-checkpoint follow-up selected skill and knowledge thresholds of 0.75 and 0.65 on validation. Rescoring the existing test split yielded 0.326 exact-span F1. [Follow-up report](reports/phase2/skillspan-confidence-followup.json), [DagsHub run](https://dagshub.com/priyxnshi/CoreNex.mlflow/#/experiments/1/runs/f4108da76c58462b84fecb1532eedc93)

- Unbucketed CPU diagnostic `809aa51391374ef0900689aa74f36c5c` completed one validation epoch (F1 0.216), then stopped while training efficiency was revised. Test scoring was reserved for the benchmark run.
- The benchmark run `562602b082db447da344c1166a6f8444` used seed 41, six epochs, length-bucketed batches, a two-layer uncased Google BERT and pinned SkillSpan. The reported elapsed wall time is 14,633 seconds and includes a large gap between the last two epoch timestamps. Treat the duration as elapsed time for this run. Epoch six scored 0.294 test F1. [Metrics and exact revisions](reports/phase2/skillspan-evaluation.json), [DagsHub run](https://dagshub.com/priyxnshi/CoreNex.mlflow/#/experiments/1/runs/cb781229ca304e4592ef29ab56d8148c)
# Phase 5 integration audit

The `CoreNex Phase 5 Integration` experiment records the code revision, package evidence manifest, DVC pointer checksums, linked ESCO and embedding versions, and evidence readiness. The audit measures no new real market forecasts or production model promotions. [DagsHub experiments](https://dagshub.com/priyxnshi/CoreNex.mlflow/#/experiments)
