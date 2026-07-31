"""add progress calculation fields

Revision ID: 20260717_0011
Revises: 20260717_0010
Create Date: 2026-07-31 10:25:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "20260717_0011"
down_revision: Union[str, None] = "20260717_0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "progress_entries",
        sa.Column("calculated_quantity", sa.Numeric(14, 3), nullable=True),
    )
    op.add_column(
        "progress_entries",
        sa.Column("calculated_unit_symbol", sa.String(length=40), nullable=True),
    )
    op.add_column(
        "progress_entries",
        sa.Column("calculation_method", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "progress_entries",
        sa.Column("calculation_inputs", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("progress_entries", "calculation_inputs")
    op.drop_column("progress_entries", "calculation_method")
    op.drop_column("progress_entries", "calculated_unit_symbol")
    op.drop_column("progress_entries", "calculated_quantity")
