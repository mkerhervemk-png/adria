import pytest
from agent_registry import AgentRegistry
from development_sandbox import DevelopmentSandbox
from agent_collaboration import AgentCollaboration

@pytest.fixture
def setup(tmp_path):
    r = AgentRegistry()
    tokens = {a:r.issue(a) for a in ('gemini','claude','copilot','other')}
    b = DevelopmentSandbox(tmp_path,r,'a'*40)
    p = 'adria_core/app/example.py'
    m = b.stage('gemini',tokens['gemini'],dict(agent='gemini',base_commit='a'*40,paths=[p]),{p:b'pass'})
    return AgentCollaboration(b, ['gemini','claude','copilot']), tokens, m['id'], tmp_path/m['id']/'payload'/p

def test_review(setup):
    c,t,i,_ = setup
    result = c.review('claude',t['claude'],i,'approve')
    assert result['status']=='peer_reviewed' and not result['deployment_authorized']
    assert c.review('copilot',t['copilot'],i,'reject')['status']=='changes_requested'

@pytest.mark.parametrize('agent,wrong', [('gemini',False),('other',False),('claude',True)])
def test_denied(setup,agent,wrong):
    c,t,i,_ = setup
    with pytest.raises(PermissionError): c.review(agent,'bad' if wrong else t[agent],i,'approve')

def test_tamper(setup):
    c,t,i,p = setup
    c.review('claude',t['claude'],i,'approve')
    p.write_bytes(b'changed')
    with pytest.raises(ValueError): c.status(i)

def test_revoke(setup):
    c,t,i,_ = setup
    c.sandbox.registry.revoke('claude')
    with pytest.raises(PermissionError): c.review('claude',t['claude'],i,'approve')

def test_invalid_id(setup):
    c,t,i,_ = setup
    with pytest.raises(ValueError): c.status('../outside')

def test_reissue_does_not_restore_old_approval(setup):
    c,t,i,_ = setup
    c.review('claude',t['claude'],i,'approve')
    c.sandbox.registry.revoke('claude')
    new = c.sandbox.registry.issue('claude')
    assert c.status(i)['status'] == 'review_required'
    assert c.review('claude',new,i,'approve')['status'] == 'peer_reviewed'

@pytest.mark.parametrize('name', ['agent_handoff.py','council_budget.py','hybrid_privacy.py','main.py','brain.py','mcp.py','routeur.py','backup_runtime.py'])
def test_protected_paths(setup,name):
    c,t,_,_ = setup
    path = 'adria_core/app/'+name
    with pytest.raises(PermissionError):
        c.sandbox.stage('gemini',t['gemini'],dict(agent='gemini',base_commit='a'*40,paths=[path]),{path:b'pass'})
