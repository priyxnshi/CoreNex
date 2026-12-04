import json
import os
import secrets
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from psycopg import connect
from psycopg.errors import InsufficientPrivilege
from streamlit.testing.v1 import AppTest

from corenex.platform.access import Store
from corenex.platform.api import RateLimit, create_app
from corenex.platform.demo import scenario
from corenex.platform.evidence import approved_assets, artifact_hash
from corenex.platform.monitor import review
from corenex.platform.settings import Settings

APP = Path(__file__).resolve().parents[1] / "streamlit_app.py"


def test_demo_uses_real_algorithms_and_is_explicitly_labelled():
    for horizon in (3, 6, 12):
        result = scenario(horizon)
        assert result["mode"] == "demonstration" and "Synthetic" in result["warning"]
        assert all(
            len(row["curve"]) == horizon and row["interval"] for row in result["rows"]
        )
        assert {-1 <= row["gap"]["sgi"] <= 1 for row in result["rows"]} == {True}


def test_production_approvals_verify_exact_content(tmp_path, monkeypatch):
    path = tmp_path / "forecast.json"
    path.write_text("{}", encoding="utf-8")
    mono = tmp_path / "approval.json"
    mono.write_text(
        json.dumps(
            {
                "forecast": {
                    "stage": "approved",
                    "review_ref": "fixture-review",
                    "sha256": artifact_hash(path),
                }
            }
        )
    )
    monkeypatch.setenv("CORENEX_FORECAST_RELEASE", str(path))
    monkeypatch.setenv("CORENEX_APPROVAL_MANIFEST", str(mono))
    assert approved_assets("production")["forecast"]["stage"] == "approved"
    path.write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="Approval"):
        approved_assets("production")


def test_rate_limit_does_not_follow_other_keys():
    limiter = RateLimit()
    limiter.check("a", 1, 60)
    limiter.check("b", 1, 60)
    with pytest.raises(Exception) as error:
        limiter.check("a", 1, 60)
    assert error.value.status_code == 429


def test_integrated_api_fails_closed_and_validation_omits_inputs():
    with TestClient(create_app(Settings("development", None))) as client:
        assert client.get("/health/live").json()["status"] == "alive"
        assert client.get("/health/ready").status_code == 503
        assert client.get("/v1/admin/status").status_code == 401
        assert client.get("/v1/profile").status_code == 401
        assert client.get("/metrics").status_code == 403
        reply = client.post(
            "/v1/session",
            json={"username": "x", "password": "unexpected", "personal": "input"},
        )
        assert reply.status_code == 422
        assert "unexpected" not in reply.text and '"input"' not in reply.text


def test_monitor_separates_distribution_shift_from_forecast_error():
    start = {
        "schema_version": "1",
        "version": "start",
        "inputs": {"one": {"bins": [0, 1], "counts": [5, 0]}},
    }
    current = {
        "schema_version": "1",
        "version": "next",
        "inputs": {"one": {"bins": [0, 1], "counts": [0, 5]}},
        "matured_outcomes": [
            {"forecast_id": "one", "horizon": 3, "actual": 0.1, "predicted": 0.2}
        ],
    }
    report = review(start, current)
    assert report["distribution_comparison"][0]["js_divergence_bits"] == 1
    assert report["matured_forecast_metrics"]["3"]["mae"] == pytest.approx(0.1)


def test_dashboard_requires_authentication():
    page = AppTest.from_file(APP).run()
    assert not page.exception
    assert page.title[0].value == "CoreNex"
    assert any(button.label == "Sign in" for button in page.button)


def test_dashboard_dispatches_authenticated_roles(monkeypatch):
    from corenex.platform import dashboard

    monkeypatch.setattr(
        dashboard,
        "api",
        lambda *args, **kwargs: {
            "role": "student",
            "username": "review",
            "institution": None,
        },
    )
    monkeypatch.setattr(
        dashboard, "student", lambda: dashboard.st.title("Student API view")
    )
    page = AppTest.from_file(APP)
    page.session_state["access_token"] = "backend-issued-session"
    page.run()
    assert not page.exception and page.title[0].value == "Student API view"


