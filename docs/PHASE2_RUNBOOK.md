# Reproduce the Phase 2 benchmark and API

Use the verified Phase 1 release and its `approved` DVC data. Keep the Phase 2 Python environment separate from the dashboard and Phase 1 environments. This runbook uses CPU PyTorch on Python 3.13 for Windows.

```powershell
Set-Location C:\CoreNex
py -3.13 -m venv .venv-phase2
& .\.venv-phase2\Scripts\python.exe -m pip install -r requirements-phase2.txt
& .\.venv-phase2\Scripts\python.exe -m pip check
```

The benchmark resolves the immutable Phase 1 SkillSpan files and verifies every checksum before loading them. Acquire missing files with the Phase 1 benchmark command. Its expected nonzero check records the known upstream orphan tag. Phase 2 excludes that row in memory, leaves all original files intact, and writes the exclusions explicitly.

```powershell
$env:MLFLOW_ALLOW_FILE_STORE = 'true'
$env:MLFLOW_TRACKING_URI = 'file:///C:/CoreNex/data/phase2-local/mlruns'
$env:PYTHONIOENCODING = 'utf-8'
& .\.venv-phase2\Scripts\python.exe -m corenex.nlp.train
```

Use `--checkpoint` with a new local path for a second run. The default checkpoint is `data/phase2-local/bert`. Use DagsHub OAuth and the tracked Phase 2 reports to publish aggregate evidence. The benchmark source files, Hugging Face cache, and learned weights are local. Review downstream redistribution conditions before publishing weights.

Length-bucketed batches reduce CPU padding while preserving a seeded order. Run `python -m corenex.nlp.inspect_errors` with the Phase 2 interpreter after training to inspect attributed false positives and false negatives locally. For remote tracking, set the authenticated MLflow environment used by Phase 1 and run `python -m corenex.nlp.tracking` with the Phase 2 interpreter. This publishes the run's aggregate metrics and checksums.

## ESCO and FAISS

For the released software-developer index and normalized English skills pillar, use the authenticated Phase 1 DVC executable to run `dvc pull -r dagshub data/phase2-esco.dvc data/phase2-taxonomy.dvc`. To rebuild the linked index:

```powershell
& .\.venv-phase2\Scripts\python.exe -m corenex.nlp.esco --linked
& .\.venv-phase2\Scripts\python.exe -m corenex.nlp.build_taxonomy --scope linked
```

Acquire the full skills pillar with `python -m corenex.nlp.esco` using the Phase 2 interpreter. To inspect a complete English concept release without changing the validated index, use `--scope full --concepts-only --output data/phase2-local/full-esco` with the build command. The source records preserve every page’s immutable hash, version and URL. Only the Phase 1 software-developer occupation relationships are integrated. If building a full-pillar index, provide a separate output path, run its own mapping evaluation, and configure the API to use that path explicitly.

## Verify

```powershell
$env:CORENEX_TEST_NLP_ARTIFACTS = '1'
& .\.venv-phase2\Scripts\python.exe -m pytest -q tests/test_phase2.py
```

See [API documentation](../API_DOCUMENTATION.md) for local serving and [India annotation](PHASE2_ANNOTATION.md) for the separate test corpus workflow. Keep private source records and learner data out of both public remotes.
