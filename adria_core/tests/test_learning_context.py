from test_self_learning import learning
from learning_context import LearningContext


def test_confirmed_only(learning):
    a = learning.observe('a', 'preference', 'chocolat', 'human')
    learning.observe('a', 'preference', 'chocolat noir', 'guess', hypothesis=True)
    b = learning.transition('a', a, 'confirmed', 'human', human_verified=True)
    ctx = LearningContext(learning, lambda request: 'a')
    assert [r['event'] for r in ctx({}, 'chocolat')] == [b]
    learning.transition('a', b, 'revoked', 'human', human_verified=True)
    assert ctx({}, 'chocolat') == []


def test_no_identity(learning):
    ctx = LearningContext(learning, lambda request: None)
    assert ctx({'owner': 'a', 'qui': 'a'}, 'chocolat') == []


def test_owner_and_relevance(learning):
    for owner in ('a', 'b'):
        a = learning.observe(owner, 'preference', 'chocolat ' + owner, 'human')
        learning.transition(owner, a, 'confirmed', 'human', human_verified=True)
    ctx = LearningContext(learning, lambda request: 'a')
    assert [r['content'] for r in ctx({'owner': 'b'}, 'chocolat')] == ['chocolat a']
    assert ctx({}, 'voiture') == []
