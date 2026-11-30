import asyncio
from datetime import datetime
from test_passe import FauxCore, P

class Partial(FauxCore):
    async def appel(self, m, chemin, d=None, delai=60):
        if chemin == '/states':
            return [{'entity_id':'calendar.ko'}, {'entity_id':'calendar.famille_2'}]
        if d and d.get('entity_id') == 'calendar.ko':
            raise RuntimeError('HTTP 500')
        return await super().appel(m, chemin, d, delai)

def test_partial_calendar():
    c = Partial()
    r = asyncio.run(P.AgentPasse(c).importer(datetime(2026,11,18,3,30)))
    assert any('calendar.ko' in e for e in r['erreurs'])
    assert not c.memoire.meta('passe_agenda_jusqu_a')
    assert c.memoire.stats()['lignes'] >= 1

def test_monde_partial():
    import monde
    class Core:
        async def appel(self, method, path, data):
            cal = data['entity_id']
            if cal == monde.CALENDRIERS[0]:
                raise RuntimeError('500')
            return {'service_response': {cal: {'events': [], 'forecast': [{'test': True}]}}}
    agent = monde.AgentMonde(Core())
    asyncio.run(agent._agendas(datetime(2026,11,18)))
    assert agent._pluie == [{'test': True}]
    assert agent._cal_quand is not None
