import pytest
from agent_handoff import AgentHandoff
from agent_registry import AgentRegistry

class Evolution:
    digest = 'abc'
    def status(self, mission):
        if mission != 'm':
            raise KeyError(mission)
        return {'digest': self.digest, 'status': 'review_required'}

@pytest.fixture
def setup(tmp_path):
    r = AgentRegistry()
    a,b,c = [r.issue(x) for x in ('claude','copilot','other')]
    e = Evolution()
    path = tmp_path/'handoff.db'
    return AgentHandoff(path,r,e,['claude','copilot']),r,e,path,a,b,c

def test_restart(setup):
    h,r,e,p,a,b,c = setup
    h.append('claude',a,'m','abc','tests pending')
    result = AgentHandoff(p,r,e,['claude','copilot']).read('copilot',b,'m')
    assert result['notes'][0]['note']=='tests pending'
    assert result['deployment_authorized'] is False

def test_permissions(setup):
    h,r,e,p,a,b,c = setup
    with pytest.raises(PermissionError): h.read('other',c,'m')
    with pytest.raises(PermissionError): h.append('claude',b,'m','abc','note')
    r.revoke('claude')
    with pytest.raises(PermissionError): h.read('claude',a,'m')

def test_stale(setup):
    h,r,e,p,a,b,c = setup
    h.append('claude',a,'m','abc','old')
    e.digest='new'
    assert h.read('copilot',b,'m')['notes'][0]['stale']
    with pytest.raises(ValueError): h.append('copilot',b,'m','abc','old')
