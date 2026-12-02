from datetime import datetime, timedelta, timezone
from omega_intelligence import update_diagnostics

NOW = datetime(2026, 11, 30, tzinfo=timezone.utc)
def sample(t, **extra):
    return dict(quand=t.isoformat(), points=[dict(cle='core_ia', niveau='probleme', texte='private')], **extra)

def test_persistent_and_sanitized():
    h, a = update_diagnostics([], sample(NOW-timedelta(hours=1)), NOW)
    h, a = update_diagnostics(h, sample(NOW), NOW)
    assert a[0]['etat']=='persistant' and not a[0]['execution']
    assert 'private' not in str(h)

def test_trial_does_not_mutate():
    h = [sample(NOW)]
    assert update_diagnostics(h, sample(NOW, essai=True), NOW)==(h, [])

def test_expired_and_invalid():
    h, a = update_diagnostics([None, sample(NOW-timedelta(days=3))], sample(NOW), NOW)
    assert len(h)==1 and a[0]['etat']=='a_verifier'
