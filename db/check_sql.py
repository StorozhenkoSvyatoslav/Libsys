from pathlib import Path

from sqlglot import exp, parse


def main():
    files = sorted(Path('db').rglob('*.sql'))
    if not files:
        raise SystemExit('No SQLite schema files found')
    total = 0
    for path in files:
        statements = parse(path.read_text(encoding='utf-8'), read='sqlite')
        for statement in statements:
            if not isinstance(statement, exp.Create) or statement.kind not in {'TABLE','INDEX'} or statement.expression:
                raise SystemExit(f'SQL security policy failed: {path} permits only CREATE TABLE and CREATE INDEX definitions')
            if statement.find(exp.Select) or statement.find(exp.Insert) or statement.find(exp.Delete):
                raise SystemExit(f'SQL security policy failed: {path} contains a data operation inside DDL')
        print(f'PASS {path}: {len(statements)} SQLite schema statements')
        total += len(statements)
    print(f'SQLGlot SQLite security gate passed: {len(files)} files, {total} statements')


if __name__ == '__main__':
    main()
