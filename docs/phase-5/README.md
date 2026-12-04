# Phase 5 · Integrated CoreNex application

Phase 5 joins the acquisition and warehouse layers, Phase 2 NLP, Phase 3 forecasting and Phase 4 supply and gap analysis. The production-style application uses a primary Streamlit workspace, a versioned FastAPI gateway and PostgreSQL-backed sessions, roles and auditing.

## Application and deployment

| Layer | Entry point and responsibilities |
| --- | --- |
| Dashboard | `streamlit_app.py` provides the student, institution, policymaker and administrator workspaces, evidence provenance, downloads and an optional labelled synthetic sandbox. |
| Gateway | `corenex.platform.api:app` owns validation, authorization, evidence-aware responses, and in-process calls to the earlier services. |
| Storage and deployment | `migrations/004_phase5_access.sql`, `corenex.platform.ops` and `compose.yaml` initialize the warehouse and restricted runtime account. The dashboard receives no database credentials. |
| Monitoring and release | Prometheus collects local service health and performance. The drift CLI compares versioned aggregate distributions and scores matured outcomes. GitHub Actions checks code, integration, dependencies and container builds. Production readers verify approval references and artifact fingerprints. |

The dashboard retrieves observed coverage or validated evidence from the backend. The synthetic mode exercises forecast curves, intervals and SGI with separately labelled data and is disabled in production. Role controls isolate private student profiles, scope institution accounts, and audit administrator account changes.

## Run and verify

Use the deployment guide to restore approved DVC outputs, provision database credentials and bootstrap the first administrator. Then choose a local Windows run or Compose on a Docker host.

```powershell
docker compose --env-file .env.phase5 up --build -d
docker compose --env-file .env.phase5 ps
```

Open [the local dashboard](http://localhost:8501). In a separately provisioned test environment, `python -m pytest -q tests/test_phase5.py` checks the gateway, approval handshake, synthetic mode and frontend dispatch. With a disposable database and `CORENEX_TEST_DSN`, it also verifies the real role, session and PostgreSQL access controls. The full release report covers Phase 1 warehouse load, real Phase 2 BERT smoke, role dashboards, DVC status and local verification limits.

## Release status

See the release candidate, linked evidence manifest and DagsHub code and audit records below. The integrated app and synthetic workflow can be exercised locally. Actual monthly India IT forecasts, comparable assessed supply, faculty review, usefulness ratings and a public production deployment remain open.

[Phase 5 release report](../PHASE5_REPORT.md) · [Deployment guide](../DEPLOYMENT_PHASE5.md) · [User guide](../USER_GUIDE_PHASE5.md) · [GitHub prerelease](https://github.com/priyxnshi/CoreNex/releases/tag/v0.5.0-rc2) · [DagsHub experiments](https://dagshub.com/priyxnshi/CoreNex.mlflow/#/experiments)
