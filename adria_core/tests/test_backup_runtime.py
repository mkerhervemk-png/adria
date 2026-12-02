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


def test_secondary_scheduled(tmp_path):
    from secondary_restore import verify, digest
    path = tmp_path / 'source.db'
    for p in (path, tmp_path / 'adria_omega.db'):
        with sqlite3.connect(p) as db:
            db.execute('create table sample(x)')
            db.execute('insert into sample values (42)')
    @contextmanager
    def lock():
        yield True
    runtime = BackupRuntime(path, SimpleNamespace(verrou=lock), enabled=True,
                            media=tmp_path / 'media', destination=tmp_path / 'backups', reserve=0, secondary=True)
    assert asyncio.run(runtime.tick())
    root = tmp_path / 'backups' / 'secondary'
    snapshots = list(root.iterdir())
    assert len(snapshots) == 1
    assert not verify(snapshots[0], digest(snapshots[0] / 'manifest.json'))['missing']
    assert asyncio.run(runtime.tick()) is None
    assert len(list(root.iterdir())) == 1


def test_retry_secondary_after_primary_success(tmp_path, monkeypatch):
    path = tmp_path / 'source.db'
    for p in (path, tmp_path / 'adria_omega.db'):
        with sqlite3.connect(p) as db:
            db.execute('create table sample(x)')
    @contextmanager
    def lock():
        yield True
    runtime = BackupRuntime(path, SimpleNamespace(verrou=lock), enabled=True,
                            media=tmp_path / 'media', destination=tmp_path / 'backups', reserve=0, secondary=True)
    original = runtime._secondary_snapshot
    def fail():
        raise OSError('simulated interruption')
    monkeypatch.setattr(runtime, '_secondary_snapshot', fail)
    assert asyncio.run(runtime.tick()) is None
    assert len(list((tmp_path / 'backups').glob('backup-*'))) == 1
    monkeypatch.setattr(runtime, '_secondary_snapshot', original)
    result = asyncio.run(runtime.tick())
    assert result['capture_mode'] == 'independent'
    assert len(result['secondary_manifest_sha256']) == 64
    assert len(list((tmp_path / 'backups').glob('backup-*'))) == 1
    assert asyncio.run(runtime.tick()) is None


def test_required_secondary_missing(tmp_path, caplog):
    path = tmp_path / 'source.db'
    with sqlite3.connect(path) as db:
        db.execute('create table sample(x)')
    @contextmanager
    def lock():
        yield True
    runtime = BackupRuntime(path, SimpleNamespace(verrou=lock), enabled=True,
                            media=tmp_path / 'media', destination=tmp_path / 'backups',
                            reserve=0, secondary=True, secondary_required=True)
    assert asyncio.run(runtime.tick()) is None
    assert 'required learning database missing' in caplog.text
    assert len(list((tmp_path / 'backups').glob('backup-*'))) == 1
    assert not (tmp_path / 'adria_omega.db').exists()
    with sqlite3.connect(tmp_path / 'adria_omega.db') as db:
        db.execute('create table sample(x)')
    assert asyncio.run(runtime.tick())['capture_mode'] == 'independent'


def test_required_secondary_cannot_be_disabled(tmp_path):
    import pytest
    with pytest.raises(ValueError):
        BackupRuntime(tmp_path / 'source.db', None, secondary_required=True)


def test_primary_only_reports_independent_capture(tmp_path):
    path = tmp_path / 'source.db'
    with sqlite3.connect(path) as db:
        db.execute('create table sample(x)')
    @contextmanager
    def lock():
        yield True
    runtime = BackupRuntime(path, SimpleNamespace(verrou=lock), enabled=True,
                            media=tmp_path / 'media', destination=tmp_path / 'backups',
                            reserve=0, secondary=True)
    result = asyncio.run(runtime.tick())
    assert result['capture_mode'] == 'independent'
    assert result['secondary_status'] == 'not_captured_this_cycle'
    assert BackupManager.verify(result['path'])


def test_secondary_skips_symlink_manifest(tmp_path):
    path = tmp_path / 'source.db'
    for p in (path, tmp_path / 'adria_omega.db'):
        with sqlite3.connect(p) as db:
            db.execute('create table sample(x)')
    @contextmanager
    def lock():
        yield True
    root = tmp_path / 'backups'
    invalid = root / 'secondary' / 'snapshot-invalid'
    invalid.mkdir(parents=True)
    (invalid / 'manifest.json').symlink_to(tmp_path / 'missing')
    runtime = BackupRuntime(path, SimpleNamespace(verrou=lock), enabled=True,
                            media=tmp_path / 'media', destination=root, reserve=0, secondary=True)
    assert asyncio.run(runtime.tick())['secondary_status'] == 'captured'
    assert len(list((root / 'secondary').glob('snapshot-*'))) == 2
