from datetime import datetime, timedelta, timezone
from proactive_context import ProactiveContext
from proactive_intelligence import Candidate

NOW = datetime(2026, 11, 30, 10, tzinfo=timezone.utc)

def candidate(owner, text, age=1):
    return Candidate(owner, text, text, NOW-timedelta(hours=age), NOW, NOW+timedelta(hours=1))

def test_scope_and_freshness():
    ctx = ProactiveContext(lambda r: 'a', lambda o: [candidate('a','ok'), candidate('b','private'), candidate('a','old',25)])
    assert [x['text'] for x in ctx({'owner':'b'}, 'mes rappels', NOW)] == ['ok']

def test_no_identity_no_source():
    def forbidden(owner):
        raise AssertionError('source accessed')
    assert ProactiveContext(lambda r: None, forbidden)({'owner':'a'}, 'briefing', NOW) == []

def test_no_implicit_briefing():
    def forbidden(request):
        raise AssertionError('identity accessed')
    assert ProactiveContext(forbidden, forbidden)({}, 'bonjour', NOW) == []
