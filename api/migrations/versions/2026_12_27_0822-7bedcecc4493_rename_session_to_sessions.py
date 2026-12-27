"""rename session to sessions

Модель AuthSession в этой ветке названа `sessions`, а миграция создавала `session` —
на чистой базе вход падал с «relation sessions does not exist». Переименовываем таблицу
и её индекс, чтобы старые базы не пришлось пересоздавать.

Revision ID: 7bedcecc4493
Revises: 7222c5e25ea9
Create Date: 2026-12-27 08:22:00.000000
"""

from typing import Sequence, Union

from alembic import op

revision: str = '7bedcecc4493'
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
