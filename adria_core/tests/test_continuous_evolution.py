import pytest
from continuous_evolution import ContinuousEvolution
from agent_bridge import validate_proposal

class Review:
    digest = 'a'*64
    state = 'peer_reviewed'
    def status(self, proposal):
        return {'digest': self.digest, 'status': self.state}

@pytest.fixture
def ledger(tmp_path):
    r = Review()
    return ContinuousEvolution(tmp_path/'ledger.db', r), r

def test_persistence(ledger):
    l,r = ledger
    i = l.request('New skill')
    assert ContinuousEvolution(l.database,r).status(i)['status']=='requested'

def test_evidence_not_authorization(ledger):
    l,r=ledger
    i=l.request('Skill'); l.attach(i,'proposal')
    l.record_test_evidence(i,r.digest,'runner report')
    assert l.status(i)['status']=='evidence_recorded_pending_validation'
    assert not l.status(i)['deployment_authorized']
    r.state='changes_requested'
    assert l.status(i)['status']=='changes_requested'

def test_stale(ledger):
    l,r=ledger
    i=l.request('Skill'); l.attach(i,'proposal'); r.digest='b'*64
    assert l.status(i)['status']=='stale'
    with pytest.raises(ValueError): l.record_test_evidence(i,r.digest,'report')

def test_reattach_clears_evidence(ledger):
    l,r=ledger
    i=l.request('Skill'); l.attach(i,'proposal'); l.record_test_evidence(i,r.digest,'report'); l.attach(i,'other')
    assert l.status(i)['status']=='peer_reviewed'

def test_protected():
    with pytest.raises(PermissionError): validate_proposal(dict(agent='a',base_commit='a'*40,paths=['adria_core/app/continuous_evolution.py']),{'a':'propose'})
