import os
import sys
from datetime import datetime, timedelta, timezone
from dataclasses import replace
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from proactive_intelligence import Candidate, briefing

NOW = datetime(2026, 11, 30, 22, tzinfo=timezone.utc)
H = timedelta(hours=1)
C = Candidate('a', 'agenda', 'Prepare tomorrow', NOW-H, NOW-H, NOW+H)

def test_owner_and_no_dispatch():
    r = briefing('a', [C, replace(C, owner='b')], NOW)
    assert r['suggestions'] == (C,)
    assert r['quiet_hours'] and r['dispatch'] is False

@pytest.mark.parametrize('changes', [{'observed': NOW-25*H}, {'observed': NOW+H}, {'due': NOW+H}, {'expires': NOW}, {'observed': NOW.replace(tzinfo=None)}, {'text': ''}])
def test_invalid_candidates(changes):
    assert not briefing('a', [replace(C, **changes)], NOW)['suggestions']

def test_dedup_latest():
    newer = replace(C, observed=NOW, text='updated')
    assert briefing('a', [C, newer], NOW)['suggestions'] == (newer,)

def test_limit_and_order():
    earlier = replace(C, key='other', due=NOW-2*H)
    assert briefing('a', [C, earlier], NOW, limit=1)['suggestions'] == (earlier,)

def test_invalid_owner():
    with pytest.raises(ValueError):
        briefing('', [C], NOW)
