"""Explicit trusted adapter for advisory consultations; no household context."""
from ai_council import consult
from council_review import compare_advice
from hybrid_privacy import local_required


class CouncilContext:
    def __init__(self, authorize_public, budget, estimates, providers):
        self.authorize_public = authorize_public
        self.budget = budget
        self.estimates = dict(estimates)
        self.providers = tuple(providers)

    async def review(self, router, data, observations, seconds):
        if self.budget is None or local_required(data, observations) or seconds <= 0:
            return None
        # Trusted adapter must supply a separately approved public prompt, never
        # the raw household question or the brain's memory/tool observations.
        prompt = self.authorize_public(data)
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 600:
            return None
        results = await consult(router, prompt, self.providers, enabled=True,
                                cloud_allowed=True, budget=self.budget,
                                estimates=self.estimates, seconds=min(seconds, 10))
        return compare_advice(results) if results else None
