import os
import sys
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from cognitive_engine import planifier, normaliser_reponse

@pytest.mark.parametrize('q, attendu', [('Pourquoi cette panne ?', 'causes'), ('Comparer deux options', 'criteres'), ('Comment organiser demain ?', 'etapes'), ('Bonjour', 'faits')])
def test_plan(q, attendu):
    assert attendu in planifier(q)

@pytest.mark.parametrize('value', [None, [], 42, {'reponse': []}, {'action': 'outil', 'outil': []}])
def test_invalid(value):
    assert normaliser_reponse(value) == {}

def test_refs():
    r = normaliser_reponse({'reponse': 'test', 'preuves': ['M1', 'M1', {}, 'O2', 'fake'], 'type': 'other'})
    assert r['preuves'] == ['M1', 'O2'] and r['type'] == 'maison'

def test_bad_refs():
    assert normaliser_reponse({'reponse': 'test', 'preuves': 42})['preuves'] == []
