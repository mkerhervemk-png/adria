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
