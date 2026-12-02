"""F07: bounded planning hints and defensive model response normalization."""
import re
import unicodedata


def planifier(question: str) -> str:
    q = unicodedata.normalize('NFKD', question.lower())
    q = ''.join(c for c in q if not unicodedata.combining(c))
    if re.search(r'\b(pourquoi|cause|diagnostic|erreur|panne)\b', q):
        return 'Identifier les faits, comparer les causes possibles, signaler les incertitudes.'
    if re.search(r'\b(comparer|compare|difference|meilleur|choisir)\b', q):
        return 'Identifier les options et criteres, comparer les preuves, expliciter les limites.'
    if re.search(r'\b(plan|organiser|preparer|etapes|comment)\b', q):
        return 'Identifier objectif et contraintes, ordonner les etapes, ne rien executer.'
    return 'Identifier la demande, rechercher les faits utiles, verifier puis repondre.'


def normaliser_reponse(value: object) -> dict:
    if not isinstance(value, dict):
        return {}
    action = value.get('action')
    if action == 'outil':
        nom = value.get('outil')
        if not isinstance(nom, str) or len(nom) > 80:
            return {}
        return {'action': 'outil', 'outil': nom,
                'args': value['args'] if isinstance(value.get('args'), dict) else {}}
    texte = value.get('reponse')
    if not isinstance(texte, str) or not texte.strip():
        return {}
    refs = value.get('preuves')
    refs = list(dict.fromkeys(r for r in refs[:32] if isinstance(r, str) and re.fullmatch(r'[MO][1-9][0-9]{0,3}', r))) if isinstance(refs, list) else []
    result = {'action': 'repondre', 'type': 'general' if value.get('type') == 'general' else 'maison',
              'reponse': texte[:4000], 'preuves': refs,
              'proposition': value.get('proposition') if isinstance(value.get('proposition'), (str, dict)) else None}
    steps = value.get('plan')
    if isinstance(steps, list):
        result['plan'] = [step.strip()[:160] for step in steps[:5]
                          if isinstance(step, str) and step.strip() and step.isprintable()]
    return result
