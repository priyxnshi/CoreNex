import csv
import io

from fastapi.testclient import TestClient

from corenex.platform.api import create_app
from corenex.platform.settings import Settings


class Accounts:
    token = "t" * 43

    def login(self, user, password, seconds):
        assert user == "test" and password == "sample-password" and seconds > 0
        return {
            "access_token": self.token,
            "token_type": "bearer",
            "expires_at": "2030-01-01T00:00:00+00:00",
        }

    def principal(self, token):
        if token == self.token:
            return {
                "account_id": 1,
                "username": "test",
                "role": "student",
                "institution": None,
                "enabled": True,
            }

    def logout(self, token):
        assert token == self.token
        self.token = None

    def profile(self, identifier):
        assert identifier == 1
        return []


def test_public_routes_and_localisation():
    with TestClient(create_app(Settings("development", None))) as client:
        for route in (
            "/",
            "/about",
            "/insights",
            "/skill-demand",
            "/forecasts",
            "/skill-gaps",
            "/institutions",
            "/students",
            "/research",
            "/methodology",
            "/accessibility",
            "/sitemap",
            "/privacy",
            "/terms",
            "/contact",
            "/help",
            "/sign-in",
        ):
            response = client.get(route)
            assert response.status_code == 200
            assert 'id="main-content"' in response.text
            assert (
                "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
            )
        response = client.get("/?lang=hi")
        assert (
            '<html lang="hi"' in response.text
            and "भारत के भविष्य के कार्यबल" in response.text
        )
        assert (
            client.get("/workspace/student", follow_redirects=False).headers["location"]
            == "/sign-in"
        )


def test_snapshot_filter_pagination_and_export(monkeypatch):
    from corenex.portal import routes

    original = routes.summary

    def evidence():
        result = original()
        rows = [
            {
                "rank": rank,
                "skill": f"Skill {rank}",
                "active": 100 - rank,
                "share": 24.0,
                "date": "2026-12-01",
            }
            for rank in range(1, 15)
        ]
        result.update(dates=["2026-12-01"], latest=rows, snapshots=rows)
        return result

    monkeypatch.setattr(routes, "summary", evidence)
    with TestClient(create_app(Settings("development", None))) as client:
        second = client.get("/skill-demand", params={"page": 2})
        assert "Page 2 of 2" in second.text
        filtered = client.get("/skill-demand", params={"skill": "Skill 14"})
        assert "1 results" in filtered.text and "Skill 14" in filtered.text
        exported = client.get("/portal-api/export", params={"skill": "Skill 14"})
        assert next(csv.DictReader(io.StringIO(exported.text)))["skill"] == "Skill 14"
        assert (
            client.get("/portal-api/export", params={"skill": "Missing"}).status_code
            == 404
        )


def test_public_portal_works_without_dvc_artifacts(tmp_path, monkeypatch):
    from corenex.platform import evidence as platform_evidence
    from corenex.portal import evidence as portal_evidence

    monkeypatch.setattr(portal_evidence, "DATA", tmp_path)
    monkeypatch.setattr(platform_evidence, "DATA", tmp_path)
    with TestClient(create_app(Settings("development", None))) as client:
        home = client.get("/")
        assert home.status_code == 200 and "Snapshot unavailable" in home.text
        assert client.get("/skill-demand").status_code == 200
        assert client.get("/methodology").status_code == 200


def test_same_origin_cookie_and_role_enforcement():
    with TestClient(
        create_app(Settings("development", None), store=Accounts())
    ) as client:
        payload = {"username": "test", "password": "sample-password"}
        assert client.post("/portal-api/session", json=payload).status_code == 403
        headers = {"Origin": "http://testserver"}
        login = client.post("/portal-api/session", headers=headers, json=payload)
        assert login.status_code == 200 and login.json() == {
            "workspace": "/workspace/student"
        }
        assert (
            "HttpOnly" in login.headers["Set-Cookie"]
            and "SameSite=lax" in login.headers["Set-Cookie"]
        )
        assert Accounts.token not in login.text
        assert (
            client.get("/workspace/administrator", follow_redirects=False).headers[
                "location"
            ]
            == "/workspace/student"
        )
        assert client.get("/portal-api/action/users").status_code == 403
        assert client.get("/portal-api/action/profile").json() == {"skill_ids": []}
        assert client.get("/portal-api/action/arbitrary").status_code == 404
        assert client.delete("/portal-api/session", headers=headers).status_code == 204
        assert client.get("/portal-api/action/profile").status_code == 401
