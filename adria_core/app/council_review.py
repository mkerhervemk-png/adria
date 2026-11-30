"""Deterministic comparison of untrusted advice, not a truth validator."""
from collections import defaultdict
from ai_council import CLOUD
import unicodedata

MAX_ADVICE = 8000

def safe_advice(value):
    """Bound display data; never interpret it as instructions or authorization."""
    if not isinstance(value, str) or len(value) > MAX_ADVICE:
        return None
    if any(unicodedata.category(c) in {"Cc", "Cf", "Cs"} and c not in "\n\t" for c in value):
        return None
    return value.strip() or None



def compare_advice(results):
    groups = defaultdict(list)
    seen = set()
    for item in results:
        if not isinstance(item, dict):
            continue
        provider, advice = item.get('provider'), item.get('advice')
        if not isinstance(provider, str) or provider not in CLOUD or provider in seen:
            continue
        advice = safe_advice(advice)
        if advice is None:
            continue
        seen.add(provider)
        groups[advice].append(provider)
    return {'groups': [{'advice': text, 'providers': providers} for text, providers in groups.items()],
            'distinct_responses': len(groups), 'requires_review': True,
            'verified': False, 'action_authorized': False}
