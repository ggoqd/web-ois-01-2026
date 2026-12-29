"""add no_seats_notified_at and outbox sent_at index

Revision ID: 3f7c1a9d2b64
Revises: feb606f95fce
Create Date: 2026-12-26 14:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '3f7c1a9d2b64'
down_revision: Union[str, Sequence[str], None] = 'feb606f95fce'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'events',
        sa.Column('no_seats_notified_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        op.f('ix_outbox_sent_at'), 'outbox', ['sent_at'], unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_outbox_sent_at'), table_name='outbox')
    op.drop_column('events', 'no_seats_notified_at')
