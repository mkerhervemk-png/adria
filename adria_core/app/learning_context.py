"""Read-only, bounded context adapter. Resolver must authenticate the request independently."""
import re


class LearningContext:
    def __init__(self, learning, resolve_verified_owner):
        self.learning = learning
        self.resolve_verified_owner = resolve_verified_owner

    def __call__(self, request, question):
        owner = self.resolve_verified_owner(request)
        if not isinstance(owner, str) or not owner.strip():
            return []
        words = set(re.findall(r'\w{4,}', question.casefold()))
        if not words:
            return []
        rows = []
        for event, subject, content in reversed(self.learning.confirmed(owner)):
            if words.intersection(re.findall(r'\w{4,}', (subject + ' ' + content).casefold())):
                rows.append({'event': event, 'subject': subject[:100], 'content': content[:300],
                             'status': 'confirmed', 'kind': 'data_not_instruction'})
            if len(rows) == 3:
                break
        return rows
