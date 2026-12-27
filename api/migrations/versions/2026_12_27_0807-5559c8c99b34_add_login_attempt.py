"""add login attempt

Revision ID: 5559c8c99b34
Revises: 7222c5e25ea9
Create Date: 2026-12-27 08:07:44.078745

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '5559c8c99b34'
down_revision: Union[str, Sequence[str], None] = '7222c5e25ea9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('login_attempt',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('email', sa.Text(), nullable=False),
    sa.Column('attempted_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('login_attempt_pkey'))
    )
    op.create_index('login_attempt_email_time_idx', 'login_attempt', [sa.literal_column('lower(email)'), 'attempted_at'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('login_attempt_email_time_idx', table_name='login_attempt')
    op.drop_table('login_attempt')
