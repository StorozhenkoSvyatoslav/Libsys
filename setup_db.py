import os
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile

import click
from flask import current_app
from sqlalchemy import event, inspect, select
from sqlalchemy.schema import CreateColumn
from werkzeug.security import generate_password_hash

from models import Book, Branch, Category, Cover, Faculty, Holding, Role, User, db


def instance_secret(instance_path):
    location = Path(instance_path)
    location.mkdir(parents=True, exist_ok=True)
    key = location / '.secret-key'
    if not key.exists():
        with NamedTemporaryFile(dir=location, delete=False) as temporary:
            temporary.write(secrets.token_bytes(32))
        generated = Path(temporary.name)
        try:
            if os.name == 'nt':
                generated.rename(key)
            else:
                key.hardlink_to(generated)
        except FileExistsError:
            pass
        finally:
            generated.unlink(missing_ok=True)
    return key.read_bytes()


def configure_database(app):
    with app.app_context():
        engine = db.engine
        if engine.dialect.name != 'sqlite':
            raise RuntimeError('Укажите путь к базе SQLite в LIBSYS_DATABASE.')

        @event.listens_for(engine, 'connect')
        def on_connect(connection, _record):
            connection.execute('PRAGMA foreign_keys = ON')
            connection.create_function('casefold', 1, lambda value: value.casefold() if value is not None else None)


def initialize_database():
    with db.engine.begin() as connection:
        connection.exec_driver_sql('BEGIN IMMEDIATE')
        db.metadata.create_all(connection)
        existing = {column['name'] for column in inspect(connection).get_columns('book')}
        for field in ('authors', 'illustrations', 'price'):
            if field not in existing:
                definition = CreateColumn(Book.__table__.columns[field]).compile(dialect=connection.dialect)
                connection.exec_driver_sql(f'ALTER TABLE book ADD COLUMN {definition}')


def seed_demo():
    if db.session.scalar(select(User.id).limit(1)) is not None:
        raise click.ClickException('Демонстрационные данные можно загрузить только в пустую базу.')
    accounts = [
        ('admin', 'admin@libsys.ru', 'admin123', Role.ADMIN),
        ('moderator', 'moderator@libsys.ru', 'moderator123', Role.MODERATOR),
        ('author_1', 'author1@libsys.ru', 'author1', Role.AUTHOR),
        ('author_2', 'author2@libsys.ru', 'author2', Role.AUTHOR),
    ]
    users = {
        name: User(username=name, email=email, password_hash=generate_password_hash(password),
                   role=role, is_verified=True)
        for name, email, password, role in accounts
    }
    categories = {
        name: Category(name=name)
        for name in ('Фантастика', 'Фэнтези', 'Детектив', 'Романтика', 'Научная литература',
                     'Классика', 'Ужасы', 'Приключения', 'Драма', 'Юмор')
    }
    db.session.add_all([*users.values(), *categories.values()])
    central = Branch(name='Центральная библиотека', name_key='центральная библиотека')
    study = Branch(name='Учебный филиал', name_key='учебный филиал')
    humanities = Faculty(name='Гуманитарный факультет', name_key='гуманитарный факультет')
    engineering = Faculty(name='Инженерный факультет', name_key='инженерный факультет')
    db.session.add_all([central, study, humanities, engineering])
    books = [
        ('Дюна', 'Фрэнк Герберт', 1965, 412, 'dune', ('Фантастика', 'Фэнтези')),
        ('1984', 'Джордж Оруэлл', 1949, 328, '1984', ('Фантастика', 'Ужасы')),
        ('Мастер и Маргарита', 'Михаил Афанасьевич Булгаков', 1967, 512, 'master', ('Классика', 'Фантастика')),
        ('Тень ветра', 'Карлос Руис Сафон', 2001, 576, 'shadow_wind', ('Детектив', 'Классика')),
        ('Властелин колец. Братство кольца', 'Джон Рональд Руэл Толкин', 1954, 480, 'lotr', ('Фэнтези', 'Приключения')),
        ('Убить пересмешника', 'Харпер Ли', 1960, 336, 'mockingbird', ('Классика', 'Драма')),
        ('Преступление и наказание', 'Фёдор Михайлович Достоевский', 1866, 672, 'crime', ('Классика', 'Драма')),
        ('Над пропастью во ржи', 'Джером Дэвид Сэлинджер', 1951, 288, 'catcher', ('Классика', 'Драма')),
        ('Автостопом по галактике', 'Дуглас Адамс', 1979, 224, 'hitchhiker', ('Фантастика', 'Юмор')),
        ('Песнь льда и огня. Игра престолов', 'Джордж Реймонд Ричард Мартин', 1996, 864, 'got', ('Фэнтези', 'Драма')),
        ('451 градус по Фаренгейту', 'Рэй Дуглас Брэдбери', 1953, 256, 'fahrenheit', ('Фантастика', 'Классика')),
    ]
    for number, (title, authors, year, pages, cover, genres) in enumerate(books, 1):
        book = Book(title=title, authors=authors, year=year, pages=pages, price=Decimal('450.00'),
                    publisher='Учебный каталог', author=users['author_1' if number <= 5 else 'author_2'],
                    genres=[categories[name] for name in genres])
        book.cover = Cover(filename=f'covers/{cover}.jpg', mime_type='image/jpeg', md5_hash=f'demo-{cover}')
        book.holdings.append(Holding(branch=central, copies=number + 4, student_loans=number, faculties=[humanities]))
        if number <= 3:
            book.holdings.append(Holding(branch=study, copies=3, student_loans=2, faculties=[humanities, engineering]))
        db.session.add(book)
    db.session.commit()


def register_commands(app):
    @app.cli.command('init-db')
    def init_db_command():
        """Создать базу данных или обновить её схему."""
        initialize_database()
        click.echo('База данных готова.')

    @app.cli.command('seed-demo')
    def seed_demo_command():
        """Загрузить учебный каталог и демонстрационные аккаунты."""
        initialize_database()
        seed_demo()
        click.echo('Демонстрационный вход: admin@libsys.ru / admin123')

    @app.cli.command('set-role')
    @click.argument('email')
    @click.argument('role', type=click.Choice([role.value for role in Role]))
    def set_role_command(email, role):
        """Назначить роль зарегистрированному пользователю."""
        initialize_database()
        user = db.session.scalar(select(User).where(User.email == email))
        if user is None:
            raise click.ClickException('Пользователь с таким адресом не найден.')
        user.role = Role(role)
        db.session.commit()
        click.echo(f'Роль {role} назначена пользователю {user.username}.')

    @app.cli.command('backup-db')
    @click.option('--output', type=click.Path(path_type=Path, dir_okay=False))
    def backup_db_command(output):
        """Сохранить согласованную копию базы SQLite."""
        database = db.engine.url.database
        if database in (None, '', ':memory:') or not Path(database).is_file():
            raise click.ClickException('Сначала создайте базу данных командой init-db.')
        if output is None:
            timestamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
            output = Path(current_app.instance_path) / 'backups' / f'libsys-{timestamp}.db'
        try:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.touch(exist_ok=False)
        except OSError as exc:
            raise click.ClickException(f'Не удалось создать файл резервной копии: {exc}') from exc
        try:
            with closing(db.engine.raw_connection()) as source, closing(sqlite3.connect(output)) as destination:
                source.driver_connection.backup(destination)
        except (sqlite3.Error, OSError) as exc:
            output.unlink(missing_ok=True)
            raise click.ClickException(f'Не удалось сохранить резервную копию: {exc}') from exc
        click.echo(f'Резервная копия сохранена: {output.resolve()}')
