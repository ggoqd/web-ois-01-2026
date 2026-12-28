"""rename session to sessions

Модель AuthSession названа `sessions`, а миграция 7222c5e25ea9 создаёт `session` —
на чистой базе вход падал с «relation sessions does not exist». Переименовываем таблицу
вместе с индексом и ограничениями, чтобы не пересоздавать её и не терять сессии.

Revision ID: ecfc9a316483
Revises: 7222c5e25ea9
Create Date: 2026-12-28 17:16:00.000000
"""

from typing import Sequence, Union

from alembic import op

revision: str = 'ecfc9a316483'
down_revision: Union[str, Sequence[str], None] = '7222c5e25ea9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.rename_table('session', 'sessions')
    op.execute('ALTER TABLE sessions RENAME CONSTRAINT session_pkey TO sessions_pkey')
    op.execute('ALTER TABLE sessions RENAME CONSTRAINT session_token_hash_key TO sessions_token_hash_key')
    op.execute('ALTER TABLE sessions RENAME CONSTRAINT session_user_id_fkey TO sessions_user_id_fkey')
    op.execute('ALTER INDEX session_user_id_idx RENAME TO sessions_user_id_idx')


def downgrade() -> None:
    op.execute('ALTER INDEX sessions_user_id_idx RENAME TO session_user_id_idx')
    op.execute('ALTER TABLE sessions RENAME CONSTRAINT sessions_user_id_fkey TO session_user_id_fkey')
    op.execute('ALTER TABLE sessions RENAME CONSTRAINT sessions_token_hash_key TO session_token_hash_key')
    op.execute('ALTER TABLE sessions RENAME CONSTRAINT sessions_pkey TO session_pkey')
    op.rename_table('sessions', 'session')
