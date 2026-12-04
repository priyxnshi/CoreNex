# Phase 3 · Monthly skill-demand forecasting

Phase 3 prepares comparable calendar-month skill-share series, evaluates forecasting candidates with rolling origins, and serves versioned 3-, 6-, and 12-month forecast releases when the data supports them.

## Target and model evaluation

The target is distinct eligible postings mentioning a standardized skill divided by the number of eligible postings in the same calendar month and geography/occupation cohort. The input contract requires canonical posting IDs, pinned taxonomy versions and verified availability dates. A true observed zero requires a nonempty, completely scanned cohort. Partial or missing months carry null values.

The evaluator requires at least 24 contiguous complete training months and separate candidate-selection and reporting origins. Models see a common window per series and horizon. Candidates include last observation, seasonal naive, a three-month mean, Prophet, recursive XGBoost and a direct LSTM with a longer history gate. Results include MAE, RMSE, MAPE, sMAPE, WAPE and bias; calibrated end-horizon intervals require enough selection residuals. Prophet trend/seasonality and XGBoost first-step TreeSHAP are available from the candidate outputs.

## Run and verify

```powershell
py -3.13 -m venv .venv-phase3
$python = '.\.venv-phase3\Scripts\python.exe'
& $python -m pip install -r requirements-phase3.txt
& $python -m pytest -q tests/test_phase3.py
& $python -m uvicorn corenex.forecasting.service:app --host 127.0.0.1 --port 8011
```

`GET /v1/forecasts/readiness` returns the source audit. `GET /v1/forecasts` takes a standardized `skill_id` and the requested `horizon`, with optional `geography` and `occupation`. Use the runbook bundle contract to train against a rights-reviewed, immutable posting extract. `CORENEX_FORECAST_RELEASE` selects the generated release for serving. Verify the LSTM in the separate CPU PyTorch environment.

## Acceptance and handoff

The audited release contains **zero eligible market forecast series**. Three Jobspiq dates, each with 76 reported skills, support a descriptive chart and rolling active-posting comparisons. The snapshots lack compatible calendar-month denominators, and the first two overlap. The historical repository series also lacks verified India IT coverage and posting denominators. The API reports `insufficient_history` until eligible data is configured. Real forecast accuracy and the three-month error target remain unevaluated. Phase 4 additionally needs calibrated entry-level seats to compare demand against supply.

[Phase 3 report and source leads](../PHASE3_REPORT.md) · [Forecast runbook and bundle contract](../PHASE3_RUNBOOK.md) · [Phase 3 GitHub branch](https://github.com/priyxnshi/CoreNex/tree/codex/phase-3-skill-forecasting) · [DagsHub readiness audit](https://dagshub.com/priyxnshi/CoreNex.mlflow/#/experiments/2/runs/67465e26f4bc423f9b06a72ca0fc91c4)
