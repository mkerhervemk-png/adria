from test_routeur import FauxHA, lancer
from routeur import Routeur

class HA(FauxHA):
    async def ai_task(self, entite, prompt, tache):
        if entite == 'ai_task.adria_openai':
            return await self._rep('openai', prompt)
        return await super().ai_task(entite, prompt, tache)

def test_openai_opt_in():
    ha = HA({'openai':'Bonjour'}, {'input_boolean.adria_openai_actif':'on','ai_task.adria_openai':'ready'})
    assert lancer(Routeur(ha).demander('Q','profond'))['moteur'] == 'openai'

def test_openai_disabled():
    ha = HA({'openai':'Bonjour'})
    assert not lancer(Routeur(ha).demander('Q', seulement='openai'))['ok']
    assert not ha.appels

def test_openai_local_only():
    ha = HA({'openai':'Bonjour','ollama':'Local'}, {'input_boolean.adria_openai_actif':'on','ai_task.adria_openai':'ready'})
    assert lancer(Routeur(ha).demander('Q','profond',local_uniquement=True))['moteur'] == 'ollama'
    assert [m for m,_ in ha.appels] == ['ollama']
