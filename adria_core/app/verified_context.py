"""Request-local identity binding, only for independently authenticated ingress.
Never derive identity from event payloads. No network authentication is supplied here.
"""
from contextvars import ContextVar
from contextlib import contextmanager


class VerifiedContext:
    def __init__(self):
        self._binding = ContextVar('adria_verified_context', default=None)

    @contextmanager
    def bind(self, request, owner, *, role):
        if not isinstance(request, dict) or not isinstance(owner, str) or not owner.strip() or len(owner) > 200 or role not in ('adult', 'admin'):
            raise PermissionError('invalid verified identity')
        token = self._binding.set((request, owner.strip()))
        try:
            yield
        finally:
            self._binding.reset(token)

    def resolve(self, request):
        binding = self._binding.get()
        return binding[1] if binding is not None and binding[0] is request else None
