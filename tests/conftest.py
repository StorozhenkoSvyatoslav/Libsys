from secrets import token_hex

import pytest
from werkzeug.security import generate_password_hash

from config import Config
from models import Book, Branch, Faculty, Holding, Role, User, db
from setup_db import initialize_database


@pytest.fixture(scope='session')
def application():
    with pytest.MonkeyPatch.context() as settings:
        settings.setattr(Config, 'SQLALCHEMY_DATABASE_URI', 'sqlite://')
        settings.setattr(Config, 'SECRET_KEY', token_hex(32))
        from app import app
        app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        yield app


@pytest.fixture
def sample(application, tmp_path, monkeypatch):
    monkeypatch.setitem(application.config, 'UPLOAD_FOLDER', str(tmp_path / 'uploads'))
    with application.app_context():
        initialize_database()
        editor = User(username='editor', email='editor@example.com', role=Role.LIBRARIAN,
                      password_hash=generate_password_hash('library-fixture'))
        reader = User(username='reader', email='reader@example.com', role=Role.USER,
                      password_hash=generate_password_hash('library-fixture'))
        north = Branch(name='Северный', name_key='северный')
        south = Branch(name='Южный', name_key='южный')
        faculty = Faculty(name='Инженерный', name_key='инженерный')
        first = Book(title='Дюна', authors='Фрэнк Герберт', publisher='Звезда', year=1965,
                     pages=412, author=editor)
        second = Book(title='1984', authors='Джордж Оруэлл', publisher='Север', year=1949,
                      pages=328, author=editor)
        first.holdings = [Holding(branch=north, copies=4, student_loans=2, faculties=[faculty]),
                          Holding(branch=south, copies=3, student_loans=1, faculties=[faculty])]
        db.session.add_all([reader, first, second])
        db.session.commit()
        ids = dict(first=first.id, second=second.id, north=north.id, south=south.id,
                   faculty=faculty.id, editor=editor.id, reader=reader.id)
    try:
        yield ids
    finally:
        with application.app_context():
            db.session.remove()
            db.drop_all()


@pytest.fixture
def client(application, sample):
    return application.test_client()


@pytest.fixture
def sign_in(client):
    def login(role):
        response = client.post('/auth/login', data={'email': f'{role}@example.com', 'password': 'library-fixture'})
        assert response.status_code == 302
        return client
    return login
