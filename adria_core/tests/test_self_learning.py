import os
import sys
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from self_learning import SelfLearning

@pytest.fixture
def learning(tmp_path):
    obj = SelfLearning(tmp_path / 'learning.db')
    yield obj
    obj.close()

def test_lifecycle(learning):
    i = learning.observe('a', 'preference', 'tea', 'statement', hypothesis=True)
    assert learning.confirmed('a') == []
    j = learning.transition('a', i, 'confirmed', 'human', human_verified=True)
    assert learning.confirmed('a') == [(j, 'preference', 'tea')]
    learning.transition('a', j, 'revoked', 'correction', human_verified=True)
    assert learning.confirmed('a') == []
    assert learning.db.execute('SELECT count(*) FROM learning_events').fetchone()[0] == 3

def test_no_self_confirmation(learning):
    i = learning.observe('a', 'x', 'y', 'model')
    with pytest.raises(PermissionError):
        learning.transition('a', i, 'confirmed', 'model')

def test_isolation(learning):
    i = learning.observe('a', 'x', 'y', 'source')
    with pytest.raises(PermissionError):
        learning.transition('b', i, 'confirmed', 'human', human_verified=True)
    learning.transition('a', i, 'confirmed', 'human', human_verified=True)
    assert learning.confirmed('b') == []

def test_stale(learning):
    i = learning.observe('a', 'x', 'y', 'source')
    learning.transition('a', i, 'revoked', 'human', human_verified=True)
    with pytest.raises(PermissionError):
        learning.transition('a', i, 'confirmed', 'human', human_verified=True)

def test_persistence(tmp_path):
    path = tmp_path / 'db'
    a = SelfLearning(path)
    i = a.observe('a', 'x', 'y', 'source')
    a.transition('a', i, 'confirmed', 'human', human_verified=True)
    a.close()
    b = SelfLearning(path)
    assert len(b.confirmed('a')) == 1
    b.close()

def test_empty(learning):
    with pytest.raises(ValueError):
        learning.observe('a', 'x', 'y', '')
