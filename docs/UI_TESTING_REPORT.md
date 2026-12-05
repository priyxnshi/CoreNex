# CoreNex portal verification

The browser suite uses real Chromium and the same FastAPI application that serves the portal. A disposable PostgreSQL database runs the shipped schema and role permissions with the pinned Phase 1 warehouse and approved Phase 3 and Phase 4 artifacts. Test workspaces use disposable accounts. Captured analytical pages distinguish observation, model outputs and synthetic demonstrations.

## Test coverage

- Public routes, active navigation, the skip link, mobile menu disclosure and Escape, Hindi interface switching, high contrast and 200% text size.
- Snapshot date and skill filters, sort and paging, attributed CSV downloads, report search, public coverage and methodology.
- Student occupation/reference skills and saved profile, institution curriculum/export and syllabus extraction, policy inventory and cohort queries, and admin data quality and audited account management.
- Automated layout checks at 320, 375, 768, 1,024 and 1,440 px, plus axe rules for WCAG 2.1 A/AA and related WCAG 2.0 levels. [Accessibility report](ACCESSIBILITY_REPORT.md)

The browser suite passed 70 viewport checks and all four signed-in journeys, with no document-level overflow or JavaScript exceptions. Eight automated accessibility scans reported zero violations. The combined portal, platform and supply test run passed 34 tests with the disposable PostgreSQL instance. The review corrected the semantics of the homepage statistics and control labels and fixed a 320 px reflow defect at 200% text size.

## Screenshots

| Public portal | Authenticated workspaces |
| --- | --- |
| [Desktop homepage](screenshots/portal/home-desktop.png) · [Mobile homepage](screenshots/portal/home-mobile.png) | [Student](screenshots/portal/student-workspace.png) · [Institution](screenshots/portal/institution-workspace.png) |
| [Skill demand](screenshots/portal/skill-demand-desktop.png) · [Regional insights](screenshots/portal/labour-market-insights.png) | [Policymaker](screenshots/portal/policymaker-workspace.png) · [Administrator](screenshots/portal/administrator-workspace.png) |
| [Forecasts](screenshots/portal/forecasts.png) · [Methodology](screenshots/portal/methodology.png) | [Labelled forecast demonstration](screenshots/portal/demonstration-chart.png) |

The gallery also shows [About](screenshots/portal/about.png), [Skill Gap Analysis](screenshots/portal/skill-gap-analysis.png), [Institutions](screenshots/portal/institutions.png), [Student Resources](screenshots/portal/student-resources.png) and [Research and Reports](screenshots/portal/research-and-reports.png).

## Reproduce

Run `python -m pytest -q tests/test_portal.py tests/test_phase5.py` from the repository root. For browser tests, provision the approved DVC artifacts and a disposable Phase 5 database as in the [deployment guide](DEPLOYMENT_PHASE5.md). Create four disposable users named `portal_student`, `portal_institution`, `portal_policymaker` and `portal_administrator` with the same generated QA password. Scope the institution account to `Indian Institute of Science`. Enable demonstration mode and the dictionary NLP extractor using the pinned index. The browser test writes a test student's skill profile and creates and disables a disposable account. Point it only at a dedicated test database.

```powershell
$env:CORENEX_PORTAL_BASE = 'http://127.0.0.1:18052'
$env:CORENEX_BROWSER_PATH = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
$env:CORENEX_PORTAL_SCREENSHOTS = 'docs/screenshots/portal'
$env:CORENEX_PORTAL_RESULT = 'data/phase5-local/portal-browser-results.json'
# Set CORENEX_PORTAL_TEST_PASSWORD from a protected QA secret.
# Install playwright-core and axe-core under an ignored test directory and point NODE_PATH to its node_modules.
node scripts/test-portal-browser.cjs
```

The portal with its strict Content Security Policy remains enabled during testing. Playwright serves the axe bundle through a test-only same-origin route it intercepts. Warm the local dictionary model before collecting browser results if cold model loading competes with the browser timeout. The deployed repository includes the test runner. It does not provision QA accounts.
