"""Local backup staging; never restores over a running Core."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import uuid

ALLOW = ('adria_memoire', 'adria_documents', 'adria_formulaires', 'adria_core_ancres')


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def inventory(root, *, exclude_manifest=True):
    result = {}
    for p in sorted(root.rglob('*')):
        if p.is_symlink():
            raise ValueError('symbolic link forbidden')
        if p.is_file() and (not exclude_manifest or p != root / 'manifest.json'):
            result[p.relative_to(root).as_posix()] = digest(p)
        elif not p.is_dir() and (not exclude_manifest or p != root / 'manifest.json'):
            raise ValueError('unsupported file')
    return result


class BackupManager:
    def __init__(self, memoire, registre, media='/media', destination='/data/adria_backups'):
        self.memoire, self.registre = memoire, registre
        self.media, self.destination = Path(media), Path(destination)

    def create(self):
        self.destination.mkdir(mode=0o700, parents=True, exist_ok=True)
        stage = Path(tempfile.mkdtemp(prefix='.stage-', dir=self.destination))
        try:
            with self.registre.verrou() as held:
                if not held:
                    raise RuntimeError('Guardian lock unavailable')
                if self.memoire.db.in_transaction:
                    raise RuntimeError('database transaction active')
                with closing(sqlite3.connect(stage / 'memory.db')) as target:
                    self.memoire.db.backup(target)
                    target.execute("PRAGMA journal_mode=DELETE")
                    if target.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                        raise ValueError('database integrity failure')
                missing = []
                for name in ALLOW:
                    src = self.media / name
                    if src.is_symlink():
                        raise ValueError('symbolic link forbidden')
                    if not src.exists():
                        missing.append(name)
                        continue
                    before = inventory(src, exclude_manifest=False)
                    shutil.copytree(src, stage / name, symlinks=True)
                    if before != inventory(stage / name, exclude_manifest=False) or before != inventory(src, exclude_manifest=False):
                        raise RuntimeError('source changed during backup')
                manifest = {'schema': 1, 'missing': missing, 'files': inventory(stage)}
                (stage / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
                final = self.destination / ('backup-' + uuid.uuid4().hex)
                os.rename(stage, final)
                return final
        finally:
            if stage.exists():
                shutil.rmtree(stage)

    @staticmethod
    def verify(path):
        root = Path(path)
        manifest = root / 'manifest.json'
        if (root.is_symlink() or not root.is_dir() or manifest.is_symlink()
                or not manifest.is_file() or not (root / "memory.db").is_file()):
            return False
        try:
            data = json.loads(manifest.read_text(encoding='utf-8'))
            files = data['files']
            missing = data['missing']
            if (data['schema'] != 1 or not isinstance(files, dict)
                    or not isinstance(missing, list) or len(set(missing)) != len(missing)
                    or not set(missing) <= set(ALLOW) or 'memory.db' not in files):
                return False
            if any(p.name not in ('memory.db', 'manifest.json', *ALLOW) for p in root.iterdir()):
                return False
            if any((root / name).exists() == (name in missing) for name in ALLOW):
                return False
            if any((root / name).exists() and not (root / name).is_dir() for name in ALLOW):
                return False
            return files == inventory(root)
        except (OSError, ValueError, KeyError, TypeError):
            return False


    @classmethod
    def prepare_restore(cls, backup, destination, expected_manifest_sha256):
        """Prepare an inert, verified restore bundle; never overwrite live data.

        The expected manifest digest must come from a trusted external record.
        The destination must be a new directory in an administrator-owned parent.
        """
        source, target = Path(backup), Path(destination)
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
        if not cls.verify(source) or digest(source / 'manifest.json') != expected_manifest_sha256:
            raise ValueError('backup verification failed')
        stage = Path(tempfile.mkdtemp(prefix='.restore-', dir=target.parent))
        try:
            shutil.copytree(source, stage, dirs_exist_ok=True, symlinks=True)
            if not cls.verify(stage) or digest(stage / 'manifest.json') != expected_manifest_sha256:
                raise ValueError('restore copy verification failed')
            with closing(sqlite3.connect((stage / 'memory.db').resolve().as_uri() + '?mode=ro', uri=True)) as db:
                if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                    raise ValueError('database integrity failure')
            # Reserve the target exclusively; never replace an existing directory.
            target.mkdir(mode=0o700)
            try:
                for child in stage.iterdir():
                    child.rename(target / child.name)
            except BaseException:
                shutil.rmtree(target)
                raise
            return target
        finally:
            shutil.rmtree(stage)
