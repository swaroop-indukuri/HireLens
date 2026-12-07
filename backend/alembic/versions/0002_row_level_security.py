"""Enable row level security on every table (Postgres / Supabase only).

Supabase exposes the `public` schema through its REST API using the `anon` and
`authenticated` roles. With RLS enabled and no policies, and privileges revoked, those roles
can read and write nothing. The FastAPI app connects as the table owner, which is not
subject to these rules, and enforces organisation scoping itself.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TABLES = [
    "organisations", "users", "jobs", "criteria", "candidates", "resumes", "scores",
    "stage_history", "notes", "processing_queue", "audit_log", "alembic_version",
]  # fmt: skip


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(
            f"""
            DO $$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                REVOKE ALL ON "{table}" FROM anon;
              END IF;
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                REVOKE ALL ON "{table}" FROM authenticated;
              END IF;
            END $$;
            """
        )


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in TABLES:
        op.execute(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY')
