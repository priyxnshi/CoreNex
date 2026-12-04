CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS analytics;
CREATE SCHEMA IF NOT EXISTS restricted;
REVOKE ALL ON SCHEMA restricted FROM PUBLIC;

CREATE TABLE core.source_snapshot (
    asset_id text NOT NULL,
    source_version text NOT NULL,
    sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    acquired_at timestamptz NOT NULL,
    original_filename text NOT NULL,
    url text NOT NULL,
    licence text NOT NULL,
    manifest jsonb NOT NULL,
    PRIMARY KEY (asset_id, source_version, sha256)
);
CREATE TABLE analytics.release (
    release_id text PRIMARY KEY,
    pipeline_version text NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE analytics.release_asset (
    release_id text REFERENCES analytics.release,
    asset_id text,
    source_version text NOT NULL,
    source_sha256 text NOT NULL,
    output_sha256 text NOT NULL,
    row_count bigint NOT NULL CHECK (row_count >= 0),
    PRIMARY KEY (release_id, asset_id),
    FOREIGN KEY (asset_id, source_version, source_sha256) REFERENCES core.source_snapshot
);

CREATE TABLE core.employer (
    employer_key text PRIMARY KEY CHECK (length(employer_key) > 0),
    display_name text NOT NULL
);
CREATE TABLE core.job_title (
    title_key text PRIMARY KEY CHECK (length(title_key) > 0),
    canonical_label text NOT NULL
);
CREATE TABLE core.location (
    country_code char(2),
    region_code text,
    city text,
    PRIMARY KEY (country_code, region_code, city)
);
INSERT INTO core.location VALUES
    ('IN', 'IN-KA', 'Bengaluru'), ('IN','IN-TN','Chennai'), ('IN','IN-TS','Hyderabad'),
    ('IN','IN-MH','Pune'), ('IN','IN-MH','Mumbai'), ('IN','IN-HR','Gurugram'),
    ('IN','IN-UP','Noida'), ('IN','IN-DL','Delhi'), ('IN','IN-WB','Kolkata');

CREATE TABLE core.occupation (
    taxonomy text,
    taxonomy_version text,
    occupation_id text,
    preferred_label text NOT NULL,
    description text,
    PRIMARY KEY (taxonomy, taxonomy_version, occupation_id)
);
CREATE TABLE core.skill (
    taxonomy text,
    taxonomy_version text,
    skill_id text,
    preferred_label text NOT NULL,
    description text,
    alternate_labels text[] NOT NULL DEFAULT '{}',
    PRIMARY KEY (taxonomy, taxonomy_version, skill_id)
);
CREATE TABLE core.occupation_skill (
    taxonomy text,
    taxonomy_version text,
    occupation_id text,
    skill_id text,
    PRIMARY KEY (taxonomy, taxonomy_version, occupation_id, skill_id),
    FOREIGN KEY (taxonomy, taxonomy_version, occupation_id) REFERENCES core.occupation,
    FOREIGN KEY (taxonomy, taxonomy_version, skill_id) REFERENCES core.skill
);
CREATE INDEX occupation_skill_by_skill ON core.occupation_skill (taxonomy, taxonomy_version, skill_id);
CREATE TABLE core.taxonomy_mapping (
    source_namespace text,
    source_version text,
    source_label text,
    taxonomy text,
    taxonomy_version text,
    skill_id text,
    method text NOT NULL,
    confidence numeric NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    PRIMARY KEY (source_namespace, source_version, source_label, taxonomy, taxonomy_version, skill_id),
    FOREIGN KEY (taxonomy, taxonomy_version, skill_id) REFERENCES core.skill
);

CREATE TABLE analytics.posting (
    release_id text,
    asset_id text,
    source_posting_id text,
    source_row bigint NOT NULL CHECK (source_row >= 1),
    employer_key text NOT NULL REFERENCES core.employer,
    title_key text NOT NULL REFERENCES core.job_title,
    original_title text NOT NULL,
    original_employer text NOT NULL,
    original_location text,
    country_code char(2) NOT NULL,
    region_code text,
    city text,
    posted_date date,
    is_remote boolean NOT NULL,
    description text,
    title_language text NOT NULL,
    PRIMARY KEY (release_id, asset_id, source_posting_id),
    UNIQUE (release_id, asset_id, source_row),
    FOREIGN KEY (release_id, asset_id) REFERENCES analytics.release_asset,
    FOREIGN KEY (country_code, region_code, city) REFERENCES core.location,
    CHECK ((region_code IS NULL) = (city IS NULL))
);
CREATE INDEX posting_by_date_region ON analytics.posting (posted_date, country_code, region_code);
CREATE TABLE analytics.posting_skill (
    release_id text,
    asset_id text,
    source_posting_id text,
    method text CHECK (method IN ('employer', 'extracted')),
    original_label text,
    PRIMARY KEY (release_id, asset_id, source_posting_id, method, original_label),
    FOREIGN KEY (release_id, asset_id, source_posting_id) REFERENCES analytics.posting
);
CREATE TABLE analytics.salary (
    release_id text,
    asset_id text,
    source_posting_id text,
    original_salary text NOT NULL,
    currency char(3) CHECK (currency ~ '^[A-Z]{3}$'),
    pay_period text,
    lower_bound numeric CHECK (lower_bound >= 0),
    upper_bound numeric CHECK (upper_bound >= lower_bound AND upper_bound >= 0),
    PRIMARY KEY (release_id, asset_id, source_posting_id),
    FOREIGN KEY (release_id, asset_id, source_posting_id) REFERENCES analytics.posting
);
CREATE TABLE analytics.provider_skill_window (
    release_id text,
    asset_id text,
    as_of date,
    window_days integer CHECK (window_days > 0),
    skill_label text,
    rank integer NOT NULL CHECK (rank > 0),
    active_jobs bigint NOT NULL CHECK (active_jobs >= 0),
    share_pct numeric NOT NULL CHECK (share_pct BETWEEN 0 AND 100),
    page_url text NOT NULL,
    attribution text NOT NULL,
    PRIMARY KEY (release_id, asset_id, as_of, window_days, skill_label),
    UNIQUE (release_id, asset_id, as_of, window_days, rank),
    FOREIGN KEY (release_id, asset_id) REFERENCES analytics.release_asset
);
CREATE TABLE analytics.provider_salary_window (
    release_id text,
    asset_id text,
    as_of date,
    window_days integer CHECK (window_days > 0),
    group_type text,
    group_label text,
    stated_salaries integer NOT NULL CHECK (stated_salaries >= 25),
    lower_quartile_lpa numeric NOT NULL CHECK (lower_quartile_lpa >= 0),
    median_lpa numeric NOT NULL CHECK (median_lpa >= lower_quartile_lpa),
    upper_quartile_lpa numeric NOT NULL CHECK (upper_quartile_lpa >= median_lpa),
    currency char(3) NOT NULL CHECK (currency = 'INR'),
    attribution text NOT NULL,
    PRIMARY KEY (release_id, asset_id, as_of, window_days, group_type, group_label),
    FOREIGN KEY (release_id, asset_id) REFERENCES analytics.release_asset
);
CREATE TABLE analytics.programme (
    release_id text,
    asset_id text,
    institution_code text,
    programme_code text,
    reporting_year integer,
    original_label text NOT NULL,
    region_code text,
    graduate_count bigint CHECK (graduate_count >= 0),
    PRIMARY KEY (release_id, asset_id, institution_code, programme_code, reporting_year),
    FOREIGN KEY (release_id, asset_id) REFERENCES analytics.release_asset
);
CREATE TABLE analytics.monthly_demand (
    release_id text,
    asset_id text,
    month date CHECK (extract(day from month) = 1),
    geography text,
    taxonomy text,
    taxonomy_version text,
    occupation_id text,
    skill_id text,
    methodology_version text,
    coverage text NOT NULL CHECK (coverage IN ('complete','partial','missing')),
    distinct_postings bigint CHECK (distinct_postings >= 0),
    eligible_postings bigint CHECK (eligible_postings >= distinct_postings),
    PRIMARY KEY (release_id, asset_id, month, geography, taxonomy, taxonomy_version,
                 occupation_id, skill_id, methodology_version),
    FOREIGN KEY (release_id, asset_id) REFERENCES analytics.release_asset,
    FOREIGN KEY (taxonomy, taxonomy_version, occupation_id) REFERENCES core.occupation,
    FOREIGN KEY (taxonomy, taxonomy_version, skill_id) REFERENCES core.skill,
    CHECK (coverage <> 'missing' OR (distinct_postings IS NULL AND eligible_postings IS NULL)),
    CHECK (coverage <> 'complete' OR (distinct_postings IS NOT NULL AND eligible_postings IS NOT NULL))
);
CREATE TABLE restricted.learner_profile (
    profile_id uuid PRIMARY KEY,
    consent_reference uuid NOT NULL,
    purpose_code text NOT NULL,
    collection_date date NOT NULL,
    retain_until date NOT NULL CHECK (retain_until >= collection_date),
    region_code text
);
REVOKE ALL ON ALL TABLES IN SCHEMA restricted FROM PUBLIC;
