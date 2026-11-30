"""Pure voice routing policy. No HA service calls or identity inference."""
from datetime import datetime, timedelta
from threading import Lock


class VoiceGateway:
    def __init__(self, devices, ttl=timedelta(minutes=5), capacity=1024):
        self.devices = frozenset(devices)
        if ttl <= timedelta(0) or capacity < 1:
            raise ValueError('invalid limits')
        self.ttl, self.capacity = ttl, capacity
        self._seen = {}
        self._lock = Lock()

    def plan(self, *, event_id, device, occurred, now, profile='inconnu',
             identity_verified=False, silent=True, private=True):
        """Caller must supply trusted identity, destination and silence policy."""
        if not isinstance(event_id, str) or not event_id.strip() or len(event_id) > 128:
            return None
        if device not in self.devices or not isinstance(occurred, datetime) or not isinstance(now, datetime):
            return None
        if occurred.utcoffset() is None or now.utcoffset() is None:
            return None
        if not timedelta(0) <= now - occurred <= self.ttl or silent is not False:
            return None
        if identity_verified is not True or profile not in ('adulte', 'enfant'):
            profile = 'inconnu'
        # Private content must use a separate authenticated personal channel.
        if private is not False:
            return None
        with self._lock:
            self._seen = {k: t for k, t in self._seen.items() if now - t <= self.ttl}
            if event_id in self._seen or len(self._seen) >= self.capacity:
                return None
            self._seen[event_id] = now
        return {'device': device, 'profile': profile, 'execution': False}
