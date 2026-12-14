"""Index library notices by title."""
from pathlib import Path

from alembic import op


revision = '0002_notice_title_index'
down_revision = '0001_library_notice'


def upgrade():
    sql = Path(__file__).resolve().parents[1] / 'sql' / '0002_notice_title_index.sql'
    op.execute(sql.read_text(encoding='utf-8'))
