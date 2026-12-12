"""Remember the write-up name shown to the participant.

Revision ID: 0020_artifact_filename
Revises: 0019_criterion_match_terms
Create Date: 2026-12-12
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0020_artifact_filename"
down_revision: Union[str, Sequence[str], None] = "0019_criterion_match_terms"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "submissions",
        sa.Column("artifact_filename", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("submissions", "artifact_filename")
