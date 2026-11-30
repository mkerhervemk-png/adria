"""Local credential registry; no network listener or deployment permission."""
import hashlib
import hmac
import secrets
import threading
from agent_bridge import AGENT_ID, validate_proposal


class AgentRegistry:
    """Trusted host owns this in-memory registry. Credentials expire on restart."""
    def __init__(self):
        self._entries = {}
        self._generations = {}
        self._lock = threading.RLock()

    def issue(self, agent):
        if not isinstance(agent, str) or not AGENT_ID.fullmatch(agent):
            raise ValueError('invalid agent')
        with self._lock:
            if agent in self._entries:
                raise ValueError('agent already registered')
            token = secrets.token_urlsafe(32)
            self._entries[agent] = hashlib.sha256(token.encode()).digest()
            self._generations[agent] = secrets.token_hex(16)
            return token

    def revoke(self, agent):
        with self._lock:
            self._entries.pop(agent, None)
            self._generations.pop(agent, None)

    def is_active(self, agent):
        with self._lock:
            return agent in self._entries

    def generation(self, agent):
        with self._lock:
            return self._generations.get(agent)

    def authenticate(self, agent, token):
        with self._lock:
            if not isinstance(agent, str) or not isinstance(token, str) or len(token) > 128:
                raise PermissionError('invalid credentials')
            expected = self._entries.get(agent)
            if expected is None or not hmac.compare_digest(expected, hashlib.sha256(token.encode()).digest()):
                raise PermissionError('invalid credentials')
            return self._generations[agent]

    def submit(self, agent, token, proposal):
        with self._lock:
            self.authenticate(agent, token)
            if not isinstance(proposal, dict) or proposal.get('agent') != agent:
                raise PermissionError('identity mismatch')
            return validate_proposal(proposal, {agent: 'propose'})
