from pathlib import Path

from flask import Flask, abort, render_template, request, redirect, url_for, flash, send_from_directory, jsonify
from flask_login import LoginManager, login_required, current_user
from flask_wtf.csrf import CSRFError, CSRFProtect
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import configure_mappers, joinedload

from config import Config
from models import db, User, Book, Branch, Category, Review, Favorite, VerificationRequest, Role, Cover
from utils import save_file, delete_file, markdown_to_html, get_file_md5
from auth import auth
from forms import SearchForm, ProfileForm, BookForm, MAX_INTEGER
from library import EDIT_ROLES, LibraryError, books_query, find_record, library, library_permissions, named_records, require_roles
from setup_db import configure_database, initialize_database, instance_secret, register_commands
from db.manage import schema_status

app = Flask(__name__)
app.config.from_object(Config)
if not app.config['SQLALCHEMY_DATABASE_URI']:
    legacy_database = Path(app.instance_path) / 'bookhub.db'
    filename = legacy_database.name if legacy_database.is_file() and not legacy_database.with_name('libsys.db').is_file() else 'libsys.db'
    app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{filename}'
if not app.secret_key:
    app.secret_key = instance_secret(app.instance_path)
csrf = CSRFProtect(app)
db.init_app(app)
configure_mappers()
configure_database(app)
register_commands(app)
login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.login_message = 'Войдите, чтобы открыть этот раздел.'
login_manager.init_app(app)

app.register_blueprint(auth, url_prefix='/auth')
app.register_blueprint(library)
app.context_processor(library_permissions)


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


@app.errorhandler(LibraryError)
def handle_library_error(error):
    db.session.rollback()
    return render_template('error.html', message=str(error)), error.status


@app.errorhandler(403)
def forbidden(_error):
    return render_template('error.html', message='У вашей роли нет доступа к этой операции.'), 403


@app.errorhandler(404)
def not_found(_error):
    return render_template('error.html', message='Страница или запись не найдена.'), 404


@app.errorhandler(CSRFError)
def invalid_form(_error):
    return render_template('error.html', message='Срок действия формы истёк. Обновите страницу и отправьте её снова.'), 400


