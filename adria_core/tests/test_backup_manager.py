import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import sqlite3
from contextlib import contextmanager
from types import SimpleNamespace
import pytest
from backup_manager import BackupManager

@pytest.fixture
def manager(tmp_path):
    db = sqlite3.connect(':memory:')
    db.execute('create table sample(x)')
    db.execute('insert into sample values (42)')
    db.commit()
    @contextmanager
    def lock():
        yield True
    media = tmp_path / 'media'
    for name in ('adria_memoire', 'frigate'):
        (media / name).mkdir(parents=True)
        (media / name / 'file').write_text(name)
    yield BackupManager(SimpleNamespace(db=db), SimpleNamespace(verrou=lock), media, tmp_path / 'backups')
    db.close()

def test_backup(manager):
    path = manager.create()
    assert manager.verify(path)
    assert not (path / 'frigate').exists()
    with sqlite3.connect(path / 'memory.db') as db:
        assert db.execute('select x from sample').fetchone() == (42,)

def test_tampering(manager):
    path = manager.create()
    (path / 'adria_memoire/file').write_text('changed')
    assert not manager.verify(path)

def test_symlink(manager):
    (manager.media / 'adria_memoire/link').symlink_to(manager.media / 'frigate')
    with pytest.raises(ValueError):
        manager.create()
    assert not list(manager.destination.iterdir())

def test_lock_failure(manager):
    @contextmanager
    def lock():
        yield False
    manager.registre.verrou = lock
    with pytest.raises(RuntimeError):
        manager.create()
    assert not list(manager.destination.iterdir())

def test_restore_staging(manager, tmp_path):
    from backup_manager import digest
    path = manager.create()
    target = tmp_path / 'restore'
    assert manager.prepare_restore(path, target, digest(path / 'manifest.json')) == target
    assert manager.verify(target)
    with pytest.raises(FileExistsError):
        manager.prepare_restore(path, target, digest(path / 'manifest.json'))
    assert manager.verify(target)

def test_restore_untrusted_manifest(manager, tmp_path):
    path = manager.create()
    target = tmp_path / 'restore'
    with pytest.raises(ValueError):
        manager.prepare_restore(path, target, '0' * 64)
    assert not target.exists()

def test_restore_extra_directory(manager):
    path = manager.create()
    (path / 'frigate').mkdir()
    assert not manager.verify(path)


def test_media_manifest_is_included_in_source_comparison(tmp_path):
    from backup_manager import inventory
    p = tmp_path / 'manifest.json'
    p.write_text('first')
    before = inventory(tmp_path, exclude_manifest=False)
    p.write_text('second')
    assert before != inventory(tmp_path, exclude_manifest=False)
    assert inventory(tmp_path) == {}


def test_primary_wal_snapshot_is_standalone(tmp_path):
    import sqlite3
    from contextlib import contextmanager, closing
    from types import SimpleNamespace
    from backup_manager import BackupManager
    @contextmanager
    def lock():
        yield True
    with closing(sqlite3.connect(tmp_path / 'live.db')) as db:
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('CREATE TABLE sample(x)')
        db.execute('INSERT INTO sample VALUES (42)')
        db.commit()
        manager = BackupManager(SimpleNamespace(db=db), SimpleNamespace(verrou=lock), tmp_path / 'media', tmp_path / 'backup')
        path = manager.create()
        assert manager.verify(path)
        assert not (path / 'memory.db-wal').exists()
        with closing(sqlite3.connect((path / 'memory.db').as_uri() + '?mode=ro&immutable=1', uri=True)) as copy:
            assert copy.execute('SELECT x FROM sample').fetchall() == [(42,)]
