"""Opt-in scheduled backup, using an independent SQLite reader."""
import asyncio
import logging
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from backup_manager import BackupManager
from backup_policy import BackupPolicy

LOG = logging.getLogger('adria_core')


class BackupRuntime:
    def __init__(self, database, registre, *, enabled=False, media='/media',
                 destination='/data/adria_backups', reserve=2 * 1024**3):
        self.database = Path(database)
        self.registre = registre
        self.enabled = enabled is True
        self.media, self.destination, self.reserve = media, destination, reserve
        self._task = None

    def _run(self):
        db = sqlite3.connect(self.database.resolve().as_uri() + '?mode=ro', uri=True)
        try:
            manager = BackupManager(SimpleNamespace(db=db), self.registre,
                                    self.media, self.destination)
            return BackupPolicy(manager, reserve=self.reserve).run()
        finally:
            db.close()

    async def tick(self):
        if not self.enabled or (self._task is not None and not self._task.done()):
            return None
        self._task = asyncio.create_task(asyncio.to_thread(self._run))
        try:
            return await asyncio.shield(self._task)
        except Exception:
            LOG.exception('ADRIA backup failed')
            return None
