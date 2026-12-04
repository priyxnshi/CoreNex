# Phase 1 data dictionary

Every processed table includes `source_asset`, `source_version` and `source_sha256`. The release manifest records acquisition timestamp, upstream URL, original filename, licence, raw checksum, output checksum, and processed row count. `source_row` is a one-based data-row number excluding the CSV header.

| Dataset | Grain, keys and values |
| --- | --- |
| Lynceus postings | One accepted record from the pinned metadata snapshot. `source_posting_id` is derived from release and source row. It lacks cross-release identity. Original title, employer and location remain preserved. Cleaned labels retain punctuation. Title/employer keys are case-folded. Date is nullable ISO calendar date. Unresolved Indian city and state values remain null. Remote is the provider flag. Title language is approximate and short or uncertain values use `und`. |
| Jobspiq skills | One skill label per 30-day as-of window. `active_jobs` is a provider count and `share_of_tech_jobs_pct` is a percentage on 0–100. Rank, source page and attribution are retained. |
| Jobspiq salaries | One group per 90-day as-of window. Quartiles use lakh INR per year, and `stated_salaries` is the published denominator for that group. |
| O*NET software skills | One example per O*NET-SOC occupation code and example ID. The example ID is hashed from the original workplace example and element category code. Preserve label, category and both publisher flags. |
| ESCO software developer reference | One relationship between the occupation URI and a linked skill URI, with essential/optional relation, occupation label, description and English aliases. Skill labels come from linked resources in the occupation response. |
| SkillSpan benchmark | Original train/dev/test records with posting-group index, source, tokens, and parallel BIO sequences. The benchmark report references one-based source rows and zero-based token indices. Existing split names and raw records are preserved. |

## PostgreSQL

- `core.source_snapshot` keys the source by asset, source revision and raw checksum. `analytics.release_asset` links it to the curated release and output hash.
- `core.employer`, `core.job_title` and `core.location` are shared dimensions. `analytics.posting` indexes post date, country and region, and references those dimensions and its release asset.
- `core.occupation`, `core.skill` and `core.occupation_skill` key on taxonomy and release. The reference fact keeps source lineage and ESCO relationship types or O*NET flags. `core.taxonomy_mapping` is ready for reviewed crosswalks and includes confidence and method.
- `analytics.provider_skill_window` and `analytics.provider_salary_window` represent rolling provider windows. `analytics.monthly_demand` is reserved for validated calendar-month observations with cohort methodology and coverage.
- `analytics.posting_skill` distinguishes employer-provided and extracted labels. `analytics.salary` preserves original salary, original currency, period and optional bounds. `analytics.programme` supports versioned education counts. These tables start empty until compatible, approved sources are available.
- `restricted.learner_profile` is an unpopulated pseudonymous intake contract. It excludes direct identifiers, names and contacts, has a retention field, and is outside the pipeline. `PUBLIC` has no permissions on the schema or its table.

Schema changes are versioned in the [SQL migrations](migrations). Never edit an already-applied migration. The migration ledger checks file content. Keep salary, month, taxonomy and official survey metadata at their original measurement grain.
# Phase 5 operational data

`access.account` stores authenticated account identity, role, institution scope, active state and a password hash. `access.session` stores only token digests and expiration. `access.profile` stores per-student standardized skill IDs. `access.audit` stores account creation and disable events with actor, target and timestamp. Warehouse coverage endpoints expose approved release metadata and regional counts.
