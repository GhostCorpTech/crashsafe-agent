import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

ROOT = Path(__file__).resolve().parents[2]


class Database:
    def __init__(self, dsn: str, pool_size: int = 8):
        self.pool = ConnectionPool(
            dsn,
            kwargs={"row_factory": dict_row, "connect_timeout": 2},
            min_size=0,
            check=ConnectionPool.check_connection,
            max_size=pool_size,
            timeout=3,
            open=True,
        )

    @contextmanager
    def transaction(self) -> Iterator[Connection]:
        with self.pool.connection() as conn:
            conn.execute("SET LOCAL lock_timeout = '2s'")
            conn.execute("SET LOCAL idle_in_transaction_session_timeout = '5s'")
            yield conn

    def close(self) -> None:
        self.pool.close()


def migrate(db: Database, component: str) -> None:
    with db.transaction() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(71642033)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS schema_versions (
                name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT clock_timestamp()
            )
        """)
        for path in sorted((ROOT / "db" / component).glob("*.sql")):
            if conn.execute(
                "SELECT 1 FROM schema_versions WHERE name = %s", (path.name,)
            ).fetchone():
                continue
            conn.execute(path.read_text(encoding="utf-8"), prepare=False)
            conn.execute("INSERT INTO schema_versions(name) VALUES (%s)", (path.name,))


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Apply SQL migrations")
    parser.add_argument("component", choices=["agent", "gateway"])
    args = parser.parse_args()
    db = Database(os.environ[f"{args.component.upper()}_DSN"])
    try:
        migrate(db, args.component)
    finally:
        db.close()


if __name__ == "__main__":
    main()
