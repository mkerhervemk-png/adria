import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import pytest
from agent_bridge import validate_proposal


def proposal(**kw):
    return dict({'agent':'gemini','base_commit':'a'*40,'paths':['adria_core/app/monde.py']}, **kw)


def test_valid():
    assert validate_proposal(proposal(), {'gemini':'propose'})['status'] == 'review_required'


@pytest.mark.parametrize('path', ['../secret.py','adria_core/app/../guardian.py','adria_core/app/guardian.py','adria_core/app/agent_bridge.py','adria_core/app/confidentialite.py','.github/workflows/test.py','adria_core/app/.secret.py'])
def test_reject_paths(path):
    with pytest.raises((ValueError, PermissionError)):
        validate_proposal(proposal(paths=[path]), {'gemini':'propose'})


def test_revoked():
    with pytest.raises(PermissionError):
        validate_proposal(proposal(), {})


def test_invalid_commit():
    with pytest.raises(ValueError):
        validate_proposal(proposal(base_commit='main'), {'gemini':'propose'})
