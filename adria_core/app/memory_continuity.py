"""Offline, read-only continuity check for historical SQLite memory rows."""
import argparse
import hashlib
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path


def _connect(path):
    p = Path(path).resolve(strict=True)
    return sqlite3.connect(p.as_uri() + '?mode=ro', uri=True)


def _quote(name):
    return '"' + name.replace('"', '""') + '"'


def _fingerprints(db, table, columns):
    sql = 'SELECT ' + ','.join(map(_quote, columns)) + ' FROM ' + _quote(table)
    counts = Counter()
    for row in db.execute(sql):
        encoded = json.dumps([(type(v).__name__, v.hex() if isinstance(v, bytes) else v)
                              for v in row], ensure_ascii=True, separators=(',', ':'))
        counts[hashlib.sha256(encoded.encode()).digest()] += 1
    return counts


def compare(before, after, tables=('lignes',)):
    """Compare stable snapshots; additions allowed, changed historical rows flagged.

    Reports counts only. Schema additions are allowed; removed columns fail.
    No database or memory content is written or exported.
    """
    if not tables:
        raise ValueError('at least one table required')
    result = {}
    with closing(_connect(before)) as old, closing(_connect(after)) as new:
        for db in (old, new):
            db.execute('BEGIN')
            if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                raise ValueError('SQLite integrity check failed')
        for table in tables:
            if not isinstance(table, str) or not table:
                raise ValueError('invalid table')
            cols = [r[1] for r in old.execute('PRAGMA table_info(' + _quote(table) + ')')]
            current = {r[1] for r in new.execute('PRAGMA table_info(' + _quote(table) + ')')}
            if not cols or not set(cols) <= current:
                result[table] = {'status': 'schema_mismatch'}
                continue
            a, b = _fingerprints(old, table, cols), _fingerprints(new, table, cols)
            missing = sum((a-b).values())
            result[table] = {'status': 'changed' if missing else 'preserved',
                             'before': sum(a.values()), 'after': sum(b.values()),
                             'missing_or_changed': missing, 'added_or_changed': sum((b-a).values())}
    return {'preserved': all(r['status']=='preserved' for r in result.values()), 'tables': result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before'); parser.add_argument('after')
    parser.add_argument('--table', action='append')
    args = parser.parse_args()
    result = compare(args.before, args.after, args.table or ('lignes',))
    print(json.dumps(result, indent=2))
    return 0 if result['preserved'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
