"""Fail-closed preflight for offline coordinated memory backups."""
import json
from pathlib import Path
from memory_bundle import create, validate
from secondary_backup import ALLOW


def capture(primary, data_dir, destination, *, writers_stopped=False,
            media=None, expect_no_omega_db=False):
    if writers_stopped is not True:
        raise RuntimeError('offline capture required')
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
