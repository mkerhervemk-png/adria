from test_omega_openai import HA
from test_routeur import lancer
from routeur import Routeur

class CopilotHA(HA):
    async def ai_task(self, entite, prompt, tache):
        if entite == 'ai_task.adria_copilot':
            return await self._rep('copilot', prompt)
        return await super().ai_task(entite, prompt, tache)

def test_copilot_opt_in():
    ha = CopilotHA({'copilot':'Bonjour'}, {'input_boolean.adria_copilot_actif':'on','ai_task.adria_copilot':'ready'})
    assert lancer(Routeur(ha).demander('Q','profond'))['moteur'] == 'copilot'

def test_copilot_disabled():
    ha = CopilotHA({'copilot':'Bonjour'})
    assert not lancer(Routeur(ha).demander('Q', seulement='copilot'))['ok']
    assert not ha.appels

def test_copilot_local_only():
    ha = CopilotHA({'copilot':'Bonjour','ollama':'Local'}, {'input_boolean.adria_copilot_actif':'on','ai_task.adria_copilot':'ready'})
    assert lancer(Routeur(ha).demander('Q','profond',local_uniquement=True))['moteur'] == 'ollama'
    assert [m for m,_ in ha.appels] == ['ollama']
