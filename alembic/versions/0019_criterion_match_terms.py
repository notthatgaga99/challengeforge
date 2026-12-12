"""Store the terms a criterion is scored against.

Revision ID: 0019_criterion_match_terms
Revises: 0018_sessions
Create Date: 2026-12-12
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0019_criterion_match_terms"
down_revision: Union[str, Sequence[str], None] = "0018_sessions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "evaluation_criteria",
        sa.Column("match_terms", sa.Text(), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("evaluation_criteria", "match_terms")
