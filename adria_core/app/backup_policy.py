"""Local backup policy. No automatic deletion or live restoration."""
import shutil
import time
from pathlib import Path
from backup_manager import digest, ALLOW


class BackupPolicy:
    def __init__(self, manager, interval=86400, reserve=2 * 1024**3, clock=time.time):
        if interval <= 0 or reserve < 0:
            raise ValueError('invalid policy')
        self.manager, self.interval, self.reserve, self.clock = manager, interval, reserve, clock

    def verified(self):
        root = self.manager.destination
        if not root.exists():
            return []
        return sorted((p for p in root.glob('backup-*') if p.is_dir()
                       and not p.is_symlink() and self.manager.verify(p)),
                      key=lambda p: p.stat().st_mtime, reverse=True)

    def run(self, *, force=False):
        # Only hash recent candidates for the daily scheduling decision.
        root = self.manager.destination
        if not force and root.exists():
            for p in root.glob('backup-*'):
                if (not p.is_symlink() and p.is_dir()
                        and 0 <= self.clock() - p.stat().st_mtime < self.interval
                        and self.manager.verify(p)):
                    return None
        root = self.manager.destination
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        db = self.manager.memoire.db
        required = db.execute('PRAGMA page_count').fetchone()[0] * db.execute('PRAGMA page_size').fetchone()[0]
        for name in ALLOW:
            source = self.manager.media / name
            if source.is_symlink():
                raise ValueError('symbolic link forbidden')
            for p in source.rglob('*'):
                if p.is_symlink():
                    raise ValueError('symbolic link forbidden')
                if p.is_file():
                    required += p.stat().st_size
        if shutil.disk_usage(root).free < self.reserve + required:
            raise RuntimeError('insufficient free space')
        path = self.manager.create()
        if not self.manager.verify(path):
            raise RuntimeError('backup verification failed')
        return {'path': str(path), 'manifest_sha256': digest(path / 'manifest.json')}

    def retention_candidates(self, keep=3):
        if keep < 1:
            raise ValueError('at least one backup must remain')
        return self.verified()[keep:]
