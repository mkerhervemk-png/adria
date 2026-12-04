import json
import sqlite3
from contextlib import closing

import pytest

from backup_manager import ALLOW
from memory_continuity import compare
from resilience_cli import main
from resilience_gate import capture, check_complete
from test_memory_bundle import inputs


@pytest.fixture
def media(tmp_path):
    root = tmp_path / 'media'
    for name in ALLOW:
        directory = root / name
        directory.mkdir(parents=True)
        (directory / 'document.txt').write_text(name, encoding='utf-8')
    (root / 'adria_documents' / 'empty').mkdir()
    (root / 'frigate').mkdir()
    (root / 'frigate' / 'video.mp4').write_bytes(b'synthetic excluded video')
    return root


def test_cli_rehearses_both_databases_and_media(tmp_path, inputs, media, capsys):
    primary, data = inputs
    with closing(sqlite3.connect(primary)) as db:
        db.execute('create table vecteurs (id integer, embedding blob)')
        db.execute('insert into vecteurs values (1, ?)', (b'fiction',))
        db.commit()
    bundle, target = tmp_path / 'bundle', tmp_path / 'restored'
    assert main(['capture', str(primary), str(data), str(bundle),
                 '--writers-stopped', '--media', str(media),
                 '--archive-dossier', '/media/adria_documents/empty']) == 0
    checksum = json.loads(capsys.readouterr().out)['manifest_sha256']
    assert main(['verify', str(bundle), checksum, '--require-media', '--require-archive']) == 0
    report = json.loads(capsys.readouterr().out)
    assert report['media_missing'] == []
    assert report['media_files'] == 4
    assert report['omega_database'] == 'captured'
    assert report['archive_dossier'] == {'path': '/media/adria_documents/empty', 'status': 'captured'}
    assert main(['rehearse', str(bundle), checksum, str(target), '--require-media']) == 0
    report = json.loads(capsys.readouterr().out)
    assert report['preserved'] and report['media_inventoried']
    assert report['secondary'] == {'adria_omega.db': True}
    assert {directory.name for directory in (target / 'media').iterdir()} == set(ALLOW)
    for name in ALLOW:
        assert (target / 'media' / name / 'document.txt').read_text(encoding='utf-8') == name
    assert (target / 'media' / 'adria_documents' / 'empty').is_dir()
    assert compare(primary, target / 'memory.db', ('lignes', 'vecteurs'))['preserved']


@pytest.mark.parametrize('change', ['file', 'directory', 'symlink'])
def test_verification_rejects_media_changes(tmp_path, inputs, media, change):
    bundle = tmp_path / 'bundle'
    checksum = capture(*inputs, bundle, writers_stopped=True, media=media)
    directory = bundle / 'media' / 'adria_documents'
    if change == 'file':
        (directory / 'document.txt').write_bytes(b'changed')
    elif change == 'directory':
        (directory / 'empty').rmdir()
    else:
        (directory / 'alias').symlink_to(media / 'frigate', target_is_directory=True)
    with pytest.raises(ValueError):
        check_complete(bundle, checksum, require_media=True)


def test_capture_rejects_source_symlink_and_nested_destination(tmp_path, inputs, media):
    directory = media / 'adria_documents'
    with pytest.raises(ValueError, match='destination inside'):
        capture(*inputs, directory / 'bundle', writers_stopped=True, media=media)
    (directory / 'alias').symlink_to(media / 'frigate', target_is_directory=True)
    bundle = tmp_path / 'bundle'
    with pytest.raises(ValueError, match='symbolic link'):
        capture(*inputs, bundle, writers_stopped=True, media=media)
    assert not bundle.exists()


