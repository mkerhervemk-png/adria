import asyncio
from council_context import CouncilContext

class Router:
    def __init__(self): self.calls = []
    async def demander(self, prompt, **kw):
        self.calls.append(prompt)
        return {'ok': True, 'moteur': kw['seulement'], 'data': 'advice'}

class Budget:
    def reserve(self, provider, amount): return amount == 1

def test_requires_budget_and_public_approval():
    r = Router()
    for budget, approve in [(None, lambda d: 'public'), (Budget(), lambda d: None)]:
        c = CouncilContext(approve, budget, {'openai': 1}, ['openai'])
        assert asyncio.run(c.review(r, {}, [], 2)) is None
    assert not r.calls

def test_private_context_blocks():
    r = Router()
    c = CouncilContext(lambda d: 'public', Budget(), {'openai': 1}, ['openai'])
    assert asyncio.run(c.review(r, {'confidentiel': True}, [], 2)) is None
    assert not r.calls

def test_only_approved_prompt_and_untrusted_result():
    r = Router()
    c = CouncilContext(lambda d: 'public', Budget(), {'openai': 1}, ['openai'])
    result = asyncio.run(c.review(r, {'question': 'private'}, [], 2))
    assert r.calls == ['public']
    assert result['verified'] is False and result['action_authorized'] is False
