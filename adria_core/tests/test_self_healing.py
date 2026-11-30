import os
import sys
from datetime import datetime, timedelta, timezone
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from self_healing import plan_repairs

NOW = datetime(2026, 11, 30, tzinfo=timezone.utc)
P = [{'cle': 'core_ia', 'niveau': 'surveiller', 'texte': 'untrusted'}]
H = timedelta(hours=1)

def test_persistent_read_only():
    r = plan_repairs([(NOW-H,P),(NOW,P)], NOW)[0]
    assert r['etat'] == 'persistant' and not r['execution'] and r['autorisation_requise']
    assert 'untrusted' not in str(r)

@pytest.mark.parametrize('samples', [[(NOW,P)], [(NOW,P),(NOW,P)], [(NOW-H,P),(NOW-H/2,[]),(NOW,P)]])
def test_unconfirmed(samples):
    assert plan_repairs(samples,NOW)[0]['etat'] == 'a_verifier'

@pytest.mark.parametrize('samples', [[(NOW-30*H,P)], [(NOW+H,P)], [(NOW.replace(tzinfo=None),P)], [(NOW,[{'cle':'alarm','niveau':'probleme'}])], [(NOW,P),(NOW,[])]])
def test_reject(samples):
    assert plan_repairs(samples,NOW) == []

def test_naive_now():
    with pytest.raises(ValueError):
        plan_repairs([],NOW.replace(tzinfo=None))
