import asyncio
from store import Memoire
from sens import Sens, emballer


def test_batch_reads_preserve_order_and_exclusion(tmp_path):
    async def run():
        m = Memoire(str(tmp_path / 'm.db'))
        m.ajouter('private', [{'summary':'secret'}])
        m.ajouter('public', [{'summary':'second'}, {'summary':'third'}])
        s = Sens(m, 'local')
        async def vector(*args): return [1., 0.]
        s._query_vector = vector
        s.classer = lambda *args: [(1,.99),(3,.9),(2,.8)]
        sql = []
        m.db.set_trace_callback(sql.append)
        result = await s.chercher('test', 2, ['private'])
        assert [r['texte'] for r in result] == ['third','second']
        assert len([q for q in sql if 'SELECT id, source' in q]) == 1
    asyncio.run(run())


def test_matrix_model_switch_same_count(tmp_path):
    m = Memoire(str(tmp_path / 'm.db'))
    s = Sens(m, 'local', 'a')
    m.db.executemany('INSERT INTO vecteurs VALUES (?,?,?)', [(1,'a',emballer([1.,0.])),(2,'b',emballer([0.,1.]))])
    assert s._matrice()[0] == [1]
    s.modele = 'b'
    assert s._matrice()[0] == [2]


def test_index_and_query_share_embedding_lock(tmp_path):
    async def run():
        m = Memoire(str(tmp_path / 'm.db'))
        m.ajouter('public', [{'summary':'one'}])
        s = Sens(m, 'local')
        active = peak = 0
        async def embed(texts, delai=120):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(.01)
            active -= 1
            return [[1.,0.] for _ in texts]
        s.vecteurs = embed
        a,b,c = await asyncio.gather(s.indexer(pause=0), s.indexer(pause=0), s._query_vector('q',1))
        assert peak == 1 and a['ajoutes'] + b['ajoutes'] == 1 and c == [1.,0.]
    asyncio.run(run())
