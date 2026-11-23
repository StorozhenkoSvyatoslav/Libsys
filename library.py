from functools import wraps

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import selectinload

from forms import BranchForm, FacultyForm, HoldingForm, MAX_INTEGER
from models import Book, Branch, Faculty, Holding, Role, User, db, holding_faculty


library = Blueprint('library', __name__, url_prefix='/library')
EDIT_ROLES = {Role.ADMIN, Role.LIBRARIAN, Role.MODERATOR}
REPORT_ROLES = EDIT_ROLES | {Role.FACULTY}


def library_permissions():
    role = current_user.role if current_user.is_authenticated else None
    return {
        'can_manage_library': role in EDIT_ROLES,
        'can_run_reports': role in REPORT_ROLES,
    }


def require_roles(roles):
    def decorate(view):
        @wraps(view)
        @login_required
        def check_access(*args, **kwargs):
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)
        return check_access
    return decorate


class LibraryError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def find_record(model, identifier, label):
    try:
        record_id = int(identifier)
    except (TypeError, ValueError):
        raise LibraryError(f'Выберите {label} из списка.') from None
    record = db.session.get(model, record_id) if 0 < record_id <= MAX_INTEGER else None
    if record is None:
        raise LibraryError(f'Не удалось найти {label}.', 404)
    return record


def commit_changes(conflict):
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise LibraryError(conflict, 409) from None
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception('Ошибка сохранения данных библиотеки')
        raise LibraryError('Не удалось сохранить изменения. Повторите попытку.', 500) from None


def books_query(author='', publisher='', year=None, branch_id=None, search=''):
    query = select(Book).join(Book.author).options(selectinload(Book.author), selectinload(Book.cover))
    authors = func.coalesce(Book.authors, User.username)
    if author:
        query = query.where(func.casefold(authors).contains(author.casefold(), autoescape=True))
    if publisher:
        query = query.where(func.casefold(Book.publisher).contains(publisher.casefold(), autoescape=True))
    if year is not None:
        query = query.where(Book.year == year)
    if branch_id is not None:
        query = query.where(Book.holdings.any(Holding.branch_id == branch_id))
    if search:
        term = search.casefold()
        query = query.where(db.or_(*(
            func.casefold(column).contains(term, autoescape=True)
            for column in (Book.title, authors, Book.description)
        )))
    return query


def inventory_report(book_id, branch_id=None):
    book = find_record(Book, book_id, 'книгу')
    branch = find_record(Branch, branch_id, 'филиал') if branch_id is not None else None
    holdings = select(Holding.id).where(Holding.book_id == book.id)
    totals = select(func.coalesce(func.sum(Holding.copies), 0)).where(Holding.book_id == book.id)
    total_copies = db.session.scalar(totals)
    if branch is not None:
        holdings = holdings.where(Holding.branch_id == branch.id)
        totals = totals.where(Holding.branch_id == branch.id)
    faculties = db.session.scalars(
        select(Faculty.name)
        .join(holding_faculty)
        .where(holding_faculty.c.holding_id.in_(holdings))
        .distinct()
        .order_by(func.casefold(Faculty.name))
    ).all()
    return {
        'book': book,
        'branch': branch,
        'copies': db.session.scalar(totals) if branch is not None else total_copies,
        'total_copies': total_copies,
        'faculties': faculties,
    }


def named_records(model):
    return db.session.scalars(select(model).order_by(model.name_key)).all()


@library.get('/branches')
@login_required
def branches():
    return render_template('library/branches.html', branches=named_records(Branch))


@library.route('/branches/new', methods=['GET', 'POST'])
@library.route('/branches/<int:branch_id>/edit', methods=['GET', 'POST'])
@require_roles(EDIT_ROLES)
def branch_form(branch_id=None):
    branch = find_record(Branch, branch_id, 'филиал') if branch_id is not None else Branch()
    form = BranchForm(obj=branch)
    if form.validate_on_submit():
        branch.name = form.name.data
        branch.name_key = branch.name.casefold()
        branch.address = form.address.data or None
        branch.contacts = form.contacts.data or None
        db.session.add(branch)
        commit_changes('Филиал с таким названием уже существует.')
        flash('Сведения о филиале сохранены.', 'success')
        return redirect(url_for('library.branches'))
    title = 'Редактирование филиала' if branch_id is not None else 'Добавление филиала'
    status = 400 if request.method == 'POST' else 200
    return render_template('library/form.html', title=title, form=form, back=url_for('library.branches')), status


@library.post('/branches/<int:branch_id>/delete')
@require_roles(EDIT_ROLES)
def delete_branch(branch_id):
    branch = find_record(Branch, branch_id, 'филиал')
    if db.session.scalar(select(Holding.id).where(Holding.branch_id == branch.id).limit(1)) is not None:
        raise LibraryError('В филиале числятся книги. Сначала перенесите или удалите их размещения.', 409)
    db.session.delete(branch)
    commit_changes('Филиал нельзя удалить, пока в нём числятся книги.')
    flash('Филиал удалён.', 'success')
    return redirect(url_for('library.branches'))


