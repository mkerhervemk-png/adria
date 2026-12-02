"""Verify and stage secondary memories without touching production."""
from contextlib import closing
import hashlib
import json
import shutil
import sqlite3
import tempfile
from pathlib import Path
from secondary_backup import ALLOW


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def verify(root, expected):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('invalid backup')
    manifest = root / 'manifest.json'
    if manifest.is_symlink() or not manifest.is_file() or digest(manifest) != expected:
        raise ValueError('untrusted manifest')
    data = json.loads(manifest.read_text())
    files, missing = data['files'], data['missing']
    if (data['schema'] != 1 or not isinstance(files, dict) or not isinstance(missing, list)
            or len(missing) != len(set(missing)) or set(files) & set(missing)
            or set(files) | set(missing) != set(ALLOW)):
        raise ValueError('invalid inventory')
    if {p.name for p in root.iterdir()} != set(files) | {'manifest.json'}:
        raise ValueError('unexpected files')
    for name, checksum in files.items():
        p = root / name
        if p.is_symlink() or not p.is_file() or digest(p) != checksum:
            raise ValueError('invalid database checksum')
        with closing(sqlite3.connect(p.resolve().as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
            if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                raise ValueError('invalid database')
    return data


def prepare(source, target, expected):
    source, target = Path(source), Path(target)
    verify(source, expected)
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    stage = Path(tempfile.mkdtemp(prefix='.restore-', dir=target.parent))
    try:
        shutil.copytree(source, stage, dirs_exist_ok=True, symlinks=True)
        verify(stage, expected)
        target.mkdir(mode=0o700)
        try:
            for p in stage.iterdir():
                p.rename(target / p.name)
        except BaseException:
            shutil.rmtree(target)
            raise
        return target
    finally:
        shutil.rmtree(stage)
