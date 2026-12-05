# CoreNex portal accessibility report

## Scope

The redesigned public portal and its student, institution, policymaker and administrator workspaces target WCAG 2.1 AA. The review uses GIGW for guidance on navigation, ownership disclosure, forms and multilingual access. CoreNex is independent and has no GIGW or WCAG certification. [GIGW guidelines](https://guidelines.india.gov.in/guidelines/) · [WCAG 2.1](https://www.w3.org/TR/WCAG21/)

## Implementation

| Area | Portal behaviour |
| --- | --- |
| Structure | Native landmarks, one primary heading per page, a skip link that focuses the main region, ordered breadcrumbs and keyboard-operable mobile navigation. |
| Inputs | Labels, field bounds, native validation, readable failure and loading messages, and an account dialog that returns focus to its invoking button. |
| Presentation | High contrast and adjustable text size, visible keyboard focus and respect for reduced motion. Status includes text. Analytical tables have captions and headers. |
| Charts | Numerical bar labels, explanatory text and accessible tables. Forecast curves have distinct stroke patterns and available uncertainty markers. Synthetic plots are labelled separately. |
| Language | A working Hindi shell and homepage introduction with language attributes. Detailed analytical material remains in English and the shell states that limitation. |

## Review scope and limits

Eight Chromium page states returned zero axe violations for the tested WCAG tags, including the Hindi high-contrast homepage, all four role workspaces and a rendered synthetic forecast. Keyboard checks confirmed that the skip link focuses main content, Escape closes the mobile navigation and the admin dialog supports keyboard dismissal. The 320 px homepage retained its layout at the portal’s 200% text setting after a reflow fix.

The browser suite combines automated axe checks with actual keyboard actions for bypass, navigation and dialog focus. The responsive suite uses 320, 375, 768, 1,024 and 1,440 px, and checks the portal's 200% text setting at 320 px. These checks complement the native semantics. They do not replace manual screen-reader testing with NVDA, JAWS, VoiceOver or TalkBack, or evaluation by users with disabilities. Deeper Hindi translation and inclusive user testing remain open. [Browser test scope](UI_TESTING_REPORT.md) · [Feedback page](../corenex/portal/templates/public.html)
