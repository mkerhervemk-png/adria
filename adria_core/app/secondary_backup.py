"""Offline staging of explicitly selected secondary SQLite memories.
Never writes to source databases or replaces existing backups.
"""
from contextlib import closing
import hashlib
import json
import sqlite3
import tempfile
import shutil
from pathlib import Path

ALLOW = ('adria_omega.db',)


def stage_secondary(source, destination):
    source, destination = Path(source), Path(destination)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if source.is_symlink() or not source.is_dir():
        raise ValueError('invalid source')
    stage = Path(tempfile.mkdtemp(prefix='.secondary-', dir=destination.parent))
    try:
        manifest = {'schema': 1, 'files': {}, 'missing': []}
        for name in ALLOW:
            path = source / name
            if path.is_symlink():
                raise ValueError('symlink forbidden')
            if not path.exists():
                manifest['missing'].append(name)
                continue
            if not path.is_file():
                raise ValueError('not a regular file')
            with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as src:
                with closing(sqlite3.connect(stage / name)) as dst:
                    src.backup(dst)
                    dst.execute("PRAGMA journal_mode=DELETE")
                    if dst.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                        raise ValueError('integrity failure')
            with (stage / name).open('rb') as f:
                manifest['files'][name] = hashlib.file_digest(f, 'sha256').hexdigest()
        (stage / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        destination.mkdir(mode=0o700)
        try:
            for p in stage.iterdir():
                p.rename(destination / p.name)
        except BaseException:
            shutil.rmtree(destination)
            raise
        return manifest
    finally:
        shutil.rmtree(stage)
