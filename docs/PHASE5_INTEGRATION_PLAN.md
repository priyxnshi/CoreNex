# Phase 5 integration plan

Streamlit is the primary UI. CoreNex has a Streamlit/Plotly baseline and the academic workflow benefits from Python-only maintenance. A React frontend would add a second runtime and browser-side auth integration. Streamlit sends authenticated requests from each browser session's server-side state. FastAPI owns validation, authorization, database access, data provenance and model integration.

1. Preserve Phase 1 ingestion and the Phase 2–4 services. Introduce one outward-facing API with a finite set of integration routes. Keep original service endpoints private during deployment.
2. Create PostgreSQL-backed accounts, opaque expiring sessions, administrative audit events and a per-student profile consisting of standardized skill identifiers. Scope institution accounts to their authorized institution.
3. Build role-specific dashboards and exports. Show observed data, audit evidence and suppressed outputs explicitly. Provide a separate synthetic demo mode that exercises methods and is disabled for production.
4. Deliver local and container deployment, protected release workflows, model approval gates, monitoring, automated tests, data lineage and deployment documentation.
5. Release a versioned Phase 5 branch and tag for review. Verify remotes and artifact receipts. The live market forecast and gap acceptance criteria remain subject to Phases 2–4 evidence gates.
