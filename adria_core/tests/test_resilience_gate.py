import pytest
from test_memory_bundle import inputs
from resilience_gate import capture, check_complete
from memory_bundle import create


def test_requires_offline(tmp_path, inputs):
    with pytest.raises(RuntimeError): capture(*inputs, tmp_path/'bundle')
    assert not (tmp_path/'bundle').exists()


def test_missing_required(tmp_path, inputs):
    (inputs[1]/'adria_omega.db').unlink()
    with pytest.raises(ValueError): capture(*inputs, tmp_path/'bundle', writers_stopped=True)
    assert not (tmp_path/'bundle').exists()


def test_complete(tmp_path, inputs):
    p = tmp_path/'bundle'
    checksum = capture(*inputs, p, writers_stopped=True)
    assert check_complete(p, checksum)['schema'] == 1


def test_legacy_partial_rejected(tmp_path, inputs):
    (inputs[1]/'adria_omega.db').unlink()
    p = tmp_path/'bundle'
    checksum = create(*inputs, p)
    with pytest.raises(ValueError): check_complete(p, checksum)


# Un archive_dossier personnalisé ne doit jamais sortir du paquet en silence.
import json
from resilience_cli import main as cli
from resilience_gate import custom_paths


def _options(data, **values):
    (data / 'options.json').write_text(json.dumps(values), encoding='utf-8')


def test_custom_paths_detection(tmp_path):
    assert custom_paths(tmp_path) is None
    _options(tmp_path, archive_dossier='/media/adria_memoire')
    assert custom_paths(tmp_path) == []
    _options(tmp_path, archive_dossier='/media/adria_memoire/')
    assert custom_paths(tmp_path) == []
    _options(tmp_path, archive_dossier='/media/adria_memoire_perso')
    assert custom_paths(tmp_path) == ['/media/adria_memoire_perso']
    _options(tmp_path, archive_dossier='/share/adria')
    assert custom_paths(tmp_path) == ['/share/adria']


def test_custom_archive_refused_until_declared(tmp_path, inputs):
    _options(inputs[1], archive_dossier='/media/adria_memoire_perso')
    with pytest.raises(ValueError, match='adria_memoire_perso'):
        capture(*inputs, tmp_path / 'bundle', writers_stopped=True)
    assert not (tmp_path / 'bundle').exists()
    with pytest.raises(ValueError):
        capture(*inputs, tmp_path / 'bundle', writers_stopped=True, uncovered=['/media/autre'])
    checksum = capture(*inputs, tmp_path / 'bundle', writers_stopped=True,
                       uncovered=['/media/adria_memoire_perso'])
    assert check_complete(tmp_path / 'bundle', checksum)['schema'] == 1


def test_declared_path_without_custom_option_refused(tmp_path, inputs):
    _options(inputs[1], archive_dossier='/media/adria_memoire')
    with pytest.raises(ValueError):
        capture(*inputs, tmp_path / 'bundle', writers_stopped=True, uncovered=['/media/adria_memoire'])


def test_cli_reports_custom_paths(tmp_path, inputs, capsys):
    _options(inputs[1], archive_dossier='/media/adria_memoire_perso')
    assert cli(['capture', str(inputs[0]), str(inputs[1]), str(tmp_path / 'b'), '--writers-stopped',
                '--uncovered-path', '/media/adria_memoire_perso']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out['options_checked'] is True
    assert out['uncovered_custom_paths'] == ['/media/adria_memoire_perso']
