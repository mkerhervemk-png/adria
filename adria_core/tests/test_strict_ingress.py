from strict_ingress import prepare_event


def test_legacy_unchanged():
    request = {'question': 'bonjour', 'voix': True}
    assert prepare_event(request) is request


def test_strict_denies_all_unverified_events():
    for voice in (True, False, 'false', None):
        assert prepare_event({'voix': voice, 'profil': 'adulte', 'verified': True}, strict=True) is None


def test_invalid_payload():
    for value in (None, [], 'hello'):
        assert prepare_event(value) is None
