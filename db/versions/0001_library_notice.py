"""Create the library notice board."""
from pathlib import Path

import sqlalchemy as sa
from alembic import op


revision = '0001_library_notice'
down_revision = None


def upgrade():
    sql = Path(__file__).resolve().parents[1] / 'sql' / '0001_library_notice.sql'
    op.execute(sql.read_text(encoding='utf-8'))
    notices = sa.table('library_notice', sa.column('title'))
    op.bulk_insert(notices, [{'title': 'Объявления библиотеки доступны в каталоге Libsys.'}])
