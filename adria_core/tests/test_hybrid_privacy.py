from hybrid_privacy import local_required


def test_explicit_private():
    assert local_required({'confidentiel': True}, [])
    assert local_required({'local_uniquement': True}, [])


def test_private_sources_cannot_be_overridden():
    for source in ('apprentissage_confirme', 'briefing_proactif', 'adria_memoire_perso', 'archive/memoire_perso'):
        assert local_required({'local_uniquement': False}, [{'source': source}])


def test_legacy_cloud_preserved():
    assert not local_required({}, [{'source': 'menus'}])