@app.route('/')
def index():
    form = SearchForm()

    # Заполняем динамические списки
    form.genres.choices = [(g.id, g.name) for g in Category.query.order_by(Category.name).all()]

    years_query = db.session.query(Book.year).distinct().order_by(Book.year.desc())
    form.years.choices = [(y[0], y[0]) for y in years_query.all() if y[0]]

    # Получаем параметры поиска из GET
    page = request.args.get('page', 1, type=int)
    per_page = 10

    query = Book.query.options(joinedload(Book.genres), joinedload(Book.author), joinedload(Book.cover))

    # === ФИЛЬТРАЦИЯ (Вариант 3) ===
    title = request.args.get('title', '').strip()
    author = request.args.get('author', '').strip()
    selected_genres = request.args.getlist('genres', type=int)
    selected_years = request.args.getlist('years', type=int)
    pages_from = request.args.get('pages_from', type=int)
    pages_to = request.args.get('pages_to', type=int)

    if title:
        query = query.filter(func.casefold(Book.title).contains(title.casefold(), autoescape=True))
    if author:
        query = query.join(Book.author).filter(
            func.casefold(func.coalesce(Book.authors, User.username)).contains(author.casefold(), autoescape=True)
        )
    if selected_genres:
        query = query.filter(Book.genres.any(Category.id.in_(selected_genres)))
    if selected_years:
        query = query.filter(Book.year.in_(selected_years))
    if pages_from is not None:
        query = query.filter(Book.pages >= pages_from)
    if pages_to is not None:
        query = query.filter(Book.pages <= pages_to)

    # Пагинация
    pagination = query.order_by(Book.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    books = pagination.items

    # Для сохранения фильтров при переходе по страницам
    current_filters = {key: values for key, values in request.args.lists() if key != 'page'}

    return render_template('index.html',
                           books=books,
                           form=form,
                           pagination=pagination,
                           current_filters=current_filters)




@app.route('/catalog')
def catalog():
    filters = {key: request.args.get(key, '').strip() for key in ('q', 'author', 'publisher', 'year', 'branch_id')}
    branch = None
    if filters['branch_id']:
        if not current_user.is_authenticated:
            return login_manager.unauthorized()
        branch = find_record(Branch, filters['branch_id'], 'филиал')
    year = None
    if filters['year']:
        year = request.args.get('year', type=int)
        if year is None or not 1 <= year <= 9999:
            raise LibraryError('Введите корректный год издания.')
    query = books_query(
        author=filters['author'],
        publisher=filters['publisher'],
        year=year,
        branch_id=branch.id if branch else None,
        search=filters['q'],
    )
    pagination = db.paginate(query.order_by(Book.created_at.desc(), Book.id.desc()), per_page=20, error_out=False)
    return render_template(
        'catalog.html', books=pagination.items, pagination=pagination, filters=filters,
        branches=named_records(Branch) if current_user.is_authenticated else [],
    )


@app.get('/api/library-notices')
def library_notices():
    notices = db.session.execute(db.text('SELECT id, title FROM library_notice ORDER BY id')).mappings()
    return jsonify([dict(notice) for notice in notices])


@app.get('/health/schema')
def installed_schema():
    return jsonify(schema_status(db.engine.url.database))


@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


@app.route('/author/<int:user_id>')
def author_books(user_id):

    author = User.query.get_or_404(user_id)

    books = Book.query.filter_by(
        author_id=user_id
    ).order_by(
        Book.created_at.desc()
    ).all()

    return render_template(
        'author_books.html',
        author=author,
        books=books
    )


# @app.route('/book/<int:book_id>')
# def book_detail(book_id):
#     book = Book.query.get_or_404(book_id)
#
#     # Отзывы с свежей подгрузкой
#     reviews = Review.query.filter_by(book_id=book_id) \
#         .order_by(Review.created_at.desc()).all()
#
#     is_favorite = False
#     if current_user.is_authenticated:
#         is_favorite = Favorite.query.filter_by(user_id=current_user.id, book_id=book_id).first() is not None
#
#     file_url = url_for('uploaded_file', filename=book.file_path) if book.file_path else None
#     file_ext = book.file_path.rsplit('.', 1)[-1].lower() if book.file_path else None
#     audio_url = url_for('uploaded_file', filename=book.audio_path) if book.audio_path else None
#
#     return render_template('book.html',
#                            book=book,
#                            reviews=reviews,
#                            is_favorite=is_favorite,
#                            file_url=file_url,
#                            file_ext=file_ext,
#                            audio_url=audio_url)


@app.route('/book/<int:book_id>')
def book_detail(book_id):
    book = Book.query.options(joinedload(Book.cover), joinedload(Book.genres), joinedload(Book.reviews)).get_or_404(book_id)

    reviews = Review.query.filter_by(book_id=book_id).order_by(Review.created_at.desc()).all()

    is_favorite = False
    if current_user.is_authenticated:
        is_favorite = Favorite.query.filter_by(user_id=current_user.id, book_id=book_id).first() is not None

    # Markdown + санитайзер
    description_html = ""
    if book.description:
        description_html = markdown_to_html(book.description)  # из utils.py

    file_url = url_for('uploaded_file', filename=book.file_path) if book.file_path else None
    audio_url = url_for('uploaded_file', filename=book.audio_path) if book.audio_path else None

    cover_url = None
    if book.cover:
        cover_url = url_for('uploaded_file', filename=book.cover.filename)

    return render_template('book.html',
                           book=book,
                           reviews=reviews,
                           is_favorite=is_favorite,
                           file_url=file_url,
                           file_ext=book.file_path.rsplit('.', 1)[-1].lower() if book.file_path else '',
                           audio_url=audio_url,
                           cover_url=cover_url,
                           can_edit_book=can_edit(book),
                           description_html=description_html)


# Редактирование книги (для автора и админа)
# @app.route('/book/<int:book_id>/edit', methods=['GET', 'POST'])
# @login_required
# def edit_book(book_id):
#     book = Book.query.get_or_404(book_id)
#
#     # Проверка прав
#     if current_user.role.name != 'ADMIN' and book.author_id != current_user.id:
#         flash('У вас нет прав на редактирование этой книги', 'danger')
#         return redirect(url_for('profile'))
#
#     if request.method == 'POST':
#         # Обновление данных
#         book.title = request.form.get('title', book.title)
#         book.description = request.form.get('description', book.description)
#         book.category_id = request.form.get('category_id', type=int) or book.category_id
#
#         # Обложка
#         if 'cover' in request.files and request.files['cover'].filename:
#             if book.cover_path:
#                 delete_file(book.cover_path)
#             book.cover_path = save_file(request.files['cover'], 'covers')
#
#         # Файл книги
#         if 'book_file' in request.files and request.files['book_file'].filename:
#             if book.file_path:
#                 delete_file(book.file_path)
#             book.file_path = save_file(request.files['book_file'], 'books')
#
#         # Аудио
#         if 'audio' in request.files and request.files['audio'].filename:
#             if book.audio_path:
#                 delete_file(book.audio_path)
#             book.audio_path = save_file(request.files['audio'], 'audio')
#
#         db.session.commit()
#         flash('Книга успешно обновлена!', 'success')
#         return redirect(url_for('profile'))
#
#     categories = Category.query.all()
#     return render_template('edit_book.html', book=book, categories=categories)



@app.route('/book/add', methods=['GET', 'POST'])
@require_roles(EDIT_ROLES)
def add_book():
    return book_editor()


@app.route('/book/<int:book_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_book(book_id):
    book = find_record(Book, book_id, 'книгу')
    if not can_edit(book):
        abort(403)
    return book_editor(book)


def can_edit(book):
    return current_user.is_authenticated and (
        current_user.role in EDIT_ROLES
        or (current_user.role == Role.AUTHOR and current_user.id == book.author_id)
    )


def book_editor(book=None):
    creating = book is None
    form = BookForm(obj=book)
    form.genres.choices = [(genre.id, genre.name) for genre in Category.query.order_by(Category.name)]
    if book is not None and request.method == 'GET':
        form.genres.data = [genre.id for genre in book.genres]
    if form.validate_on_submit():
        try:
            book = save_book(form, book)
        except LibraryError as error:
            flash(str(error), 'danger')
            return render_template('book_form.html', form=form, book=book, creating=creating), error.status
        flash('Книга сохранена.', 'success')
        if 'manage_holdings' in request.form and current_user.role in EDIT_ROLES:
            return redirect(url_for('library.holdings', book_id=book.id))
        return redirect(url_for('book_detail', book_id=book.id))
    status = 400 if request.method == 'POST' else 200
    return render_template('book_form.html', form=form, book=book, creating=creating), status


def save_book(form, book):
    creating = book is None
    identifier = form.book_id.data if creating else None
    if identifier is not None and db.session.get(Book, identifier) is not None:
        raise LibraryError('Книга с таким идентификатором уже существует.', 409)
    if creating:
        book = Book(id=identifier, author_id=current_user.id)
    new_files = []
    replaced_files = []
    try:
        for field in ('title', 'authors', 'description', 'year', 'publisher', 'pages', 'illustrations', 'price'):
            setattr(book, field, form[field].data)
        book.genres = Category.query.filter(Category.id.in_(form.genres.data)).all()
        if form.cover.data:
            cover_hash = get_file_md5(form.cover.data)
            known_cover = Cover.query.filter_by(md5_hash=cover_hash).first()
            if known_cover is not None and known_cover is not book.cover:
                raise LibraryError('Такая обложка уже используется другой книгой.', 409)
            if known_cover is None:
                path = save_file(form.cover.data, 'covers')
                new_files.append(path)
                if book.cover is None:
                    book.cover = Cover()
                else:
                    replaced_files.append(book.cover.filename)
                book.cover.filename = path
                book.cover.mime_type = form.cover.data.content_type or 'application/octet-stream'
                book.cover.md5_hash = cover_hash
        for field, attribute, folder in (
            (form.book_file, 'file_path', 'books'),
            (form.audio_file, 'audio_path', 'audio'),
        ):
            if field.data:
                path = save_file(field.data, folder)
                new_files.append(path)
                replaced_files.append(getattr(book, attribute))
                setattr(book, attribute, path)
        db.session.add(book)
        db.session.commit()
    except (LibraryError, SQLAlchemyError, OSError) as error:
        db.session.rollback()
        for path in new_files:
            delete_file(path)
        if isinstance(error, LibraryError):
            raise
        if isinstance(error, IntegrityError):
            if identifier is not None and db.session.get(Book, identifier) is not None:
                raise LibraryError('Книга с таким идентификатором уже существует.', 409) from None
            raise LibraryError('Книгу не удалось сохранить из-за конфликта данных. Проверьте поля и обложку.', 409) from None
        app.logger.exception('Ошибка сохранения книги')
        raise LibraryError('Книгу не удалось сохранить. Повторите попытку.', 500) from None
    for path in replaced_files:
        delete_file(path)
    return book


@app.route('/review/<int:review_id>/delete', methods=['POST'])
@login_required
def delete_review(review_id):
    review = Review.query.get_or_404(review_id)

    if review.user_id != current_user.id and not current_user.is_admin:
        flash('Вы не можете удалить этот отзыв.', 'danger')
        return redirect(url_for('book_detail', book_id=review.book_id))

    book_id = review.book_id

    db.session.delete(review)
    db.session.commit()

    reviews = Review.query.filter_by(book_id=book_id).all()
    book = Book.query.get(book_id)

    if reviews:
        book.rating = round(
            sum(r.rating for r in reviews) / len(reviews),
            1
        )
    else:
        book.rating = 0

    db.session.commit()

    flash('Отзыв удалён.', 'success')
    return redirect(url_for('book_detail', book_id=book_id))


@app.route('/review/<int:review_id>/edit', methods=['POST'])
@login_required
def edit_review(review_id):
    review = Review.query.get_or_404(review_id)

    if review.user_id != current_user.id and not current_user.is_admin:
        flash('Вы не можете редактировать этот отзыв.', 'danger')
        return redirect(url_for('book_detail', book_id=review.book_id))

    review.rating = int(request.form['rating'])
    review.text = request.form['text']

    db.session.commit()

    reviews = Review.query.filter_by(
        book_id=review.book_id
    ).all()

    book = Book.query.get(review.book_id)

    book.rating = round(
        sum(r.rating for r in reviews) / len(reviews),
        1
    )

    db.session.commit()

    flash('Отзыв обновлён.', 'success')

    return redirect(
        url_for(
            'book_detail',
            book_id=review.book_id
        )
    )


@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    # Заявка на автора
    if request.method == 'POST' and 'become_author' in request.form:
        message = request.form.get('message', '')
        existing = VerificationRequest.query.filter_by(user_id=current_user.id, status='pending').first()
        if not existing:
            req = VerificationRequest(user_id=current_user.id, message=message)
            db.session.add(req)
            db.session.commit()
            flash('Заявка отправлена!', 'success')
        else:
            flash('У вас уже есть активная заявка.', 'warning')
        return redirect(url_for('profile'))

    # Книги текущего пользователя (для автора)
    user_books = Book.query.filter_by(author_id=current_user.id).order_by(Book.created_at.desc()).all()

    # Избранное
    favorites = Favorite.query.filter_by(user_id=current_user.id).all()
    favorite_books = [f.book for f in favorites]

    # Для Админа — все книги
    admin_requests = []
    all_books = []
    if current_user.role.name == 'ADMIN':
        admin_requests = VerificationRequest.query.filter_by(status='pending').all()
        all_books = Book.query.order_by(Book.created_at.desc()).all()
    pending_request = VerificationRequest.query.filter_by(
        user_id=current_user.id,
        status='pending'
    ).first()
    return render_template('profile.html',
                         user=current_user,
                         user_books=user_books,
                         favorites=favorites,
                         admin_requests=admin_requests,
                         all_books=all_books,
                           pending_request=pending_request)


@app.route('/admin/request/<int:request_id>/approve', methods=['POST'])
@login_required
def approve_author(request_id):

    if current_user.role != Role.ADMIN:
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('profile'))

    request_obj = VerificationRequest.query.get_or_404(request_id)

    if request_obj.status != 'pending':
        flash('Заявка уже обработана.', 'warning')
        return redirect(url_for('profile'))

    user = request_obj.user

    user.role = Role.AUTHOR

    request_obj.status = 'approved'
    request_obj.reviewed_by = current_user.id

    db.session.commit()

    flash(
        f'Пользователь {user.username} получил статус автора.',
        'success'
    )

    return redirect(url_for('profile'))


@app.route('/admin/request/<int:request_id>/reject', methods=['POST'])
@login_required
def reject_author(request_id):

    if current_user.role != Role.ADMIN:
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('profile'))

    request_obj = VerificationRequest.query.get_or_404(request_id)

    if request_obj.status != 'pending':
        flash('Заявка уже обработана.', 'warning')
        return redirect(url_for('profile'))

    request_obj.status = 'rejected'
    request_obj.reviewed_by = current_user.id

    db.session.commit()

    flash(
        f'Заявка пользователя {request_obj.user.username} отклонена.',
        'info'
    )

    return redirect(url_for('profile'))


