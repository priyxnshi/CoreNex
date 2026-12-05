"""Authenticated CoreNex gateway. Phase services stay inside the process."""

import logging
import os
import shutil
from collections import Counter, deque
from datetime import date, datetime
from threading import Lock
from time import monotonic
from typing import Annotated, Literal
from uuid import UUID

import httpx
import psutil
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from prometheus_client import CollectorRegistry, Gauge, Histogram, generate_latest
from prometheus_client import Counter as MetricCounter
from psycopg import OperationalError
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, ConfigDict, Field, model_validator

from corenex.api_policy import NATIVE_TELEMETRY
from corenex.forecasting.service import create_app as forecast_app
from corenex.supply.service import create_app as supply_app

from .access import Store
from .evidence import (
    approved_assets,
    benchmark,
    read_readiness,
    snapshots,
    warehouse_quality,
)
from .settings import ROOT, Settings, secret

LOG = logging.getLogger("corenex.platform")
ROLES = Literal["student", "institution", "policymaker", "administrator"]
Code = Annotated[str, Field(min_length=1, max_length=100, pattern=r"^\S+$")]
Skill = Annotated[str, Field(min_length=1, max_length=250, pattern=r"^\S+$")]
Name = Annotated[str, Field(min_length=3, max_length=60, pattern=r"^[a-zA-Z0-9._-]+$")]
Horizon = Literal["3", "6", "12"]
security = HTTPBearer(auto_error=False)
SUPPLY_ROUTES = {
    "supply": "supply/estimates",
    "gap": "gaps",
    "shortages": "gaps/rankings/shortage",
    "surpluses": "gaps/rankings/surplus",
    "balanced": "gaps/rankings/balanced",
    "emerging": "gaps/emerging",
    "students": "recommendations/students",
    "institutions": "recommendations/institutions",
    "policy": "policy/regions",
}
SCOPED = {"students": "student", "institutions": "institution", "policy": "policymaker"}


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Login(Contract):
    username: Name
    password: str = Field(min_length=1, max_length=256, repr=False)


class NewAccount(Login):
    password: str = Field(min_length=12, max_length=256, repr=False)
    role: ROLES
    institution: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="after")
    def membership(self):
        if (self.institution is not None and not self.institution.strip()) or (
            (self.role == "institution") != (self.institution is not None)
        ):
            raise ValueError(
                "Institution scope is required only for institution accounts"
            )
        return self


class Account(Contract):
    account_id: int
    username: str
    role: ROLES
    institution: str | None
    enabled: bool


class Session(Contract):
    access_token: str = Field(repr=False)
    token_type: Literal["bearer"]
    expires_at: datetime


class Profile(Contract):
    skill_ids: list[Skill] = Field(max_length=100)


class TextInput(Contract):
    text: str = Field(min_length=1, max_length=24000, repr=False)
    kind: Literal["job_description", "syllabus"] = "job_description"


class Phrases(Contract):
    phrases: list[Annotated[str, Field(min_length=1, max_length=300)]] = Field(
        min_length=1, max_length=25
    )


class RateLimit:
    def __init__(self):
        self.events = {}
        self.lock = Lock()

    def check(self, key, limit, window):
        now = monotonic()
        with self.lock:
            if len(self.events) >= 2048:
                self.events = {
                    name: values
                    for name, values in self.events.items()
                    if now - values[-1] < 600
                }
            if key not in self.events and len(self.events) >= 2048:
                raise HTTPException(429, "Request limit reached")
            values = self.events.setdefault(key, deque(maxlen=limit))
            while values and now - values[0] >= window:
                values.popleft()
            if len(values) >= limit:
                raise HTTPException(
                    429, "Request limit reached", headers={"Retry-After": str(window)}
                )
            values.append(now)


