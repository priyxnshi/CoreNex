"""Public pages and a constrained same-origin adapter to the existing API."""

import csv
import io
import json
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .evidence import date_label, number, summary

DIR = Path(__file__).parent
NAV = (
    ("/", "Home", "मुखपृष्ठ"),
    ("/about", "About CoreNex", "कोरनेक्स के बारे में"),
    ("/insights", "Labour Market Insights", "श्रम बाज़ार की जानकारी"),
    ("/skill-demand", "Skill Demand", "कौशल मांग"),
    ("/forecasts", "Forecasts", "पूर्वानुमान"),
    ("/skill-gaps", "Skill Gap Analysis", "कौशल अंतर विश्लेषण"),
    ("/institutions", "Institutions", "संस्थान"),
    ("/students", "Student Resources", "विद्यार्थी संसाधन"),
    ("/research", "Research and Reports", "शोध और रिपोर्ट"),
    ("/methodology", "Data and Methodology", "डेटा और पद्धति"),
)
WORKSPACES = {
    "student": "Student workspace",
    "institution": "Institution workspace",
    "policymaker": "Policy and research workspace",
    "administrator": "Administration workspace",
}
HELP = {
    "/accessibility": "Accessibility",
    "/sitemap": "Sitemap",
    "/contact": "Contact",
    "/help": "Help",
    "/privacy": "Privacy",
    "/terms": "Terms of use",
    "/sign-in": "Sign in",
}
BRIDGE = {
    "occupations": ("GET", "/v1/occupations"),
    "occupation-skills": ("GET", "/v1/occupations/skills"),
    "profile": ("GET", "/v1/profile"),
    "save-profile": ("PUT", "/v1/profile"),
    "extract": ("POST", "/v1/skills/extract"),
    "forecast": ("GET", "/v1/demand/forecast"),
    "history": ("GET", "/v1/demand/history"),
    "curriculum": ("GET", "/v1/curriculum"),
    "regions": ("GET", "/v1/market/regions"),
    "readiness": ("GET", "/v1/market/readiness"),
    "status": ("GET", "/v1/admin/status"),
    "audit": ("GET", "/v1/admin/audit"),
    "users": ("GET", "/v1/admin/users"),
    "create-user": ("POST", "/v1/admin/users"),
    "demo": ("GET", "/v1/demonstration"),
}
BRIDGE.update(
    {
        key: ("GET", f"/v1/analysis/{key}")
        for key in (
            "supply",
            "gap",
            "shortages",
            "surpluses",
            "balanced",
            "emerging",
            "students",
            "institutions",
            "policy",
        )
    }
)
COOKIE = "corenex_portal_session"
CSP = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'; connect-src 'self'"


