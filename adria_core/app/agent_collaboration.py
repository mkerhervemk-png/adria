"""Authenticated peer review of inert proposals; never authorizes execution."""
import hashlib
import json
import re
import threading
from agent_bridge import validate_proposal
from development_sandbox import MAX_FILE, MAX_TOTAL


class AgentCollaboration:
    def __init__(self, sandbox, reviewers):
        self.sandbox = sandbox
        self.reviewers = frozenset(reviewers)
        self._reviews = {}
        self._lock = threading.RLock()

    def _snapshot(self, ident):
        if not isinstance(ident, str) or not re.fullmatch('[a-f0-9]{32}', ident):
            raise ValueError('invalid proposal id')
        root = self.sandbox.root / ident
        manifest = root / 'manifest.json'
        if root.is_symlink() or manifest.is_symlink() or manifest.stat().st_size > 65536:
            raise ValueError('unsafe manifest')
        m = json.loads(manifest.read_bytes())
        validated = validate_proposal(m, {m['agent']: 'propose'})
        if m['id'] != ident or m['base_commit'] != self.sandbox.base_commit or m['status'] != 'review_required':
            raise ValueError('invalid proposal metadata')
        if set(m['hashes']) != set(validated['paths']):
            raise ValueError('invalid hashes')
        total = 0
        for path in validated['paths']:
            f = root / 'payload' / path
            if any(p.is_symlink() for p in [f, *f.parents] if p != self.sandbox.root.parent):
                raise ValueError('unsafe payload')
            if not f.is_file() or f.stat().st_size > MAX_FILE:
                raise ValueError('invalid payload')
            content = f.read_bytes()
            total += len(content)
            if total > MAX_TOTAL or hashlib.sha256(content).hexdigest() != m['hashes'][path]:
                raise ValueError('payload integrity failure')
        return m, hashlib.sha256(json.dumps(m, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

    def review(self, agent, token, ident, decision, note=''):
        generation = self.sandbox.registry.authenticate(agent, token)
        if agent not in self.reviewers:
            raise PermissionError('reviewer not authorized')
        if decision not in ('approve', 'reject') or not isinstance(note, str) or len(note) > 2000:
            raise ValueError('invalid review')
        with self._lock:
            m, digest = self._snapshot(ident)
            if m['agent'] == agent:
                raise PermissionError('self review forbidden')
            self._reviews.setdefault(ident, {})[agent] = (digest, decision, note, generation)
            return self.status(ident)

    def status(self, ident):
        with self._lock:
            _, digest = self._snapshot(ident)
            reviews = {a: r[1] for a, r in self._reviews.get(ident, {}).items() if r[0] == digest and a in self.reviewers and self.sandbox.registry.generation(a) == r[3]}
            return {'id': ident, 'digest': digest, 'reviews': reviews,
                    'status': 'changes_requested' if 'reject' in reviews.values() else 'peer_reviewed' if 'approve' in reviews.values() else 'review_required',
                    'deployment_authorized': False}
