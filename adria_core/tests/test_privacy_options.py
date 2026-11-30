import pytest
import confidentialite as cf

@pytest.mark.parametrize('key,profile', [('memoire_sources_enfant',cf.ENFANT),('memoire_sources_inconnu',cf.INCONNU)])
def test_empty_strict_and_legacy(key,profile):
    def policy(opts):
        value=cf.sources_configurees(opts,key)
        return cf.Politique(None, **{('sources_enfant' if profile==cf.ENFANT else 'sources_inconnu'):value})
    assert policy({key:[]}).peut_lire(profile,'menus')
    assert not policy({key:[], 'memoire_listes_strictes':True}).peut_lire(profile,'menus')
    assert policy({key:['menus'], 'memoire_listes_strictes':True}).peut_lire(profile,'menus')
    assert not policy({key:'menus'}).peut_lire(profile,'menus')
    assert not policy({key:[None]}).peut_lire(profile,'menus')
