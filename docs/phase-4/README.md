# Phase 4 · Skill supply, gaps and recommendations

Phase 4 compares qualified entrants and entry-level demand on a common monthly flow scale. It provides curriculum mapping, aggregate supply estimation, the Skill Gap Index (SGI), ranked outputs and deterministic recommendations for students, institutions and policymakers.

## Measurement and privacy

Supply combines available entrant projections and representative assessment pass rates across disjoint strata. Demand converts the Phase 3 skill share to entry-level seats using an aligned eligible-posting volume and an audited seats-per-posting calibration. Both sides must match the occupation, region, month, taxonomy and population. `SGI = (D − S) / (D + S)`. For the illustrative inputs 80 and 40, SGI is 0.3333. Missing values and a zero denominator produce an unavailable or undefined result. Rankings use uncertainty scenarios and require directional stability.

The curriculum adapter parses PDF, DOCX and text markup, tracks institutions and academic years, and permits reviewed taxonomy disambiguation. The 2016–17 IISc pilot documents C++ exposure in one course. The separately scoped learner adapter accepts consented pre-redacted tags, excludes expired/withdrawn consent, and suppresses small cells and their complements. Raw learner documents and local review files remain restricted.

## Run and verify

```powershell
py -3.13 -m venv .venv-phase4
$python = '.\.venv-phase4\Scripts\python.exe'
& $python -m pip install -r requirements-phase4.txt
& $python -m pytest -q tests/test_phase4.py
& $python -m uvicorn corenex.supply.service:app --host 127.0.0.1 --port 8012
```

Restore `data/phase4-public.dvc` to read the three published curriculum and readiness outputs. Follow the runbook to reproduce the IISc extraction and build an aggregate release. Set `CORENEX_GAP_RELEASE` to the generated approved artifact and `CORENEX_CURRICULUM_CATALOG` to a complete reviewed catalogue where applicable. Use `/v1/supply/readiness` to inspect eligibility.

## Acceptance and handoff

The report and tests verify the formula, alignment and sensitivity, curriculum review, privacy suppression and role-specific recommendation logic. No approved comparable assessed entrant series or market forecasts were available, so there are no real market SGI values or recommendations. Faculty agreement and user usefulness ratings remain unmeasured. Phase 5 consumes the service outputs and displays insufficient evidence wherever a release has no eligible result.

[Phase 4 report](../PHASE4_REPORT.md) · [Runbook and privacy policy](../PHASE4_RUNBOOK.md) · [IISc outline](https://cds.iisc.ac.in/wp-content/uploads/DS286.AUG2016.L1.Introduction.pdf) · [Phase 4 GitHub branch](https://github.com/priyxnshi/CoreNex/tree/codex/phase-4-skill-supply) · [DagsHub readiness audit](https://dagshub.com/priyxnshi/CoreNex.mlflow/#/experiments/3/runs/114587150d3e4f5b843071107a6ffb22)
