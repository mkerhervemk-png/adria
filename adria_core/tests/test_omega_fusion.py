import pytest
from agent_registry import AgentRegistry
from development_sandbox import DevelopmentSandbox
from agent_collaboration import AgentCollaboration
from continuous_evolution import ContinuousEvolution


def test_full_evolution_cycle(tmp_path):
    registry = AgentRegistry()
    author = registry.issue('gemini')
    reviewer = registry.issue('claude')
    sandbox = DevelopmentSandbox(tmp_path, registry, 'a'*40)
    collaboration = AgentCollaboration(sandbox, ['claude'])
    ledger = ContinuousEvolution(tmp_path/'ledger.db', collaboration)
    request = ledger.request('Add skill')
    path = 'adria_core/app/example.py'
    proposal = sandbox.stage('gemini', author, dict(agent='gemini', base_commit='a'*40, paths=[path]), {path:b'pass'})
    ledger.attach(request, proposal['id'])
    assert ledger.status(request)['status'] == 'review_required'
    review = collaboration.review('claude', reviewer, proposal['id'], 'approve')
    ledger.record_test_evidence(request, review['digest'], 'local test report')
    assert ledger.status(request)['status'] == 'evidence_recorded_pending_validation'
    assert not ledger.status(request)['deployment_authorized']
    registry.revoke('claude')
    assert ledger.status(request)['status'] == 'review_required'
    (tmp_path/proposal['id']/'payload'/path).write_bytes(b'changed')
    with pytest.raises(ValueError): ledger.status(request)
