from io import BytesIO

import pytest
from sqlalchemy import inspect
from werkzeug.datastructures import MultiDict

from forms import BookForm, trim
from library import LibraryError, inventory_report
from models import db
from setup_db import initialize_database
from utils import get_file_md5, markdown_to_html


@pytest.mark.parametrize(('value', 'expected'), [('  Книга  ', 'Книга'), (None, None), (7, 7)])
def test_trim_preserves_non_strings(value, expected):
    assert trim(value) == expected


def test_cover_fingerprint_preserves_stream_position_for_upload():
    source = BytesIO(b'abc')
    assert get_file_md5(source) == '900150983cd24fb0d6963f7d28e17f72'
    assert source.tell() == 0


def test_markdown_preserves_formatting_and_escapes_raw_html():
    result = markdown_to_html('**Book** <em>literal</em>')
    assert '<strong>Book</strong>' in result
    assert '&lt;em&gt;literal&lt;/em&gt;' in result


@pytest.mark.parametrize(('field', 'value'), [('pages', '0'), ('year', '0'), ('price', '-1'),
                                               ('price', '10.123'), ('price', 'NaN')])
def test_book_form_rejects_out_of_range_fields(application, field, value):
    values = dict(title='Книга', authors='Автор', year='2000', publisher='Издательство',
                  pages='125', illustrations='0', price='10.00')
    values[field] = value
    with application.test_request_context():
        form = BookForm(MultiDict(values))
        form.genres.choices = []
        assert not form.validate()
        assert form[field].errors


def test_database_schema_initialization_is_idempotent(application, sample):
    with application.app_context():
        initialize_database()
        assert {'user', 'book', 'holding', 'branch', 'faculty'} <= set(inspect(db.engine).get_table_names())
        assert db.session.connection().exec_driver_sql('PRAGMA foreign_keys').scalar_one() == 1


def test_inventory_totals_and_distinct_faculties(application, sample):
    with application.app_context():
        overall = inventory_report(sample['first'])
        regional = inventory_report(sample['first'], sample['north'])
        assert (overall['copies'], overall['total_copies'], overall['faculties']) == (7, 7, ['Инженерный'])
        assert (regional['copies'], regional['total_copies']) == (4, 7)
        with pytest.raises(LibraryError) as invalid:
            inventory_report(9999)
        assert invalid.value.status == 404
