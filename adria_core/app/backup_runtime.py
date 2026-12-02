"""Opt-in scheduled backup, using an independent SQLite reader."""
import asyncio
import logging
import sqlite3
import shutil
import time
import uuid
from contextlib import closing
from secondary_backup import stage_secondary
from secondary_restore import verify, digest
from pathlib import Path
from types import SimpleNamespace
from backup_manager import BackupManager
from backup_policy import BackupPolicy

LOG = logging.getLogger('adria_core')


class BackupRuntime:
    def __init__(self, database, registre, *, enabled=False, media='/media',
                 destination='/data/adria_backups', reserve=2 * 1024**3, secondary=False, secondary_required=False):
        self.database = Path(database)
        self.registre = registre
        self.enabled = enabled is True
        self.media, self.destination, self.reserve = media, destination, reserve
        self._task = None
        self.secondary = secondary is True
        self.secondary_required = secondary_required is True
        if self.secondary_required and not self.secondary:
            raise ValueError("required secondary backup disabled")

    def _run(self):
        db = sqlite3.connect(self.database.resolve().as_uri() + '?mode=ro', uri=True)
        try:
            manager = BackupManager(SimpleNamespace(db=db), self.registre,
                                    self.media, self.destination)
            primary = BackupPolicy(manager, reserve=self.reserve).run()
            if self.secondary:
                secondary = self._secondary_snapshot()
                if secondary is not None:
                    return {**(primary or {}), "secondary_manifest_sha256": secondary,
                            "capture_mode": "independent", "secondary_status": "captured"}
            if primary is not None and self.secondary:
                return {**primary, "capture_mode": "independent",
                        "secondary_status": "not_captured_this_cycle"}
            return primary
        finally:
            db.close()

    def _secondary_snapshot(self):
        # Independent online snapshot, NOT a cross-database atomic backup.
        source = self.database.parent / 'adria_omega.db'
        if source.is_symlink():
            raise ValueError('secondary symlink forbidden')
        if not source.exists():
            if self.secondary_required:
                raise RuntimeError("required learning database missing")
            return None
        root = Path(self.destination) / 'secondary'
        if root.is_symlink():
            raise ValueError('secondary destination symlink forbidden')
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        for p in root.glob('snapshot-*'):
            if p.is_symlink() or not p.is_dir():
                continue
            try:
                if 0 <= time.time() - p.stat().st_mtime < 86400:
                    manifest = p / 'manifest.json'
                    if manifest.is_symlink() or not manifest.is_file():
                        continue
                    data = verify(p, digest(manifest))
                    if not data['missing']:
                        return None
            except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
                continue
        with closing(sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True)) as db:
            required = db.execute('PRAGMA page_count').fetchone()[0] * db.execute('PRAGMA page_size').fetchone()[0]
        if shutil.disk_usage(root).free < self.reserve + required:
            raise RuntimeError('insufficient secondary backup space')
        target = root / ('snapshot-' + uuid.uuid4().hex)
        stage_secondary(source.parent, target)
        checksum = digest(target / 'manifest.json')
        if verify(target, checksum)['missing']:
            raise ValueError('incomplete secondary snapshot')
        return checksum

    async def tick(self):
        if not self.enabled or (self._task is not None and not self._task.done()):
            return None
        self._task = asyncio.create_task(asyncio.to_thread(self._run))
        try:
            return await asyncio.shield(self._task)
        except Exception:
            LOG.exception('ADRIA backup failed')
            return None
