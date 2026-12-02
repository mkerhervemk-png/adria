import sqlite3
import pytest
from secondary_backup import stage_secondary


def test_backup(tmp_path):
    src = tmp_path / 'src'; src.mkdir()
    with sqlite3.connect(src / 'adria_omega.db') as db:
        db.execute('create table memories (value text)')
        db.execute('insert into memories values (?)', ('synthetic memory',))
    (src / 'other.db').write_text('excluded')
    dst = tmp_path / 'backup'
    result = stage_secondary(src, dst)
    assert set(result['files']) == {'adria_omega.db'}
    with sqlite3.connect(dst / 'adria_omega.db') as db:
        assert db.execute('select * from memories').fetchall() == [('synthetic memory',)]
    assert not (dst / 'other.db').exists()
    with pytest.raises(FileExistsError): stage_secondary(src, dst)


def test_missing(tmp_path):
    assert stage_secondary(tmp_path, tmp_path / 'backup')['missing'] == ['adria_omega.db']


def test_symlink(tmp_path):
    (tmp_path / 'adria_omega.db').symlink_to(tmp_path / 'missing')
    with pytest.raises(ValueError): stage_secondary(tmp_path, tmp_path / 'backup')
    assert not (tmp_path / 'backup').exists()


def test_corrupt(tmp_path):
    (tmp_path / 'adria_omega.db').write_text('invalid database')
    with pytest.raises(sqlite3.DatabaseError): stage_secondary(tmp_path, tmp_path / 'backup')
    assert not (tmp_path / 'backup').exists()
