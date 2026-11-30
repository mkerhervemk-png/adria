from test_routeur import FauxHA, lancer
from routeur import Routeur


def test_optional_discovery_does_not_precede_primary():
    class HA(FauxHA):
        async def etat(self, e):
            if 'openai' in e or 'copilot' in e:
                raise AssertionError('optional provider queried before primary')
            return await super().etat(e)
    ha = HA({'gemini':'Bonjour'})
    assert lancer(Routeur(ha).demander('Q', 'interactif'))['moteur'] == 'gemini'


def test_optional_provider_failure_isolated():
    class HA(FauxHA):
        async def etat(self, e):
            if 'openai' in e or 'copilot' in e:
                raise RuntimeError('unavailable')
            return await super().etat(e)
    ha = HA({'ollama':'Local'})
    assert lancer(Routeur(ha).demander('Q', 'profond'))['moteur'] == 'ollama'


def test_external_error_not_exposed():
    from test_omega_openai import HA
    ha = HA({'openai': RuntimeError('private credential')}, {'input_boolean.adria_openai_actif':'on','ai_task.adria_openai':'ready'})
    result = lancer(Routeur(ha).demander('Q', seulement='openai'))
    assert not result['ok'] and 'private credential' not in str(result)
