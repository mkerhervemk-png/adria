"""Optional trusted voice ingress. Never trusts identity or routing from event data."""
from datetime import datetime, timezone


class VoiceContext:
    def __init__(self, gateway, resolve):
        self.gateway = gateway
        self.resolve = resolve

    def prepare(self, request):
        try:
            trusted = self.resolve(request)
            if not isinstance(trusted, dict):
                return None
            plan = self.gateway.plan(event_id=trusted['event_id'], device=trusted['device'],
                occurred=trusted['occurred'], now=datetime.now(timezone.utc),
                profile=trusted.get('profile', 'inconnu'),
                identity_verified=trusted.get('identity_verified', False),
                silent=trusted.get('silent', True), private=trusted.get('private', True))
            if plan is None:
                return None
            # Shared speakers never receive personalized memory or privileged context.
            return {'question': str(request.get('question') or '')[:600],
                    'req_id': request.get('req_id', ''), 'voix': True, 'profil': 'inconnu'}
        except Exception:
            return None
