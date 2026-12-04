"""Deploy schema and roles, bootstrap an account, or fingerprint an artifact."""

import argparse
import getpass
import json
from pathlib import Path

import psycopg
from psycopg import sql

from .access import ROLES, Store
from .evidence import artifact_hash
from .settings import DATA, secret


def provision(owner_dsn, app_password):
    if len(app_password) < 16:
        raise ValueError(
            "The database service password must contain at least 16 characters"
        )
    with psycopg.connect(owner_dsn) as connection:
        if (
            connection.execute(
                "SELECT 1 FROM pg_roles WHERE rolname='corenex_runtime'"
            ).fetchone()
            is None
        ):
            connection.execute(
                "CREATE ROLE corenex_runtime LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT"
            )
        connection.execute(
            sql.SQL("ALTER ROLE corenex_runtime PASSWORD {}").format(
                sql.Literal(app_password)
            )
        )
        connection.execute(
            "GRANT USAGE ON SCHEMA access, analytics, core TO corenex_runtime"
        )
        connection.execute("GRANT SELECT, INSERT ON access.account TO corenex_runtime")
        connection.execute(
            "GRANT UPDATE (enabled) ON access.account TO corenex_runtime"
        )
        connection.execute(
            "GRANT SELECT, INSERT, DELETE ON access.session, access.profile TO corenex_runtime"
        )
        connection.execute("GRANT SELECT, INSERT ON access.audit TO corenex_runtime")
        connection.execute(
            "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA access TO corenex_runtime"
        )
        connection.execute(
            "GRANT SELECT ON analytics.release, analytics.release_asset, core.skill, core.occupation_skill, core.occupation "
            "TO corenex_runtime"
        )
        connection.execute(
            "GRANT SELECT (release_id,region_code) ON analytics.posting TO corenex_runtime"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    migrate = commands.add_parser("migrate")
    migrate.add_argument("--load-warehouse", action="store_true")
    account = commands.add_parser("account")
    account.add_argument("username")
    account.add_argument("role", choices=ROLES)
    account.add_argument("--institution")
    fingerprint = commands.add_parser("fingerprint")
    fingerprint.add_argument("artifact", type=Path)
    args = parser.parse_args()
    if args.command == "fingerprint":
        print(artifact_hash(args.artifact))
        return
    if args.command == "migrate":
        from corenex.ingestion.database import load, migrate

        dsn = secret("CORENEX_OWNER_DSN")
        password = secret("CORENEX_DB_APP_PASSWORD")
        if not dsn or not password:
            parser.error("Owner DSN and generated app database password are required")
        migrate(dsn)
        provision(dsn, password)
        if args.load_warehouse:
            print(json.dumps({"warehouse_release": load(dsn, DATA / "processed")}))
        return
    if (args.role == "institution") != bool(args.institution):
        parser.error("Supply an institution only for an institution role")
    dsn = secret("CORENEX_APP_DSN")
    if not dsn:
        parser.error("Runtime DSN is required")
    password = secret("CORENEX_BOOTSTRAP_PASSWORD") or getpass.getpass(
        "Account password: "
    )
    if not 12 <= len(password) <= 256:
        parser.error("Use a password of 12–256 characters")
    saved = Store(dsn).create(
        args.username.lower(), password, args.role, args.institution
    )
    print(json.dumps(saved))


if __name__ == "__main__":
    main()