def test_absences_are_reported_and_require_explicit_opt_in(tmp_path, inputs, media, capsys):
    primary, data = inputs
    omega = data / 'adria_omega.db'
    bundle = tmp_path / 'bundle'
    with pytest.raises(ValueError, match='unexpected secondary'):
        capture(*inputs, bundle, writers_stopped=True, media=media, expect_no_omega_db=True)
    assert not bundle.exists()
    omega.unlink()
    (media / 'adria_core_ancres' / 'document.txt').unlink()
    (media / 'adria_core_ancres').rmdir()
    with pytest.raises(ValueError, match='unexpected secondary'):
        capture(*inputs, bundle, writers_stopped=True, media=media)
    assert not bundle.exists()
    assert main(['capture', str(primary), str(data), str(bundle), '--writers-stopped',
                 '--media', str(media), '--expect-no-omega-db',
                 '--archive-dossier', '/media/adria_core_ancres']) == 0
    checksum = json.loads(capsys.readouterr().out)['manifest_sha256']
    restored = tmp_path / 'restored'
    assert main(['rehearse', str(bundle), checksum, str(restored), '--require-media']) == 0
    report = json.loads(capsys.readouterr().out)
    assert report['omega_database'] == 'absent'
    assert report['media_missing'] == ['adria_core_ancres']
    assert report['archive_dossier']['status'] == 'absent'
    assert not (restored / 'secondary' / 'adria_omega.db').exists()


def test_require_media_rejects_legacy_bundle_without_disabling_legacy_verify(tmp_path, inputs):
    bundle = tmp_path / 'legacy'
    checksum = capture(*inputs, bundle, writers_stopped=True)
    assert check_complete(bundle, checksum)['schema'] == 1
    with pytest.raises(ValueError, match='media inventory required'):
        check_complete(bundle, checksum, require_media=True)


def test_missing_database_with_orphaned_wal_is_not_a_valid_absence(tmp_path, inputs, media):
    data = inputs[1]
    (data / 'adria_omega.db').unlink()
    (data / 'adria_omega.db-wal').write_bytes(b'orphaned test WAL')
    bundle = tmp_path / 'bundle'
    with pytest.raises(ValueError, match='journal without a database'):
        capture(*inputs, bundle, writers_stopped=True, media=media, expect_no_omega_db=True)
    assert not bundle.exists()


def test_cli_refuses_unaccounted_archive_and_records_acknowledged_exclusion(
    tmp_path, inputs, media, capsys,
):
    archive = '/media/adria_archives_personnalisees'
    custom = media / 'adria_archives_personnalisees'
    custom.mkdir()
    (custom / 'archive.txt').write_text('archive synthétique', encoding='utf-8')
    options = tmp_path / 'options.json'
    options.write_text(json.dumps({'archive_dossier': archive, 'private': 'synthetic secret'}))
    bundle = tmp_path / 'bundle'
    command = ['capture', *map(str, inputs), str(bundle), '--writers-stopped', '--media', str(media)]
    with pytest.raises(SystemExit):
        main(command)
    assert '--media requires slot options.json' in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main(command + ['--options', str(options)])
    assert 'outside the ADRIA media allowlist' in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main(command + ['--options', str(options), '--uncovered-path', '/media/frigate'])
    assert not bundle.exists()
    capsys.readouterr()

    assert main(command + ['--options', str(options), '--uncovered-path', archive]) == 0
    checksum = json.loads(capsys.readouterr().out)['manifest_sha256']
    restored = tmp_path / 'restored'
    assert main(['rehearse', str(bundle), checksum, str(restored), '--require-media']) == 0
    report = json.loads(capsys.readouterr().out)
    assert report['media_missing'] == []
    assert report['archive_dossier'] == {'path': archive, 'status': 'uncovered'}
    with pytest.raises(ValueError, match='not captured'):
        check_complete(bundle, checksum, require_archive=True)
    assert not (restored / 'media' / custom.name).exists()
    assert 'synthetic secret' not in (bundle / 'manifest.json').read_text()


def test_existing_media_bundle_reports_configuration_as_unverified(tmp_path, inputs, media, capsys):
    bundle = tmp_path / 'historical'
    checksum = capture(*inputs, bundle, writers_stopped=True, media=media)
    assert main(['verify', str(bundle), checksum, '--require-media']) == 0
    assert json.loads(capsys.readouterr().out)['archive_dossier'] == {'status': 'unverified'}


@pytest.mark.parametrize('path', ['/media/adria_documents/document.txt',
                                  '/media/adria_documents/document.txt/child',
                                  '/media/adria_documents/../frigate'])
def test_invalid_configured_archive_path(tmp_path, inputs, media, path):
    bundle = tmp_path / 'bundle'
    with pytest.raises(ValueError, match='archive_dossier'):
        capture(*inputs, bundle, writers_stopped=True, media=media, archive_dossier=path)
    assert not bundle.exists()
