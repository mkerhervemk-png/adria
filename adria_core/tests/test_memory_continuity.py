import sqlite3
import pytest
from memory_continuity import compare


def make(path, rows, extra=False):
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE lignes (id INTEGER, texte TEXT' + (', extra TEXT' if extra else '') + ')')
        db.executemany('INSERT INTO lignes(id,texte) VALUES (?,?)', rows)
    return path


def test_additions_and_schema(tmp_path):
    a=make(tmp_path/'a', [(1,'private')]); b=make(tmp_path/'b', [(1,'private'),(2,'new')], True)
    assert compare(a,b)['preserved']
    assert 'private' not in str(compare(a,b))


def test_changed(tmp_path):
    a=make(tmp_path/'a', [(1,'old')]); b=make(tmp_path/'b', [(1,'new')])
    assert compare(a,b)['tables']['lignes']['missing_or_changed']==1


def test_duplicates(tmp_path):
    a=make(tmp_path/'a', [(1,'x'),(1,'x')]); b=make(tmp_path/'b', [(1,'x')])
    assert not compare(a,b)['preserved']


def test_missing_table(tmp_path):
    a=make(tmp_path/'a', []); b=make(tmp_path/'b', [])
    assert not compare(a,b,('absent',))['preserved']


def test_missing_file(tmp_path):
    a=make(tmp_path/'a', [])
    with pytest.raises(FileNotFoundError): compare(a,tmp_path/'missing')
    assert not (tmp_path/'missing').exists()