@library.get('/faculties')
@login_required
def faculties():
    return render_template('library/faculties.html', faculties=named_records(Faculty))


@library.route('/faculties/new', methods=['GET', 'POST'])
@library.route('/faculties/<int:faculty_id>/edit', methods=['GET', 'POST'])
@require_roles(EDIT_ROLES)
def faculty_form(faculty_id=None):
    faculty = find_record(Faculty, faculty_id, 'факультет') if faculty_id is not None else Faculty()
    form = FacultyForm(obj=faculty)
    if form.validate_on_submit():
        faculty.name = form.name.data
        faculty.name_key = faculty.name.casefold()
        db.session.add(faculty)
        commit_changes('Факультет с таким названием уже существует.')
        flash('Сведения о факультете сохранены.', 'success')
        return redirect(url_for('library.faculties'))
    title = 'Редактирование факультета' if faculty_id is not None else 'Добавление факультета'
    status = 400 if request.method == 'POST' else 200
    return render_template('library/form.html', title=title, form=form, back=url_for('library.faculties')), status


@library.get('/books/<int:book_id>/holdings')
@require_roles(REPORT_ROLES)
def holdings(book_id):
    book = find_record(Book, book_id, 'книгу')
    records = db.session.scalars(
        select(Holding).join(Holding.branch).where(Holding.book_id == book.id)
        .options(selectinload(Holding.faculties), selectinload(Holding.branch))
        .order_by(Branch.name_key)
    ).all()
    return render_template('library/holdings.html', book=book, holdings=records)


def get_holding(book, holding_id):
    holding = find_record(Holding, holding_id, 'размещение')
    if holding.book_id != book.id:
        raise LibraryError('Для этой книги размещение не найдено.', 404)
    return holding


@library.route('/books/<int:book_id>/holdings/new', methods=['GET', 'POST'])
@library.route('/books/<int:book_id>/holdings/<int:holding_id>/edit', methods=['GET', 'POST'])
@require_roles(EDIT_ROLES)
def holding_form(book_id, holding_id=None):
    book = find_record(Book, book_id, 'книгу')
    holding = get_holding(book, holding_id) if holding_id is not None else None
    form = HoldingForm(obj=holding, faculty_ids=[faculty.id for faculty in holding.faculties] if holding else [])
    branches = named_records(Branch)
    faculties = named_records(Faculty)
    form.branch_id.choices = [(0, 'Выберите филиал')] + [(branch.id, branch.name) for branch in branches]
    form.faculty_ids.choices = [(faculty.id, faculty.name) for faculty in faculties]
    if form.validate_on_submit():
        if holding is None:
            holding = Holding(book_id=book.id)
        holding.branch_id = form.branch_id.data
        holding.copies = form.copies.data
        holding.student_loans = form.student_loans.data
        selected = set(form.faculty_ids.data)
        holding.faculties = [faculty for faculty in faculties if faculty.id in selected]
        db.session.add(holding)
        commit_changes('Размещение не сохранено. Проверьте, что в выбранном филиале ещё нет записи об этой книге.')
        flash('Размещение сохранено.', 'success')
        return redirect(url_for('library.holdings', book_id=book.id))
    title = 'Редактирование размещения' if holding_id is not None else 'Добавление размещения'
    status = 400 if request.method == 'POST' else 200
    return render_template(
        'library/form.html', title=title, form=form, book=book,
        back=url_for('library.holdings', book_id=book.id), needs_branch=not branches,
    ), status


@library.post('/books/<int:book_id>/holdings/<int:holding_id>/delete')
@require_roles(EDIT_ROLES)
def delete_holding(book_id, holding_id):
    book = find_record(Book, book_id, 'книгу')
    db.session.delete(get_holding(book, holding_id))
    commit_changes('Размещение не удалось удалить. Обновите страницу и повторите попытку.')
    flash('Размещение удалено.', 'success')
    return redirect(url_for('library.holdings', book_id=book_id))


@library.get('/reports')
@require_roles(REPORT_ROLES)
def reports():
    book_id = request.args.get('book_id', '')
    branch_id = request.args.get('branch_id', '')
    result = error = None
    status = 200
    if 'book_id' in request.args or branch_id:
        try:
            result = inventory_report(book_id, branch_id or None)
        except LibraryError as exc:
            error, status = str(exc), exc.status
    books = db.session.scalars(select(Book).order_by(func.casefold(Book.title), Book.id)).all()
    return render_template(
        'library/reports.html', books=books, branches=named_records(Branch),
        book_id=book_id, branch_id=branch_id, result=result, error=error,
    ), status