@app.route('/admin/book/<int:book_id>/edit', methods=['GET', 'POST'])
@require_roles({Role.ADMIN})
def admin_edit_book(book_id):
    return edit_book(book_id)


@app.post('/book/<int:book_id>/delete')
@require_roles({Role.ADMIN})
def delete_book(book_id):
    book = find_record(Book, book_id, 'книгу')
    title = book.title
    paths = [book.file_path, book.audio_path, book.cover.filename if book.cover else None]
    try:
        db.session.delete(book)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception('Ошибка удаления книги')
        raise LibraryError('Не удалось удалить книгу. Повторите попытку.', 500) from None
    for path in paths:
        delete_file(path)
    flash(f'Книга «{title}» удалена.', 'success')
    return redirect(url_for('index'))


@app.route('/profile/edit', methods=['GET', 'POST'])
@login_required
def edit_profile():
    form = ProfileForm(obj=current_user)

    if form.validate_on_submit():

        if form.avatar.data:
            pass
            # current_user.avatar_path = save_image(form.avatar.data, 'avatars')

        current_user.username = form.username.data
        current_user.email = form.email.data

        db.session.commit()

        flash('Профиль обновлён', 'success')
        return redirect(url_for('profile'))

    return render_template('edit_profile.html', form=form)


# @app.route('/favorite/<int:book_id>', methods=['POST'])
# @login_required
# def toggle_favorite(book_id):
#     fav = Favorite.query.filter_by(user_id=current_user.id, book_id=book_id).first()
#     if fav:
#         db.session.delete(fav)
#         flash('Удалено из избранного')
#     else:
#         fav = Favorite(user_id=current_user.id, book_id=book_id)
#         db.session.add(fav)
#         flash('Добавлено в избранное')
#     db.session.commit()
#     return redirect(url_for('book_detail', book_id=book_id))


