import os

class Config:
    SECRET_KEY = os.environ.get('LIBSYS_SECRET_KEY') or os.environ.get('BOOKHUB_SECRET_KEY')
    SQLALCHEMY_DATABASE_URI = os.environ.get('LIBSYS_DATABASE') or os.environ.get('BOOKHUB_DATABASE')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    WTF_CSRF_ENABLED = True
    UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'uploads')
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB
