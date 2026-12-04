# Experiment log

Phase 1 tracks data preparation versions and quality. Model experiments begin after the Phase 1 review. The `track` command records the Git revision, DVC lock checksum, source revisions, raw hashes and dataset counts in the configured MLflow store. [Reproduction and credentials](PIPELINE_DOCUMENTATION.md)

The local MLflow SQLite run for the reproduced Phase 1 code and DVC lock at commit `47539ff` completed as `b977d783a1084739bba462d3014a99d7`. DagsHub records a finished remote run for revision `31fb69f` with five row-count metrics and ten source parameters. [Remote MLflow run](https://dagshub.com/priyxnshi/CoreNex.mlflow/#/experiments/0/runs/063de250620d487684c819c25a38eb6c)
