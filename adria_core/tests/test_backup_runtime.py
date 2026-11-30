import asyncio
import sqlite3
from contextlib import contextmanager
from types import SimpleNamespace
from backup_runtime import BackupRuntime
from backup_manager import BackupManager


def test_disabled(tmp_path):
    runtime = BackupRuntime(tmp_path / 'absent', None, enabled=False,
                            destination=tmp_path / 'backups')
    assert asyncio.run(runtime.tick()) is None
    assert not (tmp_path / 'backups').exists()


def test_enabled(tmp_path):
    path = tmp_path / 'source.db'
    with sqlite3.connect(path) as db:
        db.execute('create table sample(x)')
        db.execute('insert into sample values (42)')
    @contextmanager
    def lock():
        yield True
    runtime = BackupRuntime(path, SimpleNamespace(verrou=lock), enabled=True,
                            media=tmp_path / 'media', destination=tmp_path / 'backups', reserve=0)
    result = asyncio.run(runtime.tick())
    assert BackupManager.verify(result['path'])
    assert asyncio.run(runtime.tick()) is None


def test_missing_source(tmp_path):
    path = tmp_path / 'absent.db'
    runtime = BackupRuntime(path, None, enabled=True, destination=tmp_path / 'backups')
    assert asyncio.run(runtime.tick()) is None
    assert not path.exists()
