"""Opt-in REST application for inert development proposals. No listener is started."""
import base64
import binascii
import asyncio
from aiohttp import web


def create_app(sandbox, collaboration, *, allowed_agents, handoff=None, mission_permissions=None):
    allowed = frozenset(allowed_agents)
    permissions = {a: frozenset(m) for a, m in (mission_permissions or {}).items()}
    if handoff is not None and handoff.registry is not sandbox.registry:
        raise ValueError("registry mismatch")
    lock = asyncio.Lock()
    app = web.Application(client_max_size=3 * 1024 * 1024)

    async def dispatch(request):
        agent = request.headers.get('X-ADRIA-Agent', '')
        auth = request.headers.get('Authorization', '')
        token = auth[7:] if auth.startswith('Bearer ') else ''
        try:
            if agent not in allowed:
                raise PermissionError()
            sandbox.registry.authenticate(agent, token)
        except PermissionError:
            return web.json_response({'error': 'unauthorized'}, status=401)
        try:
            async with lock:
                sandbox.registry.authenticate(agent, token)
                mission = request.match_info.get('mission')
                if mission is not None:
                    if mission not in permissions.get(agent, ()):
                        raise PermissionError()
                    if request.method == 'GET':
                        result = handoff.read(agent, token, mission)
                    else:
                        if request.content_type != 'application/json':
                            return web.json_response({'error': 'JSON required'}, status=415)
                        body = await request.json()
                        if not isinstance(body, dict):
                            raise ValueError()
                        handoff.append(agent, token, mission, body['digest'], body['note'])
                        result = {'recorded': True, 'deployment_authorized': False}
                    return web.json_response(result, headers={'Cache-Control': 'no-store'})
                if request.method == 'GET':
                    if request.match_info.get('ident'):
                        m, _ = collaboration._snapshot(request.match_info['ident'])
                        if m['agent'] != agent and agent not in collaboration.reviewers:
                            raise PermissionError()
                        result = collaboration.status(m['id'])
                    else:
                        result = {'version': 1, 'base_commit': sandbox.base_commit,
                                  'capabilities': ['stage', 'status'] + (['review'] if agent in collaboration.reviewers else []),
                                  'deployment_authorized': False}
                else:
                    if request.content_type != 'application/json':
                        return web.json_response({'error': 'JSON required'}, status=415)
                    body = await request.json()
                    if not isinstance(body, dict):
                        raise ValueError()
                    if request.match_info.get('ident'):
                        result = collaboration.review(agent, token, request.match_info['ident'], body['decision'], body.get('note', ''))
                    else:
                        files = body['files']
                        if not isinstance(files, dict) or len(files) > 50:
                            raise ValueError()
                        decoded = {p: base64.b64decode(v, validate=True) for p, v in files.items()}
                        result = sandbox.stage(agent, token, body['proposal'], decoded)
                return web.json_response(result, headers={'Cache-Control': 'no-store'})
        except PermissionError:
            return web.json_response({'error': 'forbidden'}, status=403)
        except FileNotFoundError:
            return web.json_response({'error': 'not found'}, status=404)
        except (ValueError, KeyError, TypeError, binascii.Error):
            return web.json_response({'error': 'invalid request'}, status=400)

    app.router.add_get('/v1/capabilities', dispatch, allow_head=False)
    app.router.add_post('/v1/proposals', dispatch)
    app.router.add_get('/v1/proposals/{ident}', dispatch, allow_head=False)
    app.router.add_post('/v1/proposals/{ident}/review', dispatch)
    if handoff is not None:
        app.router.add_get('/v1/missions/{mission}/notes', dispatch, allow_head=False)
        app.router.add_post('/v1/missions/{mission}/notes', dispatch)
    return app
