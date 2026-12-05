# CoreNex

**AI-Enabled Labour Market Intelligence and Skill Demand-Supply Forecasting Engine**

CoreNex starts with information technology and software roles in India. It will turn permitted job-market and education evidence into skill trends, demand forecasts, supply estimates, and explainable recommendations for learners, institutions, and policy users. The project supports experiential learning for SDG 9, Target 9.5.

The primary application is the CoreNex web portal, served at `/` by the versioned FastAPI gateway with PostgreSQL-backed workspaces. Start with the [deployment guide](docs/DEPLOYMENT_PHASE5.md) or [user guide](docs/USER_GUIDE_PHASE5.md). See the [design guidelines](UI_UX_GUIDELINES.md), [portal verification and screenshots](docs/UI_TESTING_REPORT.md), and [platform release report](docs/PHASE5_REPORT.md).

## Run locally

- **Windows with Python and PostgreSQL.** Follow the [Windows setup](docs/DEPLOYMENT_PHASE5.md#windows-local-run), then open [CoreNex on port 8050](http://127.0.0.1:8050/).
- **Docker Compose.** Follow the [Compose setup](docs/DEPLOYMENT_PHASE5.md#compose), then open [CoreNex on port 8501](http://localhost:8501/).

The public portal is available without an account. Use an account provisioned during setup to sign in and open its role workspace. See the [local verification steps](docs/DEPLOYMENT_PHASE5.md#verify-the-local-run).

## Phase guides

| Phase | Detailed README |
| --- | --- |
| 1 | [Data foundation](docs/phase-1/README.md) |
| 2 | [Skill extraction and taxonomy linking](docs/phase-2/README.md) |
| 3 | [Monthly skill-demand forecasting](docs/phase-3/README.md) |
| 4 | [Skill supply, gaps and recommendations](docs/phase-4/README.md) |
| 5 | [Integrated application and deployment](docs/phase-5/README.md) |

## Project documentation

- [Project architecture](PROJECT_ARCHITECTURE.md) covers system boundaries, data contracts, and technical choices.
- [Implementation plan](docs/IMPLEMENTATION_PLAN.md) covers the proposed repository layout, execution order, and phase acceptance criteria.
- [Dataset catalogue](DATASET_CATALOG.md) records the source investigation and intended uses.
- [Data licences](DATA_LICENSES.md) records permissions and storage decisions.
- [Project status](PROJECT_STATUS.md) records the active milestone and outstanding data requirements.
- [Phase 1 setup and reproduction](PIPELINE_DOCUMENTATION.md) covers the Windows environment, Prefect, PostgreSQL, DVC and DagsHub configuration.
- [Phase 1 source research](DATA_SOURCE_RESEARCH.md) and [data dictionary](DATA_DICTIONARY.md) describe the acquired releases and schemas.
- [Phase 1 report](docs/PHASE1_REPORT.md) records validation, tests and open acceptance gates.
- [Phase 2 runbook](docs/PHASE2_RUNBOOK.md), [annotation protocol](docs/PHASE2_ANNOTATION.md) and [skill extraction API](API_DOCUMENTATION.md) describe the NLP workflow.
- [Phase 2 report](docs/PHASE2_REPORT.md) and [model card](MODEL_CARD.md) record measured performance and open acceptance criteria.
- [Phase 3 report](docs/PHASE3_REPORT.md) and [forecasting runbook](docs/PHASE3_RUNBOOK.md) cover the monthly skill-demand engine, rolling-origin evaluation and data-readiness findings.
- [Phase 4 report](docs/PHASE4_REPORT.md) and [supply runbook](docs/PHASE4_RUNBOOK.md) cover the curriculum pilot, comparable flow methodology, SGI, recommendations and remaining evidence gates.

This checkout contains a historical Streamlit prototype, weekly demand artifacts, and an earlier [UI completion report](docs/PHASE3_COMPLETION_REPORT.md). The current five-phase roadmap starts after the architecture, source strategy, and repository layout have been reviewed.
