"""Fail-closed preflight for offline coordinated memory backups."""
import json
from pathlib import Path
from bundle_media import archive_media_name, archive_path, check_archive_acknowledgment
from memory_bundle import create, validate
from secondary_backup import ALLOW


def read_archive_option(options_path):
    path = Path(options_path)
    if path.is_symlink() or not path.is_file():
        raise ValueError('invalid options.json file')
    options = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(options, dict):
        raise ValueError('options.json must contain an object')
    value = options.get('archive_dossier')
    return archive_path('/media/adria_memoire' if value is None or value == '' else value)


def configured_archive(data_dir):
    options_path = Path(data_dir) / 'options.json'
    if options_path.exists() or options_path.is_symlink():
        return read_archive_option(options_path)
    return None


def custom_paths(data_dir):
    path = configured_archive(data_dir)
    if path is None:
        return None
    return [str(path)] if archive_media_name(path) is None else []


def capture(primary, data_dir, destination, *, writers_stopped=False,
            media=None, expect_no_omega_db=False, archive_dossier=None, uncovered=()):
    if writers_stopped is not True:
        raise RuntimeError('offline capture required')
    configured = configured_archive(data_dir)
    path = archive_path(archive_dossier) if archive_dossier is not None else configured
    if configured is not None and path != configured:
        raise ValueError('archive_dossier differs from the offline slot options.json')
    declarations = {archive_path(value) for value in uncovered}
    if declarations and (path is None or declarations != {path}):
        raise ValueError('--uncovered-path must match the configured archive_dossier')
    acknowledged = next(iter(declarations), None)
    if path is not None:
        check_archive_acknowledgment(path, acknowledged)
    return create(primary, data_dir, destination, media=media,
                  secondary_absent=expect_no_omega_db,
                  archive_dossier=str(path) if path is not None and media is not None else None,
                  uncovered_path=str(acknowledged) if acknowledged is not None and media is not None else None)


def check_complete(destination, expected, *, require_media=False, require_archive=False):
    data = validate(destination, expected)
    if require_archive and (data['schema'] != 2 or data.get('archive_dossier', {}).get('status') != 'captured'):
        raise ValueError('configured archive_dossier is not captured in the bundle')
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
        return {'media_inventoried': False, 'omega_database': 'captured',
                'archive_dossier': {'status': 'unverified'}}
    media = manifest['media']
    return {
        'media_inventoried': True,
        'media_missing': media['missing'],
        'media_files': len(media['files']),
        'omega_database': 'absent' if manifest['secondary_absent'] else 'captured',
        'archive_dossier': manifest.get('archive_dossier', {'status': 'unverified'}),
    }