@app.route('/favorite/<int:book_id>', methods=['POST'])
@login_required
def add_to_favorites(book_id):
    favorite = Favorite.query.filter_by(user_id=current_user.id, book_id=book_id).first()

    if favorite:
        db.session.delete(favorite)
        flash('Удалено из избранного', 'info')
    else:
        favorite = Favorite(user_id=current_user.id, book_id=book_id)
        db.session.add(favorite)
        flash('Добавлено в избранное ❤️', 'success')

    db.session.commit()
    return redirect(url_for('book_detail', book_id=book_id))


@app.route('/book/<int:book_id>/review', methods=['POST'])
@login_required
def add_review(book_id):
    book = Book.query.get_or_404(book_id)

    text = request.form.get('text', '').strip()
    rating = request.form.get('rating', type=int)

    print(f"DEBUG: text='{text}', rating={rating}")

    if not text or len(text) < 5:
        flash('Отзыв должен содержать минимум 5 символов', 'danger')
        return redirect(url_for('book_detail', book_id=book_id))

    if not rating or rating < 1 or rating > 5:
        flash('Пожалуйста, поставьте оценку от 1 до 5 звёзд', 'danger')
        return redirect(url_for('book_detail', book_id=book_id))

    # Проверка на дубликат
    existing = Review.query.filter_by(user_id=current_user.id, book_id=book_id).first()
    if existing:
        flash('Вы уже оставляли отзыв на эту книгу', 'warning')
        return redirect(url_for('book_detail', book_id=book_id))

    try:
        review = Review(
            text=text,
            rating=rating,
            user_id=current_user.id,
            book_id=book_id
        )
        db.session.add(review)
        db.session.commit()

        flash('✅ Отзыв успешно опубликован!', 'success')
    except Exception as e:
        db.session.rollback()
        print(f"ERROR saving review: {e}")
        flash('Ошибка при сохранении отзыва', 'danger')

    return redirect(url_for('book_detail', book_id=book_id))


