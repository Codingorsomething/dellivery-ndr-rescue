"""add execution started timestamp

Revision ID: 9c9d3a10014e
Revises: 23392f917fce
Create Date: 2026-12-26 20:46:40.764692

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9c9d3a10014e'
down_revision: Union[str, Sequence[str], None] = '23392f917fce'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "conversations",
        sa.Column(
            "execution_started_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("conversations", "execution_started_at")