import os

import pytest

from crashsafe.db import Database, migrate


@pytest.fixture(scope="session")
def gateway_dsn():
    dsn = os.getenv("TEST_GATEWAY_DSN")
    if not dsn:
        pytest.skip("set TEST_GATEWAY_DSN to an isolated real PostgreSQL database")
    db = Database(dsn)
    migrate(db, "gateway")
    db.close()
    return dsn
