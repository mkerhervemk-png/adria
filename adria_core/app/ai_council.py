"""Opt-in advisory council. Never executes actions or merges untrusted advice."""
import asyncio
from omega_router import Deadline

CLOUD = frozenset({'gemini', 'gemini_lite', 'claude', 'openai', 'copilot'})

async def consult(router, prompt, providers, *, enabled=False, cloud_allowed=False,
                  max_calls=2, seconds=30, budget=None, estimates=None):
    if enabled is not True or cloud_allowed is not True:
        return []
    if type(max_calls) is not int or not 1 <= max_calls <= 3:
        raise ValueError('invalid call limit')
    if not isinstance(prompt, str) or not prompt.strip():
        return []
    deadline = Deadline(seconds)
    results = []
    normalized = ('gemini_lite' if p == 'lite' else p for p in providers if isinstance(p, str))
    selected = list(dict.fromkeys(p for p in normalized if p in CLOUD))[:max_calls]
    for provider in selected:
        if not deadline.remaining():
            break
        if budget is not None:
            try:
                if not budget.reserve(provider, (estimates or {}).get(provider)):
                    continue
            except Exception:
                continue
        try:
            result = await deadline.call(lambda: router.demander(
                prompt, profondeur='profond', tache='omega_council', seulement=provider),
                deadline.remaining())
        except Exception:
            continue
        if isinstance(result, dict) and result.get('ok') is True and result.get('moteur') == provider and isinstance(result.get('data'), str):
            results.append({'provider': provider, 'advice': result['data'], 'trusted': False})
    return results
