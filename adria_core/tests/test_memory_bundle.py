import sqlite3
import pytest
from memory_bundle import create, validate, restore_offline

@pytest.fixture
def inputs(tmp_path):
    primary = tmp_path / 'primary.db'
    with sqlite3.connect(primary) as db:
        db.execute('create table lignes (id integer, text text)')
        db.execute("insert into lignes values (1, 'fiction')")
    data = tmp_path / 'data'; data.mkdir()
    with sqlite3.connect(data / 'adria_omega.db') as db:
        db.execute('create table lessons (id integer)')
        db.execute('insert into lessons values (1)')
    return primary, data

def test_roundtrip(tmp_path, inputs):
    bundle = tmp_path / 'bundle'
    checksum = create(*inputs, bundle)
    validate(bundle, checksum)
    restored = restore_offline(bundle, tmp_path / 'restored', checksum)
    validate(restored, checksum)
    with sqlite3.connect(restored / 'secondary' / 'adria_omega.db') as db:
        assert db.execute('select * from lessons').fetchall() == [(1,)]

def test_tamper(tmp_path, inputs):
    bundle = tmp_path / 'bundle'; checksum = create(*inputs, bundle)
    with (bundle / 'memory.db').open('ab') as f: f.write(b'bad')
    with pytest.raises(ValueError): validate(bundle, checksum)

def test_no_overwrite(tmp_path, inputs):
    bundle = tmp_path / 'bundle'; checksum = create(*inputs, bundle)
    with pytest.raises(FileExistsError): create(*inputs, bundle)
    with pytest.raises(FileExistsError): restore_offline(bundle, bundle, checksum)

def test_untrusted_manifest(tmp_path, inputs):
    bundle = tmp_path / 'bundle'; create(*inputs, bundle)
    with pytest.raises(ValueError): validate(bundle, '0'*64)

def test_primary_committed_wal(tmp_path, inputs):
    primary, data = inputs
    db = sqlite3.connect(primary)
    try:
        db.execute('pragma journal_mode=wal')
        db.execute('pragma wal_autocheckpoint=0')
        db.execute("insert into lignes values (2, 'new fictional memory')")
        db.commit()
        assert primary.with_name(primary.name+'-wal').stat().st_size > 0
        bundle = tmp_path/'bundle'
        checksum = create(primary, data, bundle)
        validate(bundle, checksum)
        with sqlite3.connect(bundle/'memory.db') as copy:
            assert copy.execute('select count(*) from lignes').fetchone() == (2,)
    finally:
        db.close()

def test_secondary_committed_wal(tmp_path, inputs):
    primary, data = inputs
    db = sqlite3.connect(data / 'adria_omega.db')
    try:
        db.execute('pragma journal_mode=wal')
        db.execute('pragma wal_autocheckpoint=0')
        db.execute('insert into lessons values (2)')
        db.commit()
        assert (data / 'adria_omega.db-wal').stat().st_size > 0
        bundle = tmp_path / 'bundle'
        checksum = create(primary, data, bundle)
        restored = restore_offline(bundle, tmp_path / 'restored', checksum)
        with sqlite3.connect(restored / 'secondary' / 'adria_omega.db') as copy:
            assert copy.execute('select * from lessons order by id').fetchall() == [(1,), (2,)]
    finally:
        db.close()


def test_rehearsal(tmp_path, inputs):
    from migration_rehearsal import rehearse
    bundle = tmp_path / 'bundle'
    checksum = create(*inputs, bundle)
    report = rehearse(bundle, tmp_path / 'rehearsal', checksum)
    assert report['preserved'] and not report['live_activation']
    assert report['secondary'] == {'adria_omega.db': True}


def test_rehearsal_rejects_bad_digest(tmp_path, inputs):
    from migration_rehearsal import rehearse
    bundle = tmp_path / 'bundle'
    create(*inputs, bundle)
    target = tmp_path / 'rehearsal'
    with pytest.raises(ValueError):
        rehearse(bundle, target, '0'*64)
    assert not target.exists()


def test_rehearsal_rejects_missing_learning_db(tmp_path, inputs):
    from migration_rehearsal import rehearse
    primary, data = inputs
    (data / 'adria_omega.db').unlink()
    bundle = tmp_path / 'bundle'
    checksum = create(primary, data, bundle)
    target = tmp_path / 'rehearsal'
    with pytest.raises(ValueError, match='incomplete'):
        rehearse(bundle, target, checksum)
    assert not target.exists()


def test_offline_cli(tmp_path, inputs, capsys):
    import json
    from resilience_cli import main
    primary, data = inputs
    bundle = tmp_path / 'cli-bundle'
    with pytest.raises(SystemExit):
        main(['capture', str(primary), str(data), str(bundle)])
    assert not bundle.exists()
    capsys.readouterr()
    assert main(['capture', str(primary), str(data), str(bundle), '--writers-stopped']) == 0
    checksum = json.loads(capsys.readouterr().out)['manifest_sha256']
    assert main(['verify', str(bundle), checksum]) == 0
    assert json.loads(capsys.readouterr().out)['verified']
    assert main(['rehearse', str(bundle), checksum, str(tmp_path/'restored-cli')]) == 0
    assert json.loads(capsys.readouterr().out)['preserved']