@pytest.mark.skipif(
    not os.getenv("CORENEX_TEST_DSN"),
    reason="disposable PostgreSQL runtime DSN required",
)
def test_postgresql_roles_sessions_and_integrated_services(monkeypatch):
    dsn = os.environ["CORENEX_TEST_DSN"]
    store = Store(dsn)
    suffix = secrets.token_hex(4)
    password = secrets.token_urlsafe(20)
    users = {
        role: store.create(
            f"{role}-{suffix}",
            password,
            role,
            "Indian Institute of Science" if role == "institution" else None,
        )
        for role in ("student", "institution", "policymaker", "administrator")
    }
    alternate = store.create(f"other-{suffix}", password, "student", None)
    monkeypatch.setenv("CORENEX_METRICS_TOKEN", secrets.token_urlsafe(25))
    monkeypatch.delenv("CORENEX_ENABLE_NLP", raising=False)
    with TestClient(create_app(Settings("demonstration", dsn))) as client:

        def headers(account):
            logged = client.post(
                "/v1/session",
                json={"username": account["username"], "password": password},
            )
            assert logged.status_code == 200
            return {"Authorization": f"Bearer {logged.json()['access_token']}"}

        student = headers(users["student"])
        assert client.get("/v1/admin/users", headers=student).status_code == 403
        assert client.get("/v1/occupations", headers=student).status_code == 200
        assert (
            client.post(
                "/v1/skills/extract",
                headers=student,
                json={"text": "Approved test description"},
            ).status_code
            == 503
        )
        identifier = (
            "http://data.europa.eu/esco/skill/b633eb55-8f1f-4ae6-ab4c-2022ffe2cb7f"
        )
        assert (
            client.put(
                "/v1/profile", headers=student, json={"skill_ids": [identifier]}
            ).status_code
            == 200
        )
        assert client.get("/v1/profile", headers=headers(alternate)).json() == {
            "skill_ids": []
        }
        assert (
            client.get(
                "/v1/demand/forecast", headers=student, params={"skill_id": identifier}
            ).json()["status"]
            == "insufficient_history"
        )
        params = {
            "skill_id": identifier,
            "geography": "ALL",
            "occupation": "ALL",
            "month": "2026-12-01",
            "horizon": 3,
            "taxonomy": "v1.2.0",
            "crosswalk": "test",
        }
        assert (
            client.get("/v1/analysis/gap", headers=student, params=params).json()[
                "status"
            ]
            == "insufficient_evidence"
        )
        assert (
            client.get("/v1/demonstration", headers=student).json()["mode"]
            == "demonstration"
        )
        faculty = headers(users["institution"])
        curriculum = client.get(
            "/v1/curriculum",
            headers=faculty,
            params={"academic_year": "2016-17", "institution": "Other"},
        )
        assert curriculum.status_code == 200
        assert all(
            row["institution"] == "Indian Institute of Science"
            for row in curriculum.json()["items"]
        )
        assert (
            client.get(
                "/v1/market/regions", headers=headers(users["policymaker"])
            ).status_code
            == 200
        )
        admin = headers(users["administrator"])
        response = client.get("/v1/admin/status", headers=admin)
        assert response.status_code == 200 and "password" not in response.text
        target = users["student"]["account_id"]
        assert (
            client.delete(f"/v1/admin/users/{target}", headers=admin).status_code == 204
        )
        assert client.get("/v1/me", headers=student).status_code == 401
        assert (
            client.get("/v1/admin/audit", headers=admin).json()["items"][0]["action"]
            == "account.disabled"
        )
        assert client.delete("/v1/session", headers=admin).status_code == 204
        assert client.get("/v1/me", headers=admin).status_code == 401
        assert (
            client.get(
                "/metrics",
                headers={
                    "Authorization": f"Bearer {os.environ['CORENEX_METRICS_TOKEN']}"
                },
            ).status_code
            == 200
        )
    with connect(dsn) as db, pytest.raises(InsufficientPrivilege):
        db.execute("SELECT description FROM analytics.posting LIMIT 1")
