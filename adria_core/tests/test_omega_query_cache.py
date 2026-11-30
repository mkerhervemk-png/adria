import asyncio
import sqlite3
from types import SimpleNamespace
from unittest.mock import AsyncMock
from sens import Sens


def make():
    s = Sens(SimpleNamespace(db=sqlite3.connect(':memory:')), 'http://local')
    s.vecteurs = AsyncMock(return_value=[[1., 2.]])
    return s


def test_repeat_and_model_change():
    async def run():
        s = make()
        a, b = await asyncio.gather(s._query_vector('test', 1), s._query_vector('test', 1))
        assert a == b and s.vecteurs.await_count == 1
        a[0] = 99
        assert await s._query_vector('test', 1) == [1., 2.]
        s.modele = 'other'
        await s._query_vector('test', 1)
        assert s.vecteurs.await_count == 2
    asyncio.run(run())


def test_bounded_and_expired():
    async def run():
        s = make()
        for i in range(33):
            await s._query_vector(str(i), 1)
        assert len(s._query_cache) == 32
        key = next(reversed(s._query_cache))
        s._query_cache[key] = (-1000000000, (1., 2.))
        await s._query_vector('32', 1)
        assert s.vecteurs.await_count == 34
    asyncio.run(run())


def test_wait_budget_and_failure_not_cached():
    async def run():
        s = make()
        async with s._query_lock:
            try:
                await s._query_vector('test', .01)
            except asyncio.TimeoutError:
                pass
            else:
                assert False
        assert s.vecteurs.await_count == 0
        s.vecteurs.return_value = []
        assert await s._query_vector('test', 1) is None
        assert not s._query_cache
    asyncio.run(run())
