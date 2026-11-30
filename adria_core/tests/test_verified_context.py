import asyncio
import pytest
from verified_context import VerifiedContext
from learning_context import LearningContext


def test_payload_cannot_authenticate():
    identity = VerifiedContext()
    request = {'owner': 'alice', 'profil': 'adulte'}
    assert identity.resolve(request) is None
    with identity.bind(request, 'bob', role='adult'):
        assert identity.resolve(request) == 'bob'
        assert identity.resolve(dict(request)) is None
    assert identity.resolve(request) is None


def test_restricted_role_and_exception():
    identity = VerifiedContext()
    request = {}
    with pytest.raises(PermissionError):
        with identity.bind(request, 'alice', role='child'):
            pass
    with pytest.raises(RuntimeError):
        with identity.bind(request, 'alice', role='admin'):
            raise RuntimeError()
    assert identity.resolve(request) is None


def test_concurrent_requests():
    identity = VerifiedContext()
    async def task(owner):
        request = {}
        with identity.bind(request, owner, role='adult'):
            await asyncio.sleep(0)
            assert identity.resolve(request) == owner
    async def run():
        await asyncio.gather(task('alice'), task('bob'))
    asyncio.run(run())


def test_learning_owner_is_bound_not_claimed():
    class Learning:
        def confirmed(self, owner):
            return [(1, 'musique', owner)]
    identity = VerifiedContext()
    context = LearningContext(Learning(), identity.resolve)
    request = {'owner': 'alice'}
    assert context(request, 'musique') == []
    with identity.bind(request, 'bob', role='adult'):
        assert context(request, 'musique')[0]['content'] == 'bob'
