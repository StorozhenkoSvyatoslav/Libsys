from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime
import enum

db = SQLAlchemy()

class Role(enum.Enum):
    GUEST = "guest"
    USER = "user"
    AUTHOR = "author"
    ADMIN = "admin"
    MODERATOR = "moderator"
    LIBRARIAN = "librarian"
    FACULTY = "faculty"

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.Enum(Role), default=Role.USER)
    is_verified = db.Column(db.Boolean, default=False)
    avatar_path = db.Column(db.String(256))

    # Связи
    books = db.relationship('Book', backref='author', lazy=True)
    # reviews и favorites убраны отсюда, чтобы не было конфликта


book_genre = db.Table('book_genre',
    db.Column('book_id', db.Integer, db.ForeignKey('book.id'), primary_key=True),
    db.Column('genre_id', db.Integer, db.ForeignKey('category.id'), primary_key=True)
)


class Book(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    year = db.Column(db.Integer, nullable=False)
    publisher = db.Column(db.String(150))
    pages = db.Column(db.Integer, nullable=False)
    authors = db.Column(db.String(300))
    illustrations = db.Column(db.Integer, db.CheckConstraint('illustrations >= 0'), nullable=False, server_default='0')
    price = db.Column(db.Numeric(12, 2), db.CheckConstraint('price >= 0'), nullable=False, server_default='0.00')
    author_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    file_path = db.Column(db.String(255), nullable=True)
    audio_path = db.Column(db.String(255), nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    # Связи
    genres = db.relationship('Category', secondary=book_genre, backref=db.backref('books', lazy='dynamic'))
    holdings = db.relationship('Holding', back_populates='book', cascade='all, delete-orphan')

    __table_args__ = (
        db.CheckConstraint('year BETWEEN 1 AND 9999'),
        db.CheckConstraint('pages > 0'),
    )

    @property
    def display_authors(self):
        return self.authors or self.author.username
    # cover теперь через relationship
    # reviews = db.relationship('Review', backref='book', lazy=True, cascade="all, delete-orphan")

# book_genre = db.Table('book_genre',
#     db.Column('book_id', db.Integer, db.ForeignKey('book.id'), primary_key=True),
#     db.Column('genre_id', db.Integer, db.ForeignKey('category.id'), primary_key=True)
# )
#
# class Book(db.Model):
#     id = db.Column(db.Integer, primary_key=True)
#     title = db.Column(db.String(200), nullable=False)
#     description = db.Column(db.Text)
#     year = db.Column(db.Integer, nullable=False)
#     publisher = db.Column(db.String(150))
#     author_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
#     pages = db.Column(db.Integer, nullable=False)
#     cover_path = db.Column(db.String(255))
#     created_at = db.Column(db.DateTime, default=datetime.utcnow)
#
#     # Связь с жанрами (многие-ко-многим)
#     genres = db.relationship('Category', secondary=book_genre, backref=db.backref('books', lazy='dynamic'))
#
#     def __repr__(self):
#         return f'<Book {self.title}>'


class Cover(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(255), nullable=False)
    mime_type = db.Column(db.String(100), nullable=False)
    md5_hash = db.Column(db.String(32), unique=True, nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey('book.id'), unique=True, nullable=False)

    book = db.relationship('Book', backref=db.backref('cover', uselist=False, cascade='all, delete-orphan'))


class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey('category.id'))

class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey('book.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    text = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Правильные связи
    reviewer = db.relationship('User', backref=db.backref('reviews', lazy=True))
    book = db.relationship('Book', backref=db.backref('reviews', lazy=True, cascade="all, delete-orphan"))


class Favorite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey('book.id'), nullable=False)
    added_at = db.Column(db.DateTime, default=datetime.utcnow)

    book = db.relationship('Book', backref=db.backref('favorites', lazy=True, cascade='all, delete-orphan'))

    __table_args__ = (db.UniqueConstraint('user_id', 'book_id'),)


class VerificationRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    message = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(20), default='pending')  # pending, approved, rejected
    reviewed_by = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', foreign_keys=[user_id])
    reviewer = db.relationship('User', foreign_keys=[reviewed_by])


class Branch(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    name_key = db.Column(db.String(300), nullable=False, unique=True)
    address = db.Column(db.String(250))
    contacts = db.Column(db.String(250))


class Faculty(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    name_key = db.Column(db.String(300), nullable=False, unique=True)


holding_faculty = db.Table(
    'holding_faculty',
    db.Column('holding_id', db.ForeignKey('holding.id', ondelete='CASCADE'), primary_key=True),
    db.Column('faculty_id', db.ForeignKey('faculty.id'), primary_key=True),
)


class Holding(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.ForeignKey('book.id'), nullable=False)
    branch_id = db.Column(db.ForeignKey('branch.id'), nullable=False, index=True)
    copies = db.Column(db.Integer, db.CheckConstraint('copies >= 0'), nullable=False)
    student_loans = db.Column(db.Integer, db.CheckConstraint('student_loans >= 0'), nullable=False)

    book = db.relationship('Book', back_populates='holdings')
    branch = db.relationship('Branch')
    faculties = db.relationship('Faculty', secondary=holding_faculty, order_by=Faculty.name)

    __table_args__ = (db.UniqueConstraint('book_id', 'branch_id'),)
