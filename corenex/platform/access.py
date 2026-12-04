"""Opaque sessions and application data access with parameterized queries."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from psycopg.rows import dict_row

HASHER = PasswordHasher()
ROLES = ("student", "institution", "policymaker", "administrator")
PUBLIC_ACCOUNT = "account_id, username, role, institution, enabled"
DUMMY = HASHER.hash(secrets.token_urlsafe())


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Store:
    def __init__(self, dsn):
        self.dsn = dsn

    def connect(self):
        if not self.dsn:
            raise psycopg.OperationalError("Database connection not configured")
        return psycopg.connect(
            self.dsn,
            connect_timeout=3,
            row_factory=dict_row,
            options="-c statement_timeout=5000",
        )

    def login(self, username, password, seconds):
        with self.connect() as db:
            account = db.execute(
                f"SELECT {PUBLIC_ACCOUNT}, password_hash FROM access.account WHERE username=%s",
                (username,),
            ).fetchone()
            try:
                HASHER.verify(account["password_hash"] if account else DUMMY, password)
            except VerificationError:
                return None
            if not account or not account["enabled"]:
                return None
            token = secrets.token_urlsafe(32)
            expires = datetime.now(UTC) + timedelta(seconds=seconds)
            db.execute("DELETE FROM access.session WHERE expires_at <= now()")
            db.execute(
                "INSERT INTO access.session VALUES (%s,%s,%s)",
                (digest(token), account["account_id"], expires),
            )
            return {
                "access_token": token,
                "token_type": "bearer",
                "expires_at": expires,
            }

    def principal(self, token):
        with self.connect() as db:
            return db.execute(
                "SELECT a.account_id,a.username,a.role,a.institution,a.enabled FROM access.account a "
                "JOIN access.session s USING (account_id) WHERE s.token_hash=%s "
                "AND s.expires_at>now() AND a.enabled",
                (digest(token),),
            ).fetchone()

    def logout(self, token):
        with self.connect() as db:
            db.execute(
                "DELETE FROM access.session WHERE token_hash=%s", (digest(token),)
            )

    def accounts(self):
        with self.connect() as db:
            return db.execute(
                f"SELECT {PUBLIC_ACCOUNT} FROM access.account ORDER BY account_id LIMIT 200"
            ).fetchall()

    def create(self, username, password, role, institution, actor=None):
        hashed = HASHER.hash(password)
        with self.connect() as db:
            row = db.execute(
                f"INSERT INTO access.account(username,password_hash,role,institution) VALUES (%s,%s,%s,%s) "
                f"RETURNING {PUBLIC_ACCOUNT}",
                (username, hashed, role, institution),
            ).fetchone()
            if actor is not None:
                db.execute(
                    "INSERT INTO access.audit(actor_id,action,subject_id) VALUES (%s,'account.created',%s)",
                    (actor, row["account_id"]),
                )
            return row

    def disable(self, target, actor):
        with self.connect() as db:
            if not db.execute(
                "UPDATE access.account SET enabled=false WHERE account_id=%s AND enabled RETURNING account_id",
                (target,),
            ).fetchone():
                return False
            db.execute("DELETE FROM access.session WHERE account_id=%s", (target,))
            db.execute(
                "INSERT INTO access.audit(actor_id,action,subject_id) VALUES (%s,'account.disabled',%s)",
                (actor, target),
            )
            return True

    def audit(self):
        with self.connect() as db:
            return db.execute(
                "SELECT at,actor_id,action,subject_id FROM access.audit ORDER BY event_id DESC LIMIT 100"
            ).fetchall()

    def profile(self, account, skill_ids=None):
        with self.connect() as db:
            if skill_ids is not None:
                db.execute(
                    "SELECT account_id FROM access.account WHERE account_id=%s FOR UPDATE",
                    (account,),
                )
                db.execute("DELETE FROM access.profile WHERE account_id=%s", (account,))
                with db.cursor() as cursor:
                    cursor.executemany(
                        "INSERT INTO access.profile VALUES (%s,%s)",
                        [(account, skill) for skill in skill_ids],
                    )
            return [
                row["skill_id"]
                for row in db.execute(
                    "SELECT skill_id FROM access.profile WHERE account_id=%s ORDER BY skill_id",
                    (account,),
                ).fetchall()
            ]

    def occupation_skills(self, occupation):
        with self.connect() as db:
            return db.execute(
                "SELECT skill_id, preferred_label, taxonomy_version FROM core.occupation_skill "
                "JOIN core.skill USING(taxonomy,taxonomy_version,skill_id) "
                "WHERE taxonomy='ESCO' AND occupation_id=%s ORDER BY preferred_label LIMIT 250",
                (occupation,),
            ).fetchall()

    def occupations(self):
        with self.connect() as db:
            return db.execute(
                "SELECT occupation_id,preferred_label,taxonomy_version FROM core.occupation "
                "WHERE taxonomy='ESCO' ORDER BY preferred_label LIMIT 100"
            ).fetchall()

    def warehouse(self):
        with self.connect() as db:
            return db.execute(
                "SELECT r.release_id,r.pipeline_version,r.loaded_at,a.asset_id,a.row_count,a.source_version "
                "FROM analytics.release r JOIN analytics.release_asset a USING(release_id) "
                "WHERE r.release_id=(SELECT release_id FROM analytics.release ORDER BY loaded_at DESC LIMIT 1) "
                "ORDER BY a.asset_id"
            ).fetchall()

    def regions(self):
        with self.connect() as db:
            return db.execute(
                "SELECT COALESCE(region_code,'Unresolved') AS region, count(*) AS count "
                "FROM analytics.posting WHERE release_id=(SELECT release_id FROM analytics.release "
                "ORDER BY loaded_at DESC LIMIT 1) GROUP BY region ORDER BY count DESC"
            ).fetchall()
