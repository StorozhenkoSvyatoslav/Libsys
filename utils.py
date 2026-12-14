from werkzeug.utils import secure_filename
import hashlib
from pathlib import Path
from uuid import uuid4

from flask import current_app
from markdown_it import MarkdownIt


book_markdown = MarkdownIt('commonmark', {'html': False, 'breaks': True}).enable('table').disable('image')


def markdown_to_html(text):
    """Преобразование Markdown с отключённым HTML."""
    return book_markdown.render(text) if text else ''


def get_file_md5(file_stream):
    """Вычислить совместимый с базой идентификатор для поиска дубликатов обложек."""
    hash_md5 = hashlib.md5(usedforsecurity=False)
    for chunk in iter(lambda: file_stream.read(4096), b""):
        hash_md5.update(chunk)
    file_stream.seek(0)  # Возвращаем указатель в начало
    return hash_md5.hexdigest()


def save_file(file, folder='covers'):
    """Сохранение загруженного файла под уникальным именем."""
    if not file or not file.filename:
        return None

    extension = file.filename.rsplit('.', 1)[-1].lower()
    filename = f'{uuid4().hex}.{secure_filename(extension)}'
    upload_path = Path(current_app.config['UPLOAD_FOLDER']) / folder
    upload_path.mkdir(parents=True, exist_ok=True)
    destination = upload_path / filename
    try:
        file.save(destination)
    except OSError:
        destination.unlink(missing_ok=True)
        raise
    return f'{folder}/{filename}'

def delete_file(path):
    if not path:
        return
    try:
        (Path(current_app.config['UPLOAD_FOLDER']) / path).unlink(missing_ok=True)
    except OSError:
        current_app.logger.exception('Не удалось удалить файл %s', path)
