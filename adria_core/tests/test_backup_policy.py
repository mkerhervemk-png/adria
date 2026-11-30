from test_backup_manager import manager
from backup_policy import BackupPolicy
import pytest


def test_schedule_and_force(manager):
    policy = BackupPolicy(manager, reserve=0)
    assert policy.run()['manifest_sha256']
    assert policy.run() is None
    assert policy.run(force=True)
    assert len(policy.verified()) == 2


def test_low_space(manager):
    with pytest.raises(RuntimeError, match='space'):
        BackupPolicy(manager, reserve=10**30).run()
    assert not list(manager.destination.iterdir())


def test_retention_never_deletes(manager):
    policy = BackupPolicy(manager, reserve=0)
    for _ in range(3):
        policy.run(force=True)
    assert len(policy.retention_candidates(1)) == 2
    assert len(policy.verified()) == 3
    with pytest.raises(ValueError):
        policy.retention_candidates(0)


def test_corrupt_backup_not_reused(manager):
    policy = BackupPolicy(manager, reserve=0)
    policy.run()
    (policy.verified()[0] / 'memory.db').write_bytes(b'bad')
    assert policy.run()
    assert len(policy.verified()) == 1


def test_space_includes_snapshot(manager, monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, 'disk_usage', lambda _: shutil._ntuple_diskusage(100, 0, 100))
    with pytest.raises(RuntimeError, match='space'):
        BackupPolicy(manager, reserve=0).run()


def test_old_backups_not_hashed_for_schedule(manager, monkeypatch):
    import os
    policy = BackupPolicy(manager, reserve=0)
    policy.run()
    old = policy.verified()[0]
    os.utime(old, (1, 1))
    original = manager.verify
    def verify(path):
        assert path != old
        return original(path)
    monkeypatch.setattr(manager, 'verify', verify)
    assert policy.run()
