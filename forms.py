
from datetime import date
from decimal import Decimal

from flask_wtf.file import FileAllowed
from flask_wtf import FlaskForm
from wtforms import DecimalField, FileField, IntegerField, PasswordField, SelectField, SelectMultipleField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Email, EqualTo, InputRequired, Length, NumberRange, Optional, ValidationError

MAX_INTEGER = 2_147_483_647
REQUIRED = 'Заполните это поле.'


def trim(value):
    return value.strip() if isinstance(value, str) else value


def required_text(maximum):
    return [DataRequired(message=REQUIRED), Length(max=maximum, message='Не более %(max)d символов.')]


def integer_range(minimum=0, maximum=MAX_INTEGER):
    return NumberRange(min=minimum, max=maximum, message='Введите целое число от %(min)d до %(max)d.')


class RussianForm(FlaskForm):
    class Meta:
        locales = ['ru']


class LoginForm(RussianForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Пароль', validators=[DataRequired()])
    submit = StringField('Войти')  # placeholder

class RegisterForm(RussianForm):
    username = StringField('Имя пользователя', validators=[DataRequired(), Length(min=3, max=80)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Пароль', validators=[DataRequired(), Length(min=6)])
    password_confirm = PasswordField('Подтвердите пароль', validators=[DataRequired(), EqualTo('password')])
    submit = StringField('Зарегистрироваться')

# class BookForm(FlaskForm):
#     title = StringField('Название книги', validators=[DataRequired()])
#     description = TextAreaField('Описание', validators=[DataRequired()])
#     category_id = SelectField('Категория', coerce=int)
#     cover = FileField('Обложка', validators=[FileAllowed(['jpg', 'png'])])
#     book_file = FileField('Файл книги', validators=[FileAllowed(['pdf', 'epub', 'fb2'])])
#     audio_file = FileField('Аудиокнига (опционально)', validators=[Optional(), FileAllowed(['mp3'])])
#     submit = StringField('Опубликовать')

class BookForm(RussianForm):
    book_id = IntegerField('Идентификатор книги (необязательно)', validators=[Optional(), integer_range(1, MAX_INTEGER - 1)])
    title = StringField('Название', validators=required_text(200), filters=[trim])
    authors = StringField('ФИО авторов', validators=required_text(300), filters=[trim])
    description = TextAreaField('Описание (Markdown)', validators=[Optional()])
    year = IntegerField('Год издания', validators=[InputRequired(message=REQUIRED)])
    publisher = StringField('Издательство', validators=required_text(150), filters=[trim])
    pages = IntegerField('Количество страниц', validators=[InputRequired(message=REQUIRED), integer_range(1)])
    illustrations = IntegerField('Количество иллюстраций', default=0, validators=[InputRequired(message=REQUIRED), integer_range()])
    price = DecimalField('Стоимость, ₽', places=2, default=Decimal('0.00'), validators=[InputRequired(message=REQUIRED)])
    genres = SelectMultipleField('Жанры', coerce=int, validators=[Optional()])

    cover = FileField('Обложка', validators=[
        FileAllowed(['jpg', 'jpeg', 'png', 'webp'], 'Выберите изображение JPG, PNG или WebP.')
    ])
    book_file = FileField('Файл книги', validators=[FileAllowed(['pdf', 'epub', 'fb2'], 'Допустимы PDF, EPUB или FB2.')])
    audio_file = FileField('Аудиокнига', validators=[FileAllowed(['mp3'], 'Допустим MP3.')])

    def validate_year(self, field):
        integer_range(1, date.today().year)(self, field)

    def validate_price(self, field):
        if field.data is None or not field.data.is_finite() or not 0 <= field.data <= Decimal('9999999999.99'):
            raise ValidationError('Введите стоимость от 0 до 9 999 999 999,99.')
        if field.data != field.data.quantize(Decimal('0.01')):
            raise ValidationError('Укажите стоимость с точностью до двух знаков после запятой.')


class BranchForm(RussianForm):
    name = StringField('Название филиала', validators=required_text(150), filters=[trim])
    address = StringField('Адрес', validators=[Optional(), Length(max=250)], filters=[trim])
    contacts = StringField('Контакты', validators=[Optional(), Length(max=250)], filters=[trim])


class FacultyForm(RussianForm):
    name = StringField('Название факультета', validators=required_text(150), filters=[trim])


class HoldingForm(RussianForm):
    branch_id = SelectField('Филиал', coerce=int, validators=[
        InputRequired(message='Выберите филиал.'),
        NumberRange(min=1, message='Выберите филиал.'),
    ])
    copies = IntegerField('Экземпляров в филиале', default=0, validators=[InputRequired(message=REQUIRED), integer_range()])
    student_loans = IntegerField('Количество выдач студентам', default=0, validators=[InputRequired(message=REQUIRED), integer_range()])
    faculty_ids = SelectMultipleField('Факультеты', coerce=int, validators=[Optional()])


class BookEditForm(FlaskForm):
    title = StringField('Название книги', validators=[DataRequired()])
    description = TextAreaField('Описание', validators=[DataRequired()])
    category_id = SelectField('Категория', coerce=int)

    cover = FileField('Новая обложка (jpg, png)', validators=[Optional(), FileAllowed(['jpg', 'png'])])
    book_file = FileField('Новый файл книги (pdf, epub, fb2)',
                          validators=[Optional(), FileAllowed(['pdf', 'epub', 'fb2'])])
    audio_file = FileField('Новый аудиофайл (mp3)', validators=[Optional(), FileAllowed(['mp3'])])

    submit = StringField('Сохранить изменения')

email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'

class ReviewForm(FlaskForm):
    rating = SelectField('Оценка',
                        choices=[(5, '5 ★ Отлично'),
                                 (4, '4 ★ Хорошо'),
                                 (3, '3 ★ Нормально'),
                                 (2, '2 ★ Плохо'),
                                 (1, '1 ★ Ужасно')],
                        coerce=int,
                        validators=[DataRequired()])
    text = TextAreaField('Ваш отзыв', validators=[DataRequired(), Length(min=5)])
    submit = StringField('Опубликовать')

class ProfileForm(FlaskForm):
    username = StringField('Имя пользователя', validators=[DataRequired()])
    email = StringField('Email', validators=[DataRequired(), Email()])
    avatar = FileField('Аватар', validators=[FileAllowed(['jpg', 'png'])])
    submit = StringField('Сохранить')


class SearchForm(FlaskForm):
    title = StringField('Название книги', validators=[Optional()])
    author = StringField('Автор', validators=[Optional()])
    genres = SelectMultipleField('Жанры', coerce=int)
    years = SelectMultipleField('Год издания', coerce=int)
    pages_from = IntegerField('Страниц от', validators=[Optional(), NumberRange(min=1)])
    pages_to = IntegerField('Страниц до', validators=[Optional(), NumberRange(min=1)])
    submit = SubmitField('Найти')
