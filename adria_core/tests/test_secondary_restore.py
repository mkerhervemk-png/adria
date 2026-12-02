import sqlite3
import pytest
from secondary_backup import stage_secondary
from secondary_restore import prepare, verify, digest


def bundle(tmp):
    src = tmp / 'source'; src.mkdir()
    with sqlite3.connect(src / 'adria_omega.db') as db:
        db.execute('create table memories (value text)')
        db.execute("insert into memories values ('synthetic')")
    backup = tmp / 'backup'; stage_secondary(src, backup)
    return backup, digest(backup / 'manifest.json')


def test_restore(tmp_path):
    b, h = bundle(tmp_path)
    dest = prepare(b, tmp_path / 'restore', h)
    assert verify(dest, h) == verify(b, h)
    with pytest.raises(FileExistsError): prepare(b, dest, h)


def test_tamper(tmp_path):
    b, h = bundle(tmp_path)
    (b / 'adria_omega.db').write_bytes(b'bad')
    with pytest.raises(ValueError): prepare(b, tmp_path / 'restore', h)
    assert not (tmp_path / 'restore').exists()


def test_wrong_manifest(tmp_path):
    b, h = bundle(tmp_path)
    with pytest.raises(ValueError): verify(b, '0'*64)


def test_extra_file(tmp_path):
    b, h = bundle(tmp_path)
    (b / 'extra').touch()
    with pytest.raises(ValueError): verify(b, h)
