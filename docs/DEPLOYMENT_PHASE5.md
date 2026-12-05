# Deploy CoreNex Phase 5

The public portal and role workspaces are served by `corenex.platform.api:app`. PostgreSQL is the persistence layer. The original Phase 5 Streamlit workspace and the historical prototype remain available separately. Start with a local run or Compose on a small VM. The CPU model runs locally with its artifacts available. A public deployment needs a reverse proxy with HTTPS that preserves the public host, restricted administration and a review of retention, allowed origins and capacity. Kubernetes is unnecessary for this release's scope.

## Windows local run

From CoreNex, prepare versioned assets with the authenticated DVC setup in [pipeline documentation](../PIPELINE_DOCUMENTATION.md). `dvc pull -r dagshub phase1_prepare data/phase2-taxonomy.dvc data/phase3-public.dvc data/phase4-public.dvc` retrieves the approved evidence. Use the Phase 2 runbook to prepare a local authorized BERT checkpoint, or select dictionary extraction. For installation and the live run:

```powershell
py -3.13 -m venv .venv-phase5
$python = '.\.venv-phase5\Scripts\python.exe'
& $python -m pip install -r requirements-phase5.txt
```

Create an empty PostgreSQL database for CoreNex using a locally administered instance. Use separate owner and runtime DSNs. The runtime URL must authenticate as `corenex_runtime`. Load secrets into the environment from appropriately protected files via `CORENEX_OWNER_DSN_FILE`, `CORENEX_APP_DSN_FILE` and `CORENEX_DB_APP_PASSWORD_FILE`. The last two must contain the same service password. Keep DSNs out of terminal history and source control.

```powershell
& $python -m corenex.platform.ops migrate --load-warehouse
& $python -m corenex.platform.ops account admin administrator
& $python -m corenex.platform.ops account learner student
& $python -m corenex.platform.ops account faculty institution --institution 'Indian Institute of Science'
& $python -m corenex.platform.ops account policy policymaker
```

Set `CORENEX_ENABLE_NLP=1` only with the installed NLP dependencies and the pinned index. Set `CORENEX_EXTRACTOR=dictionary` for the approved lexical extractor, or `bert` with the licensed checkpoint under `CORENEX_BERT_PATH`. For offline embedding inference point `CORENEX_SENTENCE_MODEL` to a local snapshot of the pinned embedding revision.

In the API terminal:

```powershell
$env:CORENEX_MODE = 'development'
$env:CORENEX_ENABLE_NLP = '1'
& $python -m uvicorn corenex.platform.api:app --host 127.0.0.1 --port 8050 --no-access-log
```

Open the primary portal at [localhost port 8050](http://127.0.0.1:8050/). Use this same origin for sign-in and workspaces. Production sign-in requires HTTPS and a secure same-origin cookie. For the optional Phase 5 Streamlit compatibility workspace only, start a separate terminal from CoreNex:

```powershell
$python = '.\.venv-phase5\Scripts\python.exe'
$env:CORENEX_BACKEND_URL = 'http://127.0.0.1:8050'
& $python -m streamlit run streamlit_app.py --server.address 127.0.0.1 --server.headless true
```

Set `CORENEX_MODE=demonstration` on the API to enable the portal's synthetic sandbox. Set it on the compatibility workspace too if you run that client. Enable production only with a dedicated database, approved artifacts, backups, access controls, TLS at the reverse proxy and an appropriate retention schedule. The runtime uses single-process rate limits, so multi-worker deployments need a shared gateway limiter.

## Verify the local run

Leave the API running and use a separate PowerShell terminal. The four requests below should return HTTP 200. For Compose, change `$portalBase` to `http://localhost:8501` or your configured UI port.

```powershell
$portalBase = 'http://127.0.0.1:8050'
foreach ($route in @('/health/ready', '/', '/skill-demand', '/sign-in')) {
    $result = Invoke-WebRequest -Uri "$portalBase$route" -TimeoutSec 10 -ErrorAction Stop
    "$route returned $($result.StatusCode)"
}
```

Open `/sign-in` on the same origin and sign in with an account provisioned during setup. The example `learner`, `faculty`, `policy`, and `admin` accounts should open the Student, Institution, Policymaker, and Administrator workspaces respectively. If `/health/ready` fails, check PostgreSQL connectivity, the runtime DSN, and whether migration finished. Keep local credentials in protected files outside Git.

## Compose

Docker Engine and Compose v2 are required. Run in a clone with the DVC assets above. Generate credentials once and protect the secret directory with host filesystem permissions. On Windows, restrict its ACL to the operator. On Linux, the generator restricts the directory and makes each mounted file readable inside only the containers that receive it.

```powershell
py -3.13 deploy/generate_secrets.py
Copy-Item deploy/env.phase5.example .env.phase5
docker compose --env-file .env.phase5 up --build -d
docker compose --env-file .env.phase5 ps
docker compose --env-file .env.phase5 exec backend python -m corenex.platform.ops account admin administrator
```

Open [CoreNex on port 8501](http://localhost:8501/). Add `--profile legacy-ui` for the optional Streamlit workspace on port 8502 or `--profile monitoring` for Prometheus on port 9090. The database uses a named volume and remains on the internal bridge. A one-shot migration service applies SQL as owner and loads the approved warehouse release. Backend credentials can read selected warehouse tables, with column-only access for posting coverage, and have only the active account/session/profile/audit grants. Browser clients receive no database credentials. For NLP, set `CORENEX_ENABLE_NLP=true` at build time and `CORENEX_NLP_RUNTIME=1` at deploy time, then mount the approved artifacts at the paths in the example environment file. For production images set `CORENEX_API_IMAGE` to a reviewed registry digest and use `up --no-build`. Set `CORENEX_UI_IMAGE` only when deploying the optional compatibility workspace. Back up the named database volume and keep the mounted inputs immutable.

## Production model and release controls

Development and validation use separate datasets and MLflow experiments. Acceptance records must cover data rights, compatible cohorts, benchmark results, and an approver's review reference. To enable versioned artifacts in `production`, create an independently reviewed `approval.json` with known keys `taxonomy`, `embedding`, `nlp`, `forecast`, `gap` or `curriculum` for configured assets. Each entry requires `stage: approved`, `review_ref` and `sha256`. Compute each digest with `python -m corenex.platform.ops fingerprint <file-or-directory>`. A training run never updates this manifest. Serve it and the approved artifacts read-only. Retire a model by removing its release from the deployment or replacing it with an independently approved version. Deployments store artifacts outside the images and keep a previous approved image and artifact version for rollback.

GitHub Actions checks the Python code, PostgreSQL integration, frontend tests, container builds, and dependencies. The manual release workflow publishes images from an explicit tag to GHCR in the `production` environment. Configure that GitHub environment with required reviewers before using it. A host operator provisions deployment secrets and applies the approved image digests. No public host is provisioned by this repository. [Compose health ordering](https://docs.docker.com/compose/how-tos/startup-order) · [Compose secrets](https://docs.docker.com/compose/how-tos/use-secrets/)