# Админ панель
@app.route('/admin')
@login_required
def admin_panel():
    if current_user.role != Role.ADMIN:
        return redirect(url_for('index'))
    users = User.query.all()
    verification_requests = VerificationRequest.query.filter_by(status='pending').all()
    return render_template('admin.html', users=users, requests=verification_requests)


@app.route('/admin/verify/<int:req_id>/<string:status>')
@login_required
def verify_author(req_id, status):
    if current_user.role != Role.ADMIN:
        return redirect(url_for('index'))
    req = VerificationRequest.query.get_or_404(req_id)
    req.status = status
    if status == 'approved':
        user = User.query.get(req.user_id)
        user.role = Role.AUTHOR
        user.is_verified = True
    db.session.commit()
    flash('Статус изменён')
    return redirect(url_for('admin_panel'))


# # Статические файлы
# @app.route('/uploads/<path:filename>')
# def uploaded_file(filename):
#     return send_from_directory(Config.UPLOAD_FOLDER, filename)


# ==================== ЧТЕНИЕ КНИГИ ОНЛАЙН ====================
@app.route('/read/<int:book_id>')
@login_required
def read_book(book_id):
    book = Book.query.get_or_404(book_id)
    if not book.file_path:
        flash('Файл книги ещё не загружен', 'warning')
        return redirect(url_for('book_detail', book_id=book_id))

    file_url = url_for('uploaded_file', filename=book.file_path)
    file_ext = book.file_path.rsplit('.', 1)[1].lower() if '.' in book.file_path else ''

    return render_template('reader.html',
                           book=book,
                           file_url=file_url,
                           file_ext=file_ext)

if __name__ == '__main__':
    with app.app_context():
        initialize_database()
    app.run()
