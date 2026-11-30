import asyncio
import base64
from aiohttp.test_utils import TestClient, TestServer
from agent_registry import AgentRegistry
from development_sandbox import DevelopmentSandbox
from agent_collaboration import AgentCollaboration
from universal_agent_api import create_app


def test_rest_cycle(tmp_path):
    async def run():
        reg = AgentRegistry()
        tokens = {a: reg.issue(a) for a in ('gemini', 'claude', 'other')}
        box = DevelopmentSandbox(tmp_path, reg, 'a'*40)
        review = AgentCollaboration(box, ['claude'])
        app = create_app(box, review, allowed_agents=tokens)
        def headers(a):
            return {'X-ADRIA-Agent': a, 'Authorization': 'Bearer '+tokens[a]}
        async with TestClient(TestServer(app)) as client:
            assert (await client.get('/v1/capabilities')).status == 401
            assert (await client.get('/v1/capabilities', headers=headers('gemini'))).status == 200
            path = 'adria_core/app/example.py'
            body = {'proposal': {'agent':'gemini','base_commit':'a'*40,'paths':[path]}, 'files':{path:base64.b64encode(b'pass').decode()}}
            assert (await client.post('/v1/proposals', json=body, headers=headers('other'))).status == 403
            res = await client.post('/v1/proposals', json=body, headers=headers('gemini'))
            assert res.status == 200
            url = '/v1/proposals/'+(await res.json())['id']
            assert (await client.get(url, headers=headers('other'))).status == 403
            assert (await client.post(url+'/review', json={'decision':'approve'}, headers=headers('gemini'))).status == 403
            res = await client.post(url+'/review', json={'decision':'approve'}, headers=headers('claude'))
            assert (await res.json())['deployment_authorized'] is False
            reg.revoke('claude')
            assert (await client.get(url, headers=headers('claude'))).status == 401
            assert (await (await client.get(url, headers=headers('gemini'))).json())['status'] == 'review_required'
            assert (await client.post('/v1/deploy', headers=headers('gemini'))).status == 404
    asyncio.run(run())


def test_mission_notes_scoped(tmp_path):
    from agent_handoff import AgentHandoff
    class Evolution:
        def status(self, mission):
            return {'digest': 'abc', 'status': 'review_required'}
    async def run():
        reg = AgentRegistry()
        tokens = {a: reg.issue(a) for a in ('gemini', 'claude', 'other')}
        box = DevelopmentSandbox(tmp_path, reg, 'a'*40)
        review = AgentCollaboration(box, ['claude'])
        handoff = AgentHandoff(tmp_path/'notes.db', reg, Evolution(), tokens)
        app = create_app(box, review, allowed_agents=tokens, handoff=handoff,
                         mission_permissions={'gemini':['m'], 'claude':['m']})
        def headers(a):
            return {'X-ADRIA-Agent':a, 'Authorization':'Bearer '+tokens[a]}
        async with TestClient(TestServer(app)) as client:
            url = '/v1/missions/m/notes'
            assert (await client.get(url, headers=headers('other'))).status == 403
            assert (await client.get('/v1/missions/other/notes', headers=headers('gemini'))).status == 403
            assert (await client.post(url, headers=headers('gemini'), json={'digest':'old','note':'test'})).status == 400
            assert (await client.post(url, headers=headers('gemini'), json={'digest':'abc','note':'test'})).status == 200
            res = await client.get(url, headers=headers('claude'))
            assert (await res.json())['notes'][0]['note'] == 'test'
            reg.revoke('claude')
            assert (await client.get(url, headers=headers('claude'))).status == 401
    asyncio.run(run())