def attach_portal(app, settings):
    router = APIRouter(include_in_schema=False)
    templates = Jinja2Templates(directory=DIR / "templates")
    templates.env.filters.update(date_label=date_label, number=number)

    async def internal(request, method, path, token=None, payload=None, params=None):
        ip = request.client.host if request.client else "127.0.0.1"
        transport = httpx.ASGITransport(app=app, client=(ip, 0))
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        async with httpx.AsyncClient(
            transport=transport, base_url="http://corenex.internal"
        ) as client:
            return await client.request(
                method, path, headers=headers, json=payload, params=params
            )

    def same_origin(request):
        origin = urlsplit(request.headers.get("origin", ""))
        if (
            request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
            or origin.netloc != request.url.netloc
            or origin.scheme not in {"http", "https"}
            or (settings.mode == "production" and origin.scheme != "https")
        ):
            raise HTTPException(403, "Use the form from the CoreNex portal")

    async def read_body(request):
        if (
            request.headers.get("content-type", "").split(";", 1)[0].strip()
            != "application/json"
        ):
            raise HTTPException(415, "JSON is required")
        content = bytearray()
        async for chunk in request.stream():
            content.extend(chunk)
            if len(content) > 120_000:
                raise HTTPException(413, "Input exceeds the portal limit")
        try:
            value = json.loads(content)
        except (ValueError, UnicodeError):
            raise HTTPException(422, "Invalid JSON") from None
        if not isinstance(value, dict):
            raise HTTPException(422, "A JSON object is required")
        return value

    def filtered(evidence, params):
        selected = params.get("date", "")
        if selected not in evidence["dates"]:
            selected = evidence["dates"][0] if evidence["dates"] else ""
        term = params.get("skill", "").strip()[:80]
        sort = params.get("sort", "rank")
        match = [
            row
            for row in evidence["snapshots"]
            if row["date"] == selected and term.casefold() in row["skill"].casefold()
        ]
        key = {
            "rank": lambda row: row["rank"],
            "name": lambda row: row["skill"].casefold(),
            "active": lambda row: -row["active"],
            "share": lambda row: -row["share"],
        }
        match.sort(key=key.get(sort, key["rank"]))
        return match, selected, term, sort if sort in key else "rank"

    async def render(request, path, *, workspace=None):
        locale = "hi" if request.query_params.get("lang") == "hi" else "en"
        title = next(
            (hi if locale == "hi" else name for href, name, hi in NAV if path == href),
            HELP.get(path, "CoreNex"),
        )
        current = None
        token = request.cookies.get(COOKIE)
        if token:
            result = await internal(request, "GET", "/v1/me", token)
            if result.is_success:
                current = result.json()
        if workspace is not None and (not current or current["role"] != workspace):
            return RedirectResponse(
                f"/workspace/{current['role']}" if current else "/sign-in",
                status_code=303,
            )
        if path == "/sign-in" and current:
            return RedirectResponse(f"/workspace/{current['role']}", status_code=303)
        evidence = summary()
        rows, selected, term, sort = filtered(evidence, request.query_params)
        ordinal = request.query_params.get("page", "1")
        page_count = max(1, (len(rows) + 11) // 12)
        page = (
            min(page_count, max(1, int(ordinal)))
            if ordinal.isascii() and ordinal.isdigit() and len(ordinal) < 7
            else 1
        )
        language_links = {
            language: str(request.url.include_query_params(lang=language).path)
            + "?"
            + request.url.include_query_params(lang=language).query
            for language in ("en", "hi")
        }
        context = {
            "path": path,
            "title": WORKSPACES[workspace] if workspace else title,
            "nav": NAV,
            "user": current,
            "locale": locale,
            "language_links": language_links,
            "evidence": evidence,
            "workspace": workspace,
            "demo": settings.mode == "demonstration",
            "project": "https://github.com/priyxnshi/CoreNex",
            "rows": rows[12 * (page - 1) : 12 * page],
            "total": len(rows),
            "page": page,
            "page_count": page_count,
            "selected": selected,
            "term": term,
            "sort": sort,
            "query": request.query_params,
        }
        template = (
            "workspace.html"
            if workspace
            else "home.html"
            if path == "/"
            else "public.html"
        )
        return templates.TemplateResponse(
            request, template, context, headers={"Content-Security-Policy": CSP}
        )

    @router.get("/portal-api/export")
    def export(request: Request):
        rows, selected, _, _ = filtered(summary(), request.query_params)
        if not rows:
            raise HTTPException(404, "No snapshot rows match those filters")
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(
            [
                "snapshot_date",
                "rank",
                "skill",
                "active_postings",
                "share_pct",
                "source",
                "licence",
            ]
        )
        for row in rows:
            skill = row["skill"]
            if skill.lstrip().startswith(("=", "+", "-", "@")):
                skill = "'" + skill
            writer.writerow(
                [
                    selected,
                    row["rank"],
                    skill,
                    row["active"],
                    row["share"],
                    "Jobspiq",
                    "CC BY 4.0",
                ]
            )
        return Response(
            stream.getvalue(),
            media_type="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="corenex-skills-{selected}.csv"'
            },
        )

    @router.post("/portal-api/session")
    async def login(request: Request):
        same_origin(request)
        result = await internal(
            request, "POST", "/v1/session", payload=await read_body(request)
        )
        if not result.is_success:
            return JSONResponse(result.json(), status_code=result.status_code)
        token = result.json()["access_token"]
        account = await internal(request, "GET", "/v1/me", token)
        if not account.is_success:
            return JSONResponse(account.json(), status_code=account.status_code)
        answer = JSONResponse({"workspace": f"/workspace/{account.json()['role']}"})
        answer.set_cookie(
            COOKIE,
            token,
            httponly=True,
            secure=settings.mode == "production",
            samesite="lax",
            max_age=settings.session_seconds,
        )
        return answer

    @router.delete("/portal-api/session")
    async def logout(request: Request):
        same_origin(request)
        token = request.cookies.get(COOKIE)
        if token:
            await internal(request, "DELETE", "/v1/session", token)
        answer = Response(status_code=204)
        answer.delete_cookie(
            COOKIE, secure=settings.mode == "production", httponly=True, samesite="lax"
        )
        return answer

    @router.api_route(
        "/portal-api/action/{operation}", methods=["GET", "POST", "PUT", "DELETE"]
    )
    async def action(request: Request, operation: str):
        route = BRIDGE.get(operation)
        if operation == "disable-user":
            user_id = request.query_params.get("account_id", "")
            if user_id.isascii() and user_id.isdigit() and len(user_id) <= 12:
                route = ("DELETE", f"/v1/admin/users/{user_id}")
        if not route or route[0] != request.method:
            raise HTTPException(404, "Portal action not found")
        token = request.cookies.get(COOKIE)
        if not token:
            raise HTTPException(401, "Sign in to use this workspace")
        payload = None
        if request.method != "GET":
            same_origin(request)
            if request.method != "DELETE":
                payload = await read_body(request)
        result = await internal(request, *route, token, payload, request.query_params)
        return Response(
            result.content,
            status_code=result.status_code,
            media_type="application/json",
        )

    @router.get("/workspace")
    async def workspace_link(request: Request):
        result = await internal(request, "GET", "/v1/me", request.cookies.get(COOKIE))
        return RedirectResponse(
            f"/workspace/{result.json()['role']}" if result.is_success else "/sign-in",
            status_code=303,
        )

    @router.get("/workspace/{role}")
    async def role_page(request: Request, role: str):
        if role not in WORKSPACES:
            raise HTTPException(404, "Workspace not found")
        return await render(request, "/workspace", workspace=role)

    @router.get("/")
    @router.get("/{slug}")
    async def public_page(request: Request, slug: str = ""):
        path = "/" + slug
        if path not in HELP and not any(path == href for href, _, _ in NAV):
            raise HTTPException(404, "Page not found")
        return await render(request, path)

    app.mount(
        "/portal-static", StaticFiles(directory=DIR / "static"), name="portal-static"
    )
    app.include_router(router)
