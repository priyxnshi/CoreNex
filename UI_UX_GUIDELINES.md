# CoreNex UI and UX guidelines

CoreNex is an independent research project. The tone is institutional and factual, with a compact masthead, plain-language explanations and sources placed close to the numbers. Indian public information portals inform the navigation hierarchy, utility controls and disclosure of ownership. CoreNex uses its own wordmark and does not claim government affiliation or GIGW certification. [GIGW guidance](https://guidelines.india.gov.in/guidelines/) · [GIGW scope](https://guidelines.india.gov.in/scope-and-objective/) · [National Portal of India](https://www.india.gov.in/) · [National Career Service](https://www.ncs.gov.in/) · [Ministry of Education](https://www.education.gov.in/)

## Information architecture

- **Explore** through Home, Labour Market Insights, Skill Demand, Forecasts and Skill Gap Analysis. Public pages present approved coverage, source definitions, and eligibility. Detailed cohort reports use a signed-in workspace.
- **Use** through Institutions, Student Resources, and the authenticated student, institution, policy and administrator workspaces. Filters and exports operate on the selected underlying release.
- **Verify** through About, Research and Reports, Data and Methodology, and the Accessibility, Privacy, Terms, Help, Contact and Sitemap pages. Every inner page has a breadcrumb and a stable address.

## Wireframes

```text
Desktop home                     Desktop workspace
Utility strip                    Utility strip
Wordmark | project | sign in      Wordmark | workspace | sign out
Primary navigation               Primary navigation
Introduction | Evidence brief    Home / Workspace / Role
Statistical overview             Role overview and evidence status
Ranked skills | Data readiness   Main analysis | Report and provenance
Audience paths                   Filters, results table, export
Featured analysis | Updates      Secondary role actions
Institutional footer             Institutional footer

Mobile
Utility controls → wordmark → menu → breadcrumb
Heading → evidence and forms → responsive charts/tables → footer
```

## Tokens and components

`corenex/portal/static/portal.css` defines navy `#17365D`, deep navy `#102A43`, paper `#F5F7FA`, saffron and green accents, and the neutral and status colours. Components share the same spacing steps, 4–6 px radii, subtle borders and little shadow. The page frame caps reading width. Use the system sans-serif stack with Noto Sans and Devanagari fallbacks and tabular numerals for statistical columns. Headings follow H1, section H2 and subsection H3. Form labels and error messages use explicit language. Status labels carry words alongside their accent colours.

The shell owns the utility strip, masthead, navigation, breadcrumb and footer. Page templates reuse section headers, status components, cards, charts and real tables. Browsing uses query-string filters, visible limits and genuine downloads; unavailable evidence has a plain-language reason. The client renders API responses without interpolating data as HTML. Private actions reuse the existing gateway role checks.

## User journeys and accessibility

- A student can consult the linked occupation, save self-reported standardized skills, and look up aligned demand, gaps and learning recommendations.
- An institution can select its reviewed curriculum, inspect coverage, extract skills from approved syllabus text, query the relevant market cohort and export the available report. Curriculum coverage describes academic exposure.
- A policymaker can inspect regional listing coverage, choose an eligible cohort, and request forecasts, shortages, surpluses and supply. The listing inventory is not a comparable demand series.
- An administrator can inspect loaded warehouse assets, model/evaluation status and operational metrics, then manage users and review administrative audit events.

The target is WCAG 2.1 AA. Preserve the skip link, focus outlines, native control semantics, mobile disclosure, WCAG contrast and usable layouts at 200% text zoom. Charts require a table or substantive text alternative, units, time period and a source. Interface preferences persist locally on the device. The interchangeable Hindi shell translates the principal navigation, utility controls and homepage introduction; detailed analytics and reports remain in English and this limitation is visible. [WCAG 2.1](https://www.w3.org/TR/WCAG21/)

## Implementation plan

Build a server-rendered Jinja shell and public evidence projections, then connect the role workspaces to a same-origin adapter for the existing FastAPI gateway. Style public pages and workspaces with the same component tokens. Preserve the Streamlit Phase 5 interface as an optional legacy client. Verify content and access independently of browser styling, then test all four journeys, five screen widths, keyboard focus, zoom, Hindi/contrast controls and automated accessibility checks. Publish the configuration, test report and screenshots with explicit evidence limits.
