"""Offline coordinated bundle. Stop all writers before invoking; no live restore."""
import json
import shutil
import sqlite3
from contextlib import closing
import tempfile
from pathlib import Path
from backup_manager import ALLOW as MEDIA_DIRS
import bundle_media
from secondary_backup import ALLOW as SECONDARY_DBS, stage_secondary
from secondary_restore import verify, digest, prepare
from memory_continuity import compare


def create(primary_snapshot, data_dir, destination, *, media=None, secondary_absent=None,
           archive_dossier=None, uncovered_path=None):
    """Use a verified historical snapshot and a quiescent secondary source."""
    primary, target = Path(primary_snapshot), Path(destination)
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    if primary.is_symlink() or not primary.is_file():
        raise ValueError('invalid primary snapshot')
    if media is not None:
        output = target.resolve()
        media_root = Path(media).resolve()
        if any(output.is_relative_to(media_root / name) for name in MEDIA_DIRS):
            raise ValueError('destination inside ADRIA media source')
    elif secondary_absent is True:
        raise ValueError('media source required when recording secondary database absence')
    if archive_dossier is not None and media is None:
        raise ValueError('media source required when recording archive_dossier')
    if uncovered_path is not None and archive_dossier is None:
        raise ValueError('archive_dossier required with --uncovered-path')
    archive = bundle_media.archive_path(archive_dossier) if archive_dossier is not None else None
    uncovered = bundle_media.archive_path(uncovered_path) if uncovered_path is not None else None
    if archive is not None:
        bundle_media.check_archive_acknowledgment(archive, uncovered)
    stage = Path(tempfile.mkdtemp(prefix='.bundle-', dir=target.parent))
    try:
        # SQLite backup includes committed WAL pages, unlike a raw file copy.
        with closing(sqlite3.connect(primary.resolve().as_uri() + '?mode=ro', uri=True)) as src:
            with closing(sqlite3.connect(stage / 'memory.db')) as dst:
                src.backup(dst)
                dst.execute("PRAGMA journal_mode=DELETE")
        if not compare(primary, stage / 'memory.db')['preserved']:
            raise ValueError('primary continuity failure')
        stage_secondary(data_dir, stage / 'secondary')
        secondary_hash = digest(stage / 'secondary' / 'manifest.json')
        secondary = verify(stage / 'secondary', secondary_hash)
        if secondary_absent is not None and bool(secondary['missing']) != secondary_absent:
            raise ValueError('unexpected secondary database presence or absence')
        for name in set(SECONDARY_DBS) & set(secondary['missing']):
            for suffix in ('-wal', '-shm', '-journal'):
                sidecar = Path(data_dir) / (name + suffix)
                if sidecar.exists() or sidecar.is_symlink():
                    raise ValueError('secondary database has a journal without a database file')
        manifest = {'schema': 1, 'primary': digest(stage / 'memory.db'), 'secondary': secondary_hash}
        if media is not None:
            manifest.update(schema=2, secondary_absent=bool(secondary['missing']),
                            media=bundle_media.capture(media, stage / 'media'))
            if archive is not None:
                manifest['archive_dossier'] = bundle_media.describe_archive(
                    archive, manifest['media'], uncovered_path=uncovered)
        (stage / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        target.mkdir(mode=0o700)
        try:
            for child in sorted(stage.iterdir(), key=lambda path: path.name == 'manifest.json'):
                child.rename(target / child.name)
        except BaseException:
            shutil.rmtree(target)
            raise
        return digest(target / 'manifest.json')
    finally:
        shutil.rmtree(stage)


def validate(root, expected):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('invalid bundle')
    manifest, primary = root / 'manifest.json', root / 'memory.db'
    if any(p.is_symlink() or not p.is_file() for p in (manifest, primary)):
        raise ValueError('invalid file')
    if digest(manifest) != expected:
        raise ValueError('untrusted bundle')
    data = json.loads(manifest.read_text())
    expected_names = {'memory.db', 'secondary', 'manifest.json'}
    if data['schema'] == 2:
        expected_names.add('media')
    if {p.name for p in root.iterdir()} != expected_names:
        raise ValueError('unexpected inventory')
    if data['schema'] not in (1, 2) or digest(primary) != data['primary']:
        raise ValueError('invalid primary')
    if not compare(primary, primary)['preserved']:
        raise ValueError('invalid primary schema')
    secondary = verify(root / 'secondary', data['secondary'])
    if data['schema'] == 2:
        if data['secondary_absent'] is not bool(secondary['missing']):
            raise ValueError('inconsistent secondary database inventory')
        if bundle_media.describe(root / 'media') != data['media']:
            raise ValueError('invalid ADRIA media inventory or checksum')
        if 'archive_dossier' in data:
            archive = data['archive_dossier']
            if not isinstance(archive, dict):
                raise ValueError('invalid archive_dossier inventory')
            path = bundle_media.archive_path(archive.get('path'))
            uncovered = path if archive.get('status') == 'uncovered' else None
            if bundle_media.describe_archive(path, data['media'], uncovered_path=uncovered) != archive:
                raise ValueError('inconsistent archive_dossier inventory')
    return data


def restore_offline(root, destination, expected):
    root, target = Path(root), Path(destination)
    data = validate(root, expected)
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    stage = Path(tempfile.mkdtemp(prefix='.bundle-restore-', dir=target.parent))
    try:
        shutil.copyfile(root / 'memory.db', stage / 'memory.db')
        prepare(root / 'secondary', stage / 'secondary', data['secondary'])
        if data['schema'] == 2:
            shutil.copytree(root / 'media', stage / 'media', symlinks=True)
        shutil.copyfile(root / 'manifest.json', stage / 'manifest.json')
        validate(stage, expected)
        target.mkdir(mode=0o700)
        try:
            for child in sorted(stage.iterdir(), key=lambda path: path.name == 'manifest.json'):
                child.rename(target / child.name)
        except BaseException:
            shutil.rmtree(target)
            raise
        return target
    finally:
        shutil.rmtree(stage)
