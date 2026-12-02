import os
import sys
from datetime import datetime, timedelta, timezone
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from voice_gateway import VoiceGateway

NOW = datetime(2026, 11, 30, tzinfo=timezone.utc)
BASE = dict(event_id='a', device='echo_a', occurred=NOW, now=NOW, silent=False, private=False)

def test_route_and_deduplicate():
    g = VoiceGateway(['echo_a', 'echo_b'])
    assert g.plan(**BASE) == dict(device='echo_a', profile='inconnu', execution=False)
    assert g.plan(**dict(BASE, device='echo_b')) is None

@pytest.mark.parametrize('change', [dict(device='other'), dict(silent=True), dict(silent=None), dict(private=True), dict(occurred=NOW-timedelta(minutes=6)), dict(occurred=NOW+timedelta(seconds=1)), dict(occurred=NOW.replace(tzinfo=None)), dict(event_id='')])
def test_refuse(change):
    assert VoiceGateway(['echo_a']).plan(**dict(BASE, **change)) is None

def test_identity():
    assert VoiceGateway(['echo_a']).plan(**BASE, profile='adulte')['profile'] == 'inconnu'
    assert VoiceGateway(['echo_a']).plan(**BASE, profile='enfant', identity_verified=True)['profile'] == 'enfant'

def test_capacity():
    g = VoiceGateway(['echo_a'], capacity=1)
    assert g.plan(**BASE)
    assert g.plan(**dict(BASE, event_id='b')) is None