def create_app(
    settings=None, store=None, forecast=None, supply=None, engine_loader=None
):
    settings = settings or Settings.load()
    store = store or Store(settings.dsn)
    approvals = approved_assets(settings.mode)
    forecast = forecast or forecast_app()
    supply = supply or supply_app()
    prefixes = {"forecasts": forecast, "supply": supply}
    app = FastAPI(
        title="CoreNex platform API",
        version="5.0.0",
        docs_url=None if settings.mode == "production" else "/docs",
        openapi_url=None if settings.mode == "production" else "/openapi.json",
        redoc_url=None,
        telemetry=NATIVE_TELEMETRY,
    )
    limiter = RateLimit()
    inference_lock = Lock()
    engine = None
    registry = CollectorRegistry()
    hits = MetricCounter(
        "corenex_requests_total",
        "CoreNex HTTP responses",
        ("route", "status"),
        registry=registry,
    )
    latency = Histogram(
        "corenex_request_seconds",
        "CoreNex response latency",
        ("route",),
        registry=registry,
    )
    resources = {
        name: Gauge(f"corenex_{name}", f"CoreNex {name}", registry=registry)
        for name in (
            "cpu_percent",
            "process_rss_bytes",
            "disk_free_bytes",
            "database_ready",
            "warehouse_assets",
        )
    }
    counts = Counter()
    monitor_lock = Lock()

    def warehouse():
        rows = store.warehouse()
        resources["database_ready"].set(1)
        resources["warehouse_assets"].set(len(rows))
        return rows

    @app.middleware("http")
    async def observe(request, following):
        started = monotonic()
        response = await following(request)
        route = getattr(request.scope.get("route"), "path", "unmatched")
        hits.labels(route, str(response.status_code)).inc()
        latency.labels(route).observe(monotonic() - started)
        with monitor_lock:
            counts[f"{response.status_code // 100}xx"] += 1
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(_, error):
        return JSONResponse(
            {
                "detail": [
                    {"field": row["loc"], "type": row["type"]} for row in error.errors()
                ]
            },
            422,
        )

    @app.exception_handler(OperationalError)
    async def database_error(_, _error):
        resources["database_ready"].set(0)
        LOG.warning("database unavailable")
        return JSONResponse({"detail": "Database unavailable"}, 503)

    def bearer(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security)],
    ):
        token = credentials.credentials if credentials else ""
        if len(token) != 43:
            raise HTTPException(
                401, "Authentication required", headers={"WWW-Authenticate": "Bearer"}
            )
        return token

    def principal(token: Annotated[str, Depends(bearer)]):
        row = store.principal(token)
        if not row:
            raise HTTPException(
                401,
                "Session expired or invalid",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return row

    User = Annotated[dict, Depends(principal)]

    def role(row, required):
        if row["role"] != required and row["role"] != "administrator":
            raise HTTPException(403, "Role does not permit this operation")

    def admin(user: User):
        role(user, "administrator")
        return user

    Admin = Annotated[dict, Depends(admin)]

    def student(user: User):
        if user["role"] != "student":
            raise HTTPException(403, "A student account is required")
        return user

    Student = Annotated[dict, Depends(student)]

    def inference():
        nonlocal engine
        if engine_loader is None and os.getenv("CORENEX_ENABLE_NLP") != "1":
            raise HTTPException(503, "NLP artifacts are not configured")
        with inference_lock:
            if engine is None:
                try:
                    if engine_loader is None:
                        from corenex.nlp.service import load_engine

                        engine = load_engine()
                    else:
                        engine = engine_loader()
                except (OSError, ValueError, RuntimeError, ImportError) as error:
                    LOG.warning("NLP initialization failed (%s)", type(error).__name__)
                    raise HTTPException(503, "NLP artifacts are unavailable") from None
        return engine

    async def upstream(service, path, parameters=None):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=prefixes[service]),
            base_url="http://corenex.internal",
        ) as client:
            response = await client.get(f"/v1/{path}", params=parameters)
        if response.is_error:
            raise HTTPException(
                422 if response.status_code == 422 else 503,
                "Analytical request unavailable",
            )
        return response.json()

    @app.get("/health/live")
    def live():
        return {"status": "alive"}

    @app.get("/health/ready")
    def ready():
        warehouse()
        return {"status": "ready"}

    @app.post("/v1/session", response_model=Session)
    def login(body: Login, request: Request):
        username = body.username.lower()
        limiter.check(
            ("login-ip", request.client.host if request.client else "unknown"), 100, 600
        )
        limiter.check(("login-account", username), 10, 600)
        session = store.login(username, body.password, settings.session_seconds)
        if not session:
            raise HTTPException(401, "Invalid credentials")
        return session

    @app.delete("/v1/session", status_code=204)
    def logout(token: Annotated[str, Depends(bearer)]):
        store.logout(token)

    @app.get("/v1/me", response_model=Account)
    def me(user: User):
        return user

    @app.get("/v1/profile", response_model=Profile)
    def profile(user: Student):
        return {"skill_ids": store.profile(user["account_id"])}

    @app.put("/v1/profile", response_model=Profile)
    def update_profile(body: Profile, user: Student):
        normalized = set()
        for skill in body.skill_ids:
            if not skill.startswith(
                (
                    "http://data.europa.eu/esco/skill/",
                    "https://data.europa.eu/esco/skill/",
                )
            ):
                raise HTTPException(422, "Use standardized ESCO skill identifiers")
            try:
                code = UUID(skill.rsplit("/", 1)[-1])
            except ValueError:
                raise HTTPException(
                    422, "Use standardized ESCO skill identifiers"
                ) from None
            normalized.add(f"http://data.europa.eu/esco/skill/{code}")
        return {"skill_ids": store.profile(user["account_id"], sorted(normalized))}

    @app.post("/v1/skills/extract")
    def extract(body: TextInput, user: User):
        if body.kind == "syllabus":
            role(user, "institution")
        limiter.check(("nlp", user["account_id"]), 20, 60)
        active = inference()
        from corenex.nlp.service import UnsupportedInput

        try:
            result = active.extract(body.text).model_dump(exclude={"normalized_text"})
        except UnsupportedInput:
            raise HTTPException(422, "Unsupported or unreadable text") from None
        result["offset_basis"] = "Normalized text used internally"
        return result

    @app.post("/v1/taxonomy/map")
    def map_phrases(body: Phrases, user: User):
        limiter.check(("mapping", user["account_id"]), 20, 60)
        engine = inference()
        from corenex.nlp.linking import decide

        linker = engine.linker
        results = [
            decide(candidates, threshold=linker.threshold, margin=linker.margin)
            for candidates in linker.candidates(body.phrases)
        ]
        return {
            "taxonomy_version": linker.source["version"],
            "items": [
                {"phrase": phrase, "status": status, "match": match}
                for phrase, (status, match) in zip(body.phrases, results, strict=True)
            ],
        }

    @app.get("/v1/occupations/skills")
    def occupation_skills(_: User, occupation: Skill):
        return {
            "source": "ESCO linked occupation reference",
            "items": store.occupation_skills(occupation),
        }

    @app.get("/v1/occupations")
    def occupations(_: User):
        return {
            "source": "ESCO linked occupation reference",
            "items": store.occupations(),
        }

    @app.get("/v1/demand/{view}")
    async def demand(
        view: Literal["history", "forecast"],
        _: User,
        skill_id: Skill,
        geography: Code = "ALL",
        occupation: Code = "ALL",
        horizon: Horizon = "3",
    ):
        result = await upstream(
            "forecasts",
            "forecasts",
            {
                "skill_id": skill_id,
                "geography": geography,
                "occupation": occupation,
                "horizon": horizon,
            },
        )
        if view == "history":
            result.pop("forecast", None)
            result.pop("end_horizon_interval", None)
        return result

    @app.get("/v1/market/readiness")
    async def market_readiness(_: User):
        forecasts = await upstream("forecasts", "forecasts/readiness")
        supply_status = await upstream("supply", "supply/readiness")
        return {
            **read_readiness(),
            "loaded_forecast_series": forecasts["loaded_series"],
            "loaded_skill_gaps": supply_status["loaded_skill_gaps"],
            "mode": settings.mode,
        }

    @app.get("/v1/market/snapshots")
    def market_snapshots(_: User):
        return snapshots()

    @app.get("/v1/demonstration")
    def demonstration(_: User, horizon: Horizon = "3"):
        if settings.mode != "demonstration":
            raise HTTPException(404, "Demonstration mode is disabled")
        from .demo import scenario

        return scenario(int(horizon))

    @app.get("/v1/market/regions")
    def market_regions(user: User):
        role(user, "policymaker")
        return {
            "source": "Phase 1, Lynceus India IT listing inventory",
            "unit": "Listing metadata records",
            "items": store.regions(),
        }

    @app.get("/v1/analysis/{operation}")
    async def analysis(
        operation: Literal[
            "supply",
            "gap",
            "shortages",
            "surpluses",
            "balanced",
            "emerging",
            "students",
            "institutions",
            "policy",
        ],
        user: User,
        geography: Code,
        occupation: Code,
        month: date,
        horizon: Horizon,
        taxonomy: Code,
        crosswalk: Code,
        skill_id: Skill | None = None,
        institution: Annotated[str | None, Query(max_length=200)] = None,
        academic_year: Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}$")] = None,
    ):
        if operation in SCOPED:
            role(user, SCOPED[operation])
        data = {
            "geography": geography,
            "occupation": occupation,
            "month": month.isoformat(),
            "horizon": horizon,
            "taxonomy": taxonomy,
            "crosswalk": crosswalk,
        }
        if operation in {"supply", "gap"}:
            if not skill_id:
                raise HTTPException(422, "skill_id is required")
            data["skill_id"] = skill_id
        if operation == "institutions":
            name = user["institution"] or institution
            if not name or not academic_year:
                raise HTTPException(422, "Institution and academic year are required")
            data.update(institution=name, academic_year=academic_year)
        return await upstream("supply", SUPPLY_ROUTES[operation], data)

    @app.get("/v1/curriculum")
    async def curriculum(
        user: User,
        academic_year: Annotated[str, Query(pattern=r"^\d{4}-\d{2}$")],
        institution: Annotated[str | None, Query(max_length=200)] = None,
    ):
        role(user, "institution")
        name = user["institution"] or institution
        if not name:
            raise HTTPException(422, "Institution is required")
        return await upstream(
            "supply",
            "curricula/institutions",
            {"institution": name, "academic_year": academic_year},
        )

    @app.get("/v1/admin/status")
    def admin_status(_: Admin):
        with monitor_lock:
            volume = dict(counts)
        return {
            "warehouse": warehouse(),
            "warehouse_quality": warehouse_quality(),
            "readiness": read_readiness(),
            "model_evaluation": benchmark(),
            "model_approvals": approvals,
            "active_nlp_model": engine.version if engine else None,
            "nlp_configured": os.getenv("CORENEX_ENABLE_NLP") == "1",
            "responses": volume,
            "mode": settings.mode,
            "runtime": {
                "cpu_percent": psutil.cpu_percent(),
                "process_rss_bytes": psutil.Process().memory_info().rss,
                "disk_free_bytes": shutil.disk_usage(ROOT).free,
            },
        }

    @app.get("/v1/admin/users", response_model=list[Account])
    def users(_: Admin):
        return store.accounts()

    @app.post("/v1/admin/users", status_code=201, response_model=Account)
    def create_user(body: NewAccount, user: Admin):
        limiter.check(("create-user", user["account_id"]), 20, 60)
        try:
            return store.create(
                body.username.lower(),
                body.password,
                body.role,
                body.institution.strip() if body.institution else None,
                user["account_id"],
            )
        except UniqueViolation:
            raise HTTPException(409, "Username is already in use") from None

    @app.delete("/v1/admin/users/{account_id}", status_code=204)
    def disable_user(account_id: int, user: Admin):
        if account_id == user["account_id"]:
            raise HTTPException(409, "Cannot disable the active administrator account")
        if not store.disable(account_id, user["account_id"]):
            raise HTTPException(404, "Enabled account not found")

    @app.get("/v1/admin/audit")
    def audit(_: Admin):
        return {"items": store.audit()}

    @app.get("/metrics", include_in_schema=False)
    def metrics(request: Request):
        import secrets

        token = secret("CORENEX_METRICS_TOKEN") or ""
        if not token or not secrets.compare_digest(
            request.headers.get("authorization", ""), f"Bearer {token}"
        ):
            raise HTTPException(403, "Monitoring access denied")
        resources["cpu_percent"].set(psutil.cpu_percent())
        resources["process_rss_bytes"].set(psutil.Process().memory_info().rss)
        resources["disk_free_bytes"].set(shutil.disk_usage(ROOT).free)
        try:
            warehouse()
        except OperationalError:
            resources["database_ready"].set(0)
        return Response(
            generate_latest(registry), media_type="text/plain; version=0.0.4"
        )

    from corenex.portal.routes import attach_portal

    attach_portal(app, settings)
    return app


app = create_app()
