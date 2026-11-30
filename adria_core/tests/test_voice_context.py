import os, sys
from datetime import datetime, timezone
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from voice_context import VoiceContext
from voice_gateway import VoiceGateway


def trusted(**kw):
    return dict(dict(event_id='x', device='echo', occurred=datetime.now(timezone.utc),
                     silent=False, private=False, identity_verified=True, profile='adulte'), **kw)


def test_shared_channel_strips_identity_and_deduplicates():
    ctx = VoiceContext(VoiceGateway(['echo']), lambda _: trusted())
    request = dict(question='bonjour', qui='admin', profil='adulte', req_id='1')
    assert ctx.prepare(request) == dict(question='bonjour', req_id='1', voix=True, profil='inconnu')
    assert ctx.prepare(request) is None


def test_fail_closed():
    for value in (None, {}, trusted(private=True), trusted(silent=True), trusted(device='other')):
        assert VoiceContext(VoiceGateway(['echo']), lambda _: value).prepare({}) is None


def test_resolver_failure():
    def fail(_):
        raise RuntimeError()
    assert VoiceContext(VoiceGateway(['echo']), fail).prepare({}) is None
