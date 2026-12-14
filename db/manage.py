import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from alembic import command
from alembic.config import Config
from sqlalchemy import URL, create_engine


ROOT = Path(__file__).resolve().parent


def read_database(database):
    return sqlite3.connect(Path(database).resolve().as_uri() + '?mode=ro', uri=True, timeout=30)


def describe(connection):
    definitions = connection.execute(
        "SELECT sql FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%' AND sql IS NOT NULL "
        'ORDER BY CASE type WHEN \'table\' THEN 0 ELSE 1 END, name'
    ).fetchall()
    return ''.join(sql.rstrip().rstrip(';') + ';\n' for sql, in definitions)


def schema_status(database):
    with closing(read_database(database)) as connection:
        revision = None
        if connection.execute("SELECT 1 FROM sqlite_schema WHERE name='alembic_version'").fetchone():
            revision, = connection.execute('SELECT version_num FROM alembic_version').fetchone()
        return {'revision': revision, 'sha256': schema_hash(describe(connection))}


def schema_hash(definitions):
    return hashlib.sha256(definitions.encode('utf-8')).hexdigest()


def database_backup(database, destination):
    destination = Path(destination)
    destination.touch(mode=0o600, exist_ok=False)
    try:
        with closing(read_database(database)) as source, closing(sqlite3.connect(destination)) as target:
            source.backup(target)
            if target.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                raise RuntimeError('SQLite backup integrity check failed')
            books = target.execute('SELECT count(*) FROM book').fetchone()[0]
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    with destination.open('rb') as saved:
        digest = hashlib.file_digest(saved,'sha256').hexdigest()
    return {'backup':str(destination),'bytes':destination.stat().st_size,'books':books,'integrity':'ok',
            'sha256':digest}


def apply_upgrade(database, expected=None, before=None):
    if not Path(database).is_file():
        raise FileNotFoundError(database)
    config = Config()
    config.set_main_option('script_location', str(ROOT))
    engine = create_engine(URL.create('sqlite', database=str(database)),connect_args={'timeout':30})
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql('PRAGMA foreign_keys=ON')
            connection.exec_driver_sql('BEGIN IMMEDIATE')
            raw = connection.connection.driver_connection
            if before and schema_hash(describe(raw)) != before:
                raise RuntimeError('Database schema changed after preflight')
            config.attributes['connection'] = connection
            command.upgrade(config, 'head')
            if raw.execute('PRAGMA foreign_key_check').fetchone() is not None:
                raise RuntimeError('Foreign key check failed')
            if expected and schema_hash(describe(raw)) != expected:
                raise RuntimeError('Resulting schema does not match the reference')
            connection.commit()
    finally:
        engine.dispose()


def checked_upgrade(database, reference):
    before = schema_status(database)
    expected = schema_hash((ROOT/'schema.sql').read_text(encoding='utf-8'))
    print(f'BEFORE   {before["revision"]} {before["sha256"]}',flush=True)
    print(f'REFERENCE {reference}',flush=True)
    if expected != reference:
        raise RuntimeError('Reference environment schema differs from the release schema')
    with TemporaryDirectory() as temporary:
        trial = Path(temporary)/'trial.db'
        database_backup(database, trial)
        apply_upgrade(trial, reference)
    print('Preflight on verified SQLite copy: OK',flush=True)
    apply_upgrade(database, reference, before['sha256'])
    after = schema_status(database)
    print(f'AFTER    {after["revision"]} {after["sha256"]}',flush=True)
    print('Schema comparison: IDENTICAL',flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--database', default='/app/instance/libsys.db')
    commands = parser.add_subparsers(dest='operation',required=True)
    commands.add_parser('status')
    commands.add_parser('dump')
    commands.add_parser('upgrade')
    checked = commands.add_parser('checked-upgrade')
    checked.add_argument('reference')
    backup = commands.add_parser('backup')
    backup.add_argument('destination')
    args = parser.parse_args()
    if args.operation == 'dump':
        with closing(read_database(args.database)) as connection:
            print(describe(connection),end='')
    elif args.operation == 'status':
        print(json.dumps(schema_status(args.database)))
    elif args.operation == 'backup':
        print(json.dumps(database_backup(args.database,args.destination)))
    elif args.operation == 'upgrade':
        print('Before manual upgrade:',json.dumps(schema_status(args.database)))
        apply_upgrade(args.database)
        print('After manual upgrade:',json.dumps(schema_status(args.database)))
    else:
        checked_upgrade(args.database,args.reference)


if __name__ == '__main__':
    main()
