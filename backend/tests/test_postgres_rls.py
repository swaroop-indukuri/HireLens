"""Runs only when TEST_DATABASE_URL points at a Postgres database (e.g. a Supabase test
schema). It applies the real migrations and checks that row level security is on for every
table and that Supabase's public roles have no access.

    TEST_DATABASE_URL=postgresql://... pytest tests/test_postgres_rls.py
"""

import os
import subprocess
import sys
import uuid

import pytest
from sqlalchemy import create_engine, text

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


def test_migrations_enable_rls_everywhere():
    schema = f"rls_test_{uuid.uuid4().hex[:8]}"
    base = URL.replace("postgres://", "postgresql+psycopg://").replace(
        "postgresql://", "postgresql+psycopg://"
    )
    sep = "&" if "?" in base else "?"
    scoped = f"{base}{sep}options=-csearch_path%3D{schema}"
    admin = create_engine(base)
    with admin.begin() as c:
        c.execute(text(f'CREATE SCHEMA "{schema}"'))
    try:
        env = {**os.environ, "DATABASE_URL": scoped}
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"], check=True, env=env
        )
        with admin.connect() as c:
            rows = c.execute(
                text(
                    "SELECT c.relname, c.relrowsecurity FROM pg_class c "
                    "JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = :s AND c.relkind = 'r'"
                ),
                {"s": schema},
            ).all()
            assert rows, "no tables created"
            assert all(rls for _, rls in rows), [n for n, rls in rows if not rls]
            for role in ("anon", "authenticated"):
                exists = c.execute(
                    text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": role}
                ).first()
                if not exists:
                    continue
                for name, _ in rows:
                    can = c.execute(
                        text("SELECT has_table_privilege(:r, :t, 'SELECT')"),
                        {"r": role, "t": f'"{schema}"."{name}"'},
                    ).scalar()
                    assert not can, f"{role} can SELECT {name}"
    finally:
        with admin.begin() as c:
            c.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
