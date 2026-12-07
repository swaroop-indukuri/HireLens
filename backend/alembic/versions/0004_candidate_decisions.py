"""Candidate manual override and interview questions.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
    with op.batch_alter_table("candidates") as batch:
        batch.add_column(sa.Column("override_band", sa.String(20)))
        batch.add_column(sa.Column("override_reason", sa.Text()))
        batch.add_column(sa.Column("override_by", sa.Uuid()))
        batch.add_column(sa.Column("override_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("interview_questions", json_type))
        batch.create_check_constraint(
            "ck_candidates_override_band",
            "override_band is null or override_band in "
            "('Strong','Possible','Not yet matched','Review')",
        )


def downgrade() -> None:
    with op.batch_alter_table("candidates") as batch:
        batch.drop_constraint("ck_candidates_override_band", type_="check")
        for col in (
            "interview_questions", "override_at", "override_by", "override_reason", "override_band",
        ):
            batch.drop_column(col)
