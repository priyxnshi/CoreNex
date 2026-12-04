# Phase 2 skill extraction API

Start locally from CoreNex with the versioned ESCO index and the local trained checkpoint.

```powershell
& .\.venv-phase2\Scripts\python.exe -m uvicorn corenex.nlp.service:app --host 127.0.0.1 --port 8010
```

`GET /health` gives the loaded extractor and taxonomy versions and taxonomy scope. `POST /v1/skills/extract` accepts a `text` string up to 24,000 characters and optional `document_kind` of `job_description`, `job_title`, `resume`, `syllabus`, or `curriculum`. The default is `job_description`. Resume and curricula evaluation requires separately approved data.

```powershell
$body = @{ text = 'Proficiency in Python and SQL is required.'; document_kind = 'job_description' } | ConvertTo-Json
Invoke-RestMethod http://127.0.0.1:8010/v1/skills/extract -Method Post -ContentType 'application/json' -Body $body
```

Each result carries its phrase, fine-grained category, original extraction head, half-open span, model confidence, mapping status, accepted taxonomy item when available, and ranked alternatives. Offsets are Unicode code points in the echoed normalized text. Raw HTML offsets can change during normalization. The BERT score averages selected token probabilities and is uncalibrated. Mapping confidence is the retrieval score and uses a separate abstention threshold. The dictionary intentionally returns null for extraction confidence. Weak or ambiguous mappings preserve the extracted phrase and suggest a review reason. These review flags are not market emergence measurements.

Health and extraction responses report the applied `span_thresholds`. The validated SkillSpan checkpoint uses 0.75 for skill spans and 0.65 for knowledge spans. The API selects that filter by checkpoint checksum. Other checkpoints and the dictionary return an empty filter.

Configure `CORENEX_EXTRACTOR=dictionary` explicitly to run without the local BERT checkpoint. Override `CORENEX_TAXONOMY` or `CORENEX_BERT_PATH` for local artifact placement. Unsupported text and malformed payloads receive HTTP 422. Startup checks model and index availability. Request logging records only document kind, input length, mode and result count.

# Phase 3 forecasting API

Start from the repository with the Phase 3 environment and its [runbook](docs/PHASE3_RUNBOOK.md).

```powershell
& .\.venv-phase3\Scripts\python.exe -m uvicorn corenex.forecasting.service:app --host 127.0.0.1 --port 8011
Invoke-RestMethod 'http://127.0.0.1:8011/v1/forecasts/readiness'
Invoke-RestMethod 'http://127.0.0.1:8011/v1/forecasts?skill_id=example&horizon=3&geography=ALL&occupation=ALL'
```

`GET /v1/forecasts` requires a standardized `skill_id` and a `horizon` of 3, 6 or 12 months. `geography` and `occupation` accept bundle codes and default to `ALL`. Unsupported horizons or malformed inputs return HTTP 422. A cohort with insufficient history returns HTTP 200, `status=insufficient_history`, the reason and known coverage, and an empty future curve.

A configured forecast release can return the observed month and share history, forecast month and share pairs, end-horizon interval and nominal coverage where fitted, model version, evaluation metrics, data coverage, taxonomy and source versions, and timestamp and information cutoff. Shares use fractions between 0 and 1. `GET /v1/forecasts/readiness` reports the checked public evidence and the currently loaded forecast release state.

# Phase 4 supply and gaps API

Run `corenex.supply.service:app` as described in the [Phase 4 runbook](docs/PHASE4_RUNBOOK.md). `GET /v1/supply/readiness` summarizes approved data and loaded evidence. `GET /v1/curricula/institutions` takes `institution` and `academic_year` and returns documented topic coverage.

| GET route | Purpose |
| --- | --- |
| `/v1/supply/estimates` | Supply estimate for `skill_id`, when eligible. |
| `/v1/gaps` | Comparable demand, supply, SGI and sensitivity for `skill_id`. |
| `/v1/gaps/rankings/{direction}` | `shortage`, `surplus` or `balanced` groups. |
| `/v1/gaps/emerging` | Skills with the Phase 3 sustained-growth signal and positive forecast share change. |
| `/v1/gaps/signals/{signal}` | `highest_demand`, `growing`, `declining`, `uncertain` or `insufficient` groups. |
| `/v1/recommendations/students` | Transparent learning priorities for the target cohort. |
| `/v1/recommendations/institutions` | Curriculum gaps for `institution` and `academic_year` with a matching complete review. |
| `/v1/policy/regions` | Region-scoped training investment signals. |

The market endpoints take `geography`, `occupation`, `month` (first of the calendar month), `horizon` (3, 6 or 12), `taxonomy`, and `crosswalk`. Lists take an optional `limit` up to 100. Responses carry status, reason, release version, generation timestamp and result items. Insufficient evidence returns HTTP 200 with a reason, while invalid months and horizons return HTTP 422. The aggregate release includes evidence references and the versions used to produce each estimate. [Comparison methodology](docs/PHASE4_REPORT.md)
# Phase 5 gateway

The integrated backend provides `/health/live` and `/health/ready`. Sign in with `POST /v1/session` (`username`, `password`) and pass the opaque session as `Authorization: Bearer <token>`. Use `GET /v1/me` and `DELETE /v1/session` to inspect and end a session. API docs are available in development at `/docs`.

| Routes | Purpose |
| --- | --- |
| `GET`, `PUT /v1/profile` | A student's own list of self-reported ESCO skill IDs. |
| `POST /v1/skills/extract`, `POST /v1/taxonomy/map` | In-memory extraction of approved job or institution syllabus text and versioned phrase mapping. |
| `GET /v1/occupations`, `GET /v1/occupations/skills` | Linked ESCO occupation and standardized skill reference. |
| `GET /v1/demand/history`, `GET /v1/demand/forecast` | Phase 3 history and forecast by skill, geography, occupation and horizon. |
| `GET /v1/market/readiness`, `/v1/market/snapshots`, `/v1/market/regions` | Evidence gates, provider snapshots and policy-role regional listing coverage. |
| `GET /v1/analysis/{operation}` | `supply`, `gap`, `shortages`, `surpluses`, `balanced`, `emerging`, `students`, `institutions` and `policy`. Uses the aligned Phase 4 cohort fields and role scopes. |
| `GET /v1/curriculum` | Reviewed or historical curriculum evidence. Institution accounts are locked to their assigned institution. |
| `GET /v1/admin/status`, `/v1/admin/audit`, `GET` and `POST /v1/admin/users`, `DELETE /v1/admin/users/{account_id}` | Administrator-only operational metadata, actor/target audit and account management. |
| `GET /v1/demonstration` | Authenticated synthetic outcomes available only in demonstration mode. |
| `GET /metrics` | Prometheus scrape with an independently configured monitoring token. |

Use HTTP 401 for invalid sessions, 403 for a denied role, 422 for invalid input, 429 for request throttling and 503 for unavailable infrastructure or unconfigured NLP. Calibrated analytical abstention uses the underlying Phase 3/4 evidence status and is a valid HTTP 200 response. [Local and Compose deployment](docs/DEPLOYMENT_PHASE5.md)
