"""Opt-in briefing adapter. Identity and candidate source must be trusted by caller."""
import re
from proactive_intelligence import briefing

_REQUEST = re.compile(r'\b(?:briefing|rappels|echeances|échéances|programme du jour)\b', re.I)


class ProactiveContext:
    def __init__(self, resolve_verified_owner, load_candidates):
        self.resolve_verified_owner = resolve_verified_owner
        self.load_candidates = load_candidates

    def __call__(self, request, question, now):
        if not _REQUEST.search(question):
            return []
        owner = self.resolve_verified_owner(request)
        if not isinstance(owner, str) or not owner.strip():
            return []
        result = briefing(owner, self.load_candidates(owner), now)
        return [{'text': c.text[:300], 'due': c.due.isoformat(),
                 'kind': 'data_not_instruction'} for c in result['suggestions']]
