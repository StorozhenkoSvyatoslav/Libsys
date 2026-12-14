from decimal import Decimal
from urllib.parse import urlparse

import pytest
from werkzeug.security import check_password_hash

from models import Book, Branch, Faculty, Favorite, Holding, Review, Role, User, db


@pytest.mark.parametrize(('query', 'titles'), [('', {'Дюна', '1984'}), ('?q=дЮнА', {'Дюна'}),
    ('?author=оруэлл&year=1949', {'1984'}), ('?publisher=звезда', {'Дюна'}), ('?q=absent', set())])
def test_catalog_filters_and_result_count(client, query, titles):
    response = client.get('/catalog' + query)
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert f'id="catalog-total">{len(titles)}</strong>' in body
    for book in {'Дюна', '1984'}:
        assert (f'>{book}</h2>' in body) == (book in titles)


def test_signed_in_catalog_filters_by_branch(sign_in, sample):
    response = sign_in('reader').get('/catalog', query_string={'branch_id': sample['north']})
    assert response.status_code == 200
    assert 'id="catalog-total">1</strong>' in response.get_data(as_text=True)


def test_registration_persists_hashed_credentials(client, application):
    form = {'username': 'new-reader', 'email': 'new.reader@example.com', 'password': 'fixture-value',
            'password_confirm': 'fixture-value'}
    assert urlparse(client.post('/auth/register', data=form).location).path == '/auth/login'
    assert client.post('/auth/register', data=form).status_code == 200
    with application.app_context():
        users = User.query.filter_by(email=form['email']).all()
        assert len(users) == 1 and users[0].role == Role.USER
        assert users[0].password_hash != form['password']
        assert check_password_hash(users[0].password_hash, form['password'])


def test_login_logout_and_protected_profile(client, sign_in):
    assert urlparse(client.get('/profile').location).path == '/auth/login'
    invalid = client.post('/auth/login', data={'email': 'reader@example.com', 'password': 'invalid'})
    assert invalid.status_code == 200
    assert 'Неверный email или пароль' in invalid.get_data(as_text=True)
    assert sign_in('reader').get('/profile').status_code == 200
    assert client.get('/auth/logout').status_code == 302
    assert urlparse(client.get('/profile').location).path == '/auth/login'


def test_reader_cannot_change_inventory_or_view_reports(sign_in):
    client = sign_in('reader')
    assert client.get('/library/branches').status_code == 200
    assert client.post('/library/branches/new', data={'name': 'Запрет'}).status_code == 403
    assert client.get('/library/reports').status_code == 403


def test_branch_creation_edit_uniqueness_and_delete(sign_in, application):
    client = sign_in('editor')
    assert client.post('/library/branches/new', data={'name': '  Восточный  ', 'address': 'Улица 1'}).status_code == 302
    assert client.post('/library/branches/new', data={'name': 'ВОСТОЧНЫЙ'}).status_code == 409
    with application.app_context():
        branch = Branch.query.filter_by(name_key='восточный').one()
        branch_id = branch.id
        assert (branch.name, branch.address) == ('Восточный', 'Улица 1')
    assert client.post(f'/library/branches/{branch_id}/edit', data={'name': 'Западный'}).status_code == 302
    assert 'Западный' in client.get('/library/branches').get_data(as_text=True)
    assert client.post(f'/library/branches/{branch_id}/delete').status_code == 302
    with application.app_context():
        assert db.session.get(Branch, branch_id) is None


def test_faculty_creation_and_edit(sign_in, application):
    client = sign_in('editor')
    assert client.post('/library/faculties/new', data={'name': '  Исторический  '}).status_code == 302
    with application.app_context():
        faculty_id = Faculty.query.filter_by(name_key='исторический').one().id
    assert client.post(f'/library/faculties/{faculty_id}/edit', data={'name': 'Математический'}).status_code == 302
    assert 'Математический' in client.get('/library/faculties').get_data(as_text=True)


def test_book_card_creation_and_edit(sign_in, application):
    client = sign_in('editor')
    form = dict(title='Новая книга', authors='Автор', publisher='Издательство', year='2000',
                pages='120', illustrations='2', price='15.50')
    assert client.post('/book/add', data=form).status_code == 302
    with application.app_context():
        book = Book.query.filter_by(title=form['title']).one()
        assert (book.price, book.illustrations) == (Decimal('15.50'), 2)
        book_id = book.id
    assert client.post(f'/book/{book_id}/edit', data={**form, 'title': 'Исправленная книга'}).status_code == 302
    assert 'Исправленная книга' in client.get(f'/book/{book_id}').get_data(as_text=True)


def test_holding_create_edit_delete_and_branch_protection(sign_in, application, sample):
    client = sign_in('editor')
    path = f"/library/books/{sample['second']}/holdings"
    form = {'branch_id': sample['north'], 'copies': 8, 'student_loans': 3, 'faculty_ids': [sample['faculty']]}
    assert client.post(path + '/new', data=form).status_code == 302
    assert client.post(path + '/new', data=form).status_code == 409
    with application.app_context():
        holding = Holding.query.filter_by(book_id=sample['second']).one()
        assert (holding.copies, holding.student_loans, holding.faculties[0].id) == (8, 3, sample['faculty'])
        holding_id = holding.id
    assert client.post(f'{path}/{holding_id}/edit', data={**form, 'branch_id': sample['south']}).status_code == 302
    assert 'Южный' in client.get(path).get_data(as_text=True)
    assert client.post(f"/library/branches/{sample['south']}/delete").status_code == 409
    assert client.post(f'{path}/{holding_id}/delete').status_code == 302
    with application.app_context():
        assert db.session.get(Holding, holding_id) is None


def test_inventory_report_rendering(sign_in, sample):
    client = sign_in('editor')
    response = client.get('/library/reports', query_string={'book_id': sample['first'], 'branch_id': sample['north']})
    assert response.status_code == 200
    assert 'Инженерный' in response.get_data(as_text=True)
    assert client.get('/library/reports?book_id=9999').status_code == 404


def test_add_remove_favorite_and_prevent_duplicate_review(sign_in, application, sample):
    client = sign_in('reader')
    favorite = f"/favorite/{sample['first']}"
    assert client.post(favorite).status_code == 302
    with application.app_context():
        assert Favorite.query.filter_by(user_id=sample['reader']).one().book_id == sample['first']
    assert client.post(favorite).status_code == 302
    review = f"/book/{sample['first']}/review"
    assert client.post(review, data={'text': 'Хорошая книга', 'rating': 5}).status_code == 302
    assert client.post(review, data={'text': 'Повторный отзыв', 'rating': 3}).status_code == 302
    with application.app_context():
        assert Favorite.query.filter_by(user_id=sample['reader']).count() == 0
        assert Review.query.filter_by(book_id=sample['first']).one().rating == 5
