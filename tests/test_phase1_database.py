import os
from pathlib import Path

import psycopg
import pytest

from corenex.ingestion.database import load, migrate

PROCESSED = Path(__file__).resolve().parents[1] / "data" / "processed"


def test_postgres_migration_load_and_replay():
    dsn = os.getenv("CORENEX_TEST_DATABASE_URL")
    if not dsn or not (PROCESSED / "release.json").is_file():
        pytest.skip("requires a disposable database and a built pinned release")
    migrate(dsn)
    migrate(dsn)
    release = load(dsn, PROCESSED)
    assert release == load(dsn, PROCESSED)
    with psycopg.connect(dsn) as connection, connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM analytics.provider_skill_window WHERE release_id = %s", (release,))
        assert cursor.fetchone() == (76,)
        cursor.execute("SELECT count(*) FROM analytics.release_asset WHERE release_id = %s", (release,))
        assert cursor.fetchone() == (5,)
        cursor.execute("SELECT count(*) FROM analytics.monthly_demand")
        assert cursor.fetchone() == (0,)
        with pytest.raises(psycopg.errors.CheckViolation), connection.transaction():
            cursor.execute("UPDATE analytics.provider_skill_window SET share_pct = 101 WHERE release_id = %s",
                           (release,))
