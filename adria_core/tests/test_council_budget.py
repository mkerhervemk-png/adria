import asyncio
from concurrent.futures import ThreadPoolExecutor
from council_budget import CouncilBudget
from ai_council import consult

def test_persistent_global_and_provider(tmp_path):
    p = tmp_path / 'budget.db'
    limits = {'openai': (10, 20), 'claude': (10, 20)}
    b = CouncilBudget(p, limits, (15, 30))
    assert b.reserve('openai', 10)
    assert not b.reserve('openai', 1)
    b = CouncilBudget(p, limits, (15, 30))
    assert b.reserve('claude', 5)
    assert not b.reserve('claude', 1)
    assert not b.reserve('unknown', 1)

def test_concurrent(tmp_path):
    b = CouncilBudget(tmp_path/'b.db', {'openai': (10, 10)}, (10, 10))
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(lambda _: b.reserve('openai', 3), range(8))) == 3

def test_council_denial(tmp_path):
    class Router:
        async def demander(self, *a, **kw):
            raise AssertionError('must not call')
    b = CouncilBudget(tmp_path/'b.db', {}, (0, 0))
    assert asyncio.run(consult(Router(), 'x', ['openai'], enabled=True, cloud_allowed=True, budget=b, estimates={'openai': 1})) == []

def test_invalid_amount(tmp_path):
    b = CouncilBudget(tmp_path/'b.db', {'openai': (10, 10)}, (10, 10))
    for amount in (None, True, 0, -1, 1.5):
        assert not b.reserve('openai', amount)
