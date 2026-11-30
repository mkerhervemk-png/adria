import asyncio
import pytest
from ai_council import consult

class Router:
    def __init__(self): self.calls = []
    async def demander(self, prompt, **kw):
        p = kw['seulement']; self.calls.append(p)
        return {'ok': True, 'moteur': p, 'data': 'advice'}

def test_disabled_and_private():
    r = Router()
    assert asyncio.run(consult(r, 'x', ['openai'], enabled=True)) == []
    assert asyncio.run(consult(r, 'x', ['openai'], cloud_allowed=True)) == []
    assert not r.calls

def test_bounded_distinct_advisors():
    r = Router()
    out = asyncio.run(consult(r, 'x', ['openai','openai','copilot','claude'], enabled=True, cloud_allowed=True))
    assert r.calls == ['openai','copilot']
    assert all(x['trusted'] is False for x in out)

def test_invalid_budget():
    with pytest.raises(ValueError):
        asyncio.run(consult(Router(), 'x', ['openai'], enabled=True, cloud_allowed=True, max_calls=4))

def test_no_fallback_identity():
    class Wrong(Router):
        async def demander(self, *a, **kw): return {'ok': True, 'moteur': 'claude', 'data': 'x'}
    assert asyncio.run(consult(Wrong(), 'x', ['openai'], enabled=True, cloud_allowed=True)) == []

def test_lite_alias_deduplicated():
    r = Router()
    asyncio.run(consult(r, 'x', ['lite', 'gemini_lite', 'openai'], enabled=True, cloud_allowed=True))
    assert r.calls == ['gemini_lite', 'openai']

def test_malformed_provider_response():
    class Broken(Router):
        async def demander(self, *a, **kw): return None
    assert asyncio.run(consult(Broken(), 'x', ['openai'], enabled=True, cloud_allowed=True)) == []
