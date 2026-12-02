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
    normalized = ('gemini_lite' if p == 'lite' else p for p in providers if isinstance(p, str))
    selected = list(dict.fromkeys(p for p in normalized if p in CLOUD))[:max_calls]
    async def advisor(provider):
        if not deadline.remaining():
            return None
        try:
            if budget is not None and not budget.reserve(provider, (estimates or {}).get(provider)):
                return None
            result = await deadline.call(lambda: router.demander(
                prompt, profondeur='profond', tache='omega_council', seulement=provider),
                deadline.remaining())
        except Exception:
            return None
        if (isinstance(result, dict) and result.get('ok') is True and result.get('moteur') == provider
                and isinstance(result.get('data'), str)):
            return {'provider': provider, 'advice': result['data'], 'trusted': False}
        return None

    # Start each bounded consultation in the same window. A timeout on one provider
    # must leave successful consultations available. gather preserves configured order.
    return [result for result in await asyncio.gather(*(advisor(p) for p in selected)) if result]
