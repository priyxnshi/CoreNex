"""Apply SQL migrations and transactionally materialise a validated release."""

import hashlib
import json
from pathlib import Path

import psycopg
import pandas as pd
from psycopg import sql
from psycopg.types.json import Jsonb

from .pipeline import read_release

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"
LOCK_KEY = 716544585172


def migrate(dsn):
    with psycopg.connect(dsn) as connection, connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
        cursor.execute("CREATE TABLE IF NOT EXISTS public.corenex_migration "
                       "(name text PRIMARY KEY, sha256 text NOT NULL)")
        for path in sorted(MIGRATIONS.glob("*.sql")):
            content = path.read_bytes()
            sha = hashlib.sha256(content).hexdigest()
            cursor.execute("SELECT sha256 FROM public.corenex_migration WHERE name = %s", (path.name,))
            previous = cursor.fetchone()
            if previous is None:
                cursor.execute(content.decode())
                cursor.execute("INSERT INTO public.corenex_migration VALUES (%s, %s)", (path.name, sha))
            elif previous[0] != sha:
                raise ValueError(f"applied migration was changed: {path.name}")


def insert_rows(cursor, schema, table, columns, rows, *, shared_reference=False):
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
        sql.Identifier(schema, table), sql.SQL(", ").join(map(sql.Identifier, columns)),
        sql.SQL(", ").join([sql.Placeholder()] * len(columns)),
    )
    if shared_reference:
        query += sql.SQL(" ON CONFLICT DO NOTHING")
    cursor.executemany(query, rows)


def load_postings(cursor, release, asset, frame):
    employers = frame[["employer_key", "company_clean"]].drop_duplicates("employer_key")
    titles = frame[["title_key", "title_clean"]].drop_duplicates("title_key")
    insert_rows(cursor, "core", "employer", ("employer_key", "display_name"),
                employers.itertuples(index=False, name=None), shared_reference=True)
    insert_rows(cursor, "core", "job_title", ("title_key", "canonical_label"),
                titles.itertuples(index=False, name=None), shared_reference=True)
    columns = ("release_id", "asset_id", "source_posting_id", "source_row", "employer_key", "title_key",
               "original_title", "original_employer", "original_location", "country_code", "region_code",
               "city", "posted_date", "is_remote", "title_language")
    rows = (
        (release, asset, row.source_posting_id, row.source_row, row.employer_key, row.title_key, row.title,
         row.company, row.location or None, "IN",
         None if pd.isna(row.region_code) else row.region_code,
         None if pd.isna(row.city) else row.city, row.posted_date or None,
         row.is_remote, row.title_language)
        for row in frame.itertuples(index=False)
    )
    insert_rows(cursor, "analytics", "posting", columns, rows)


def load_windows(cursor, release, asset, frame):
    items = frame.assign(release_id=release, asset_id=asset)
    if asset == "jobspiq_skills":
        items = items.rename(columns={"share_of_tech_jobs_pct": "share_pct", "skill": "skill_label"})
        table = "provider_skill_window"
        cols = ("skill_label", "rank", "active_jobs", "share_pct", "page_url")
    else:
        items = items.rename(columns={"group": "group_label"}).assign(currency="INR")
        table = "provider_salary_window"
        cols = ("group_type", "group_label", "stated_salaries", "lower_quartile_lpa",
                "median_lpa", "upper_quartile_lpa", "currency")
    cols = ("release_id", "asset_id", "as_of", "window_days", "attribution", *cols)
    insert_rows(cursor, "analytics", table, cols, items[list(cols)].itertuples(index=False, name=None))


def load_reference(cursor, release, asset, frame):
    esco = asset == "esco_software_developer"
    keyed = frame.assign(taxonomy="ESCO" if esco else "ONET")
    prefix = ["taxonomy", "taxonomy_version"]
    for table, identifier, label in (("occupation", "occupation_id", "occupation_label"),
                                     ("skill", "skill_id", "skill_label")):
        keys = [*prefix, identifier]
        input_cols = [*keys, label]
        output_cols = [*keys, "preferred_label"]
        if esco and table == "occupation":
            keyed["occupation_aliases"] = keyed["occupation_aliases"].map(list)
            input_cols.extend(["occupation_description", "occupation_aliases"])
            output_cols.extend(["description", "alternate_labels"])
        rows = keyed[input_cols].drop_duplicates(keys).itertuples(index=False, name=None)
        insert_rows(cursor, "core", table, output_cols, rows, shared_reference=True)
    keys = [*prefix, "occupation_id", "skill_id"]
    insert_rows(cursor, "core", "occupation_skill", keys,
                keyed[keys].itertuples(index=False, name=None), shared_reference=True)
    records = (
        (release, asset, row.taxonomy, row.taxonomy_version, row.occupation_id, row.skill_id,
         row.relationship if esco else "workplace_example",
         Jsonb({} if esco else {"hot_technology": row.hot_technology, "in_demand": row.in_demand}))
        for row in keyed.itertuples(index=False)
    )
    insert_rows(cursor, "analytics", "reference_record",
                ["release_id", "asset_id", *keys, "relationship", "source_flags"], records)


def load(dsn, processed):
    manifest, frames = read_release(processed)
    fingerprint = {"pipeline": manifest["pipeline_version"],
                   "outputs": {key: item["sha256"] for key, item in manifest["datasets"].items()}}
    release = hashlib.sha256(json.dumps(fingerprint, sort_keys=True).encode()).hexdigest()
    with psycopg.connect(dsn) as connection, connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
        cursor.execute("INSERT INTO analytics.release (release_id, pipeline_version) VALUES (%s, %s) "
                       "ON CONFLICT DO NOTHING RETURNING release_id", (release, manifest["pipeline_version"]))
        if cursor.fetchone() is None:
            return release
        for asset, item in manifest["datasets"].items():
            source = item["source"]
            cursor.execute("INSERT INTO core.source_snapshot VALUES (%s,%s,%s,%s,%s,%s,%s,%s) "
                           "ON CONFLICT DO NOTHING",
                           (asset, source["version"], source["sha256"], source["acquired_at"],
                            source["filename"], source["url"], source["licence"], Jsonb(source)))
            cursor.execute("INSERT INTO analytics.release_asset VALUES (%s,%s,%s,%s,%s,%s)",
                           (release, asset, source["version"], source["sha256"], item["sha256"], item["rows"]))
            frame = frames[asset]
            if asset == "lynceus_jobs":
                load_postings(cursor, release, asset, frame)
            elif asset.startswith("jobspiq_"):
                load_windows(cursor, release, asset, frame)
            elif asset in {"onet_software", "esco_software_developer"}:
                load_reference(cursor, release, asset, frame)
            else:
                raise ValueError(f"no PostgreSQL loader for {asset}")
    return release
