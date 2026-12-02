"""Fail-closed preflight for offline coordinated memory backups."""
import json
from pathlib import PurePosixPath, Path
from backup_manager import ALLOW as MEDIA_DIRS
from memory_bundle import create, validate
from secondary_backup import ALLOW

# Options whose value is a directory written by the Core (container path).
PATH_OPTIONS = ('archive_dossier',)


def custom_paths(data_dir):
    """Configured ADRIA directories outside the four allowlisted /media folders.

    Returns None when the copy has no readable options.json (nothing can be checked)."""
    try:
        options = json.loads((Path(data_dir) / 'options.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(options, dict):
        return None
    covered = {PurePosixPath('/media', name) for name in MEDIA_DIRS}
    found = set()
    for key in PATH_OPTIONS:
        value = options.get(key)
        if isinstance(value, str) and value.strip():
            path = PurePosixPath(value.strip())
            if path not in covered:
                found.add(str(path))
    return sorted(found)


def capture(primary, data_dir, destination, *, writers_stopped=False,
            media=None, expect_no_omega_db=False, uncovered=()):
    """`uncovered`: custom paths the operator has saved separately (must match exactly)."""
    if writers_stopped is not True:
        raise RuntimeError('offline capture required')
    found = custom_paths(data_dir) or []
    if set(found) != set(uncovered):
        raise ValueError('custom ADRIA path not in the bundle, save it separately and declare it: '
                         + ', '.join(found or ['(none detected)']))
    return create(primary, data_dir, destination, media=media,
                  secondary_absent=expect_no_omega_db)


def check_complete(destination, expected, *, require_media=False):
    data = validate(destination, expected)
    if data['schema'] == 2:
        # validate() already checks the recorded presence or absence.
        return data
    if require_media:
        raise ValueError('ADRIA media inventory required')
    manifest = json.loads((Path(destination) / 'secondary' / 'manifest.json').read_text())
    if manifest['missing'] or set(manifest['files']) != set(ALLOW):
        raise ValueError('incomplete secondary backup')
    return data


def coverage(manifest):
    if manifest['schema'] == 1:
        return {'media_inventoried': False, 'omega_database': 'captured'}
    media = manifest['media']
    return {
        'media_inventoried': True,
        'media_missing': media['missing'],
        'media_files': len(media['files']),
        'omega_database': 'absent' if manifest['secondary_absent'] else 'captured',
    }
