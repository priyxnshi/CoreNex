# Phase 2 · Skill extraction and taxonomy linking

Phase 2 identifies skill and knowledge spans in English text and links accepted mentions to standardized ESCO IDs. It provides a dictionary baseline, a compact CPU BERT extractor and a versioned linker with abstention for weak or ambiguous matches.

## How it works

1. Normalize the input and tokenize technology names with stable character offsets.
2. Extract skill and knowledge spans with the selected model. The BERT confidence filter is tied to its checkpoint checksum and was selected on validation data.
3. Retrieve candidate ESCO concepts using aliases and a FAISS index of pinned all-MiniLM-L6-v2 embeddings. Apply the configured threshold and margin before accepting a match.
4. Return spans, extraction confidence, mapping confidence, alternatives and review reasons. The deployed linked index contains 108 software-developer concepts. The normalized full pillar contains 14,359 active English skills and is a separate artifact.

## Run and verify

Restore the approved taxonomy pointer through DVC. Use the runbook to prepare a local licensed checkpoint or select dictionary inference.

```powershell
py -3.13 -m venv .venv-phase2
$python = '.\.venv-phase2\Scripts\python.exe'
& $python -m pip install -r requirements-phase2.txt
& $python -m pytest -q tests/test_phase2.py
$env:CORENEX_EXTRACTOR = 'dictionary'
& $python -m uvicorn corenex.nlp.service:app --host 127.0.0.1 --port 8010
```

Use `GET /health` to check the loaded extractor and taxonomy. Send permitted English descriptions to `POST /v1/skills/extract`. The full artifact test can run with `CORENEX_TEST_NLP_ARTIFACTS=1` when the BERT checkpoint and linked index are installed. Authorized training uses `python -m corenex.nlp.train`. Private training text and locally fine-tuned weights remain outside shared Git and DVC unless their specific rights have been approved.

## Evaluation and handoff

The held-out English SkillSpan exact-span F1 is **0.326** for filtered BERT, **0.294** for unfiltered BERT and **0.176** for the dictionary. The **0.70** target remains unmet. The online review found no India IT corpus covering both reuse rights and adjudicated human spans. The Label Studio protocol uses duplicate-group splits and a sealed India holdout when eligible material becomes available. Phase 3 consumes reviewed standardized skill observations, and Phase 4 uses the extractor for documented curriculum exposure.

[Phase 2 report](../PHASE2_REPORT.md) · [Runbook](../PHASE2_RUNBOOK.md) · [Annotation and source review](../PHASE2_ANNOTATION.md) · [India sources](../PHASE2_INDIA_SOURCE_REVIEW.md) · [Phase 2 GitHub branch](https://github.com/priyxnshi/CoreNex/tree/codex/phase-2-skill-intelligence) · [DagsHub MLflow benchmark](https://dagshub.com/priyxnshi/CoreNex.mlflow/#/experiments/1/runs/f4108da76c58462b84fecb1532eedc93)
