import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import pytest
from agent_registry import AgentRegistry


def proposal(agent='gemini', path='adria_core/app/monde.py'):
    return {'agent': agent, 'base_commit': 'a'*40, 'paths': [path]}


def test_submit():
    r = AgentRegistry()
    assert r.submit('gemini', r.issue('gemini'), proposal())['status'] == 'review_required'


def test_impersonation():
    r = AgentRegistry()
    t = r.issue('gemini')
    r.issue('claude')
    with pytest.raises(PermissionError):
        r.submit('gemini', t, proposal('claude'))
    with pytest.raises(PermissionError):
        r.submit('claude', t, proposal('claude'))


def test_revoke():
    r = AgentRegistry()
    t = r.issue('gemini')
    r.revoke('gemini')
    with pytest.raises(PermissionError):
        r.submit('gemini', t, proposal())
    assert r.issue('gemini') != t


def test_duplicate():
    r = AgentRegistry()
    r.issue('gemini')
    with pytest.raises(ValueError):
        r.issue('gemini')


def test_protected_registry():
    r = AgentRegistry()
    with pytest.raises(PermissionError):
        r.submit('gemini', r.issue('gemini'), proposal(path='adria_core/app/agent_registry.py'))


def test_no_plaintext():
    r = AgentRegistry()
    t = r.issue('gemini')
    assert t.encode() not in r._entries.values()
