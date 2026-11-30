import json
import pytest
from agent_registry import AgentRegistry
from development_sandbox import DevelopmentSandbox, MAX_FILE


@pytest.fixture
def setup(tmp_path):
    reg = AgentRegistry()
    token = reg.issue('gemini')
    box = DevelopmentSandbox(tmp_path, reg, 'a'*40)
    p = dict(agent='gemini', base_commit='a'*40, paths=['adria_core/app/example.py'])
    return box, token, p


def test_stage_inert(setup):
    box, token, p = setup
    content = b'raise RuntimeError("never executed")'
    m = box.stage('gemini', token, p, {p['paths'][0]: content})
    folder = box.root / m['id']
    assert (folder / 'payload' / p['paths'][0]).read_bytes() == content
    assert json.loads((folder / 'manifest.json').read_text()) == m
    assert m['status'] == 'review_required'


@pytest.mark.parametrize('case', ['stale', 'mismatch', 'oversize', 'protected', 'token', 'traversal'])
def test_rejected_without_artifacts(setup, case):
    box, token, p = setup
    if case == 'stale': p['base_commit'] = 'b'*40
    if case == 'protected': p['paths'] = ['adria_core/app/development_sandbox.py']
    if case == 'traversal': p['paths'] = ['adria_core/app/../bad.py']
    files = {p['paths'][0]: b'x' * (MAX_FILE+1 if case == 'oversize' else 1)}
    if case == 'mismatch': files = {}
    if case == 'token': token = 'wrong'
    with pytest.raises((ValueError, PermissionError)):
        box.stage('gemini', token, p, files)
    assert not list(box.root.iterdir())
