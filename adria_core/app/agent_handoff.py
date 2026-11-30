"""Persistent, authenticated handoff notes. Notes never grant execution rights."""
import sqlite3
from contextlib import closing


class AgentHandoff:
    def __init__(self, database, registry, evolution, participants):
        self.database = database
        self.registry = registry
        self.evolution = evolution
        self.participants = frozenset(participants)
        with closing(sqlite3.connect(database)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS handoffs (seq INTEGER PRIMARY KEY, mission TEXT NOT NULL, agent TEXT NOT NULL, digest TEXT NOT NULL, note TEXT NOT NULL)')

    def _authorize(self, agent, token):
        self.registry.authenticate(agent, token)
        if agent not in self.participants:
            raise PermissionError('participant not authorized')

    def append(self, agent, token, mission, digest, note):
        self._authorize(agent, token)
        if not isinstance(note, str) or not note.strip() or len(note) > 4000:
            raise ValueError('invalid note')
        current = self.evolution.status(mission)
        if not digest or current['digest'] != digest or current['status'] == 'stale':
            raise ValueError('stale or missing proposal')
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute('INSERT INTO handoffs(mission,agent,digest,note) VALUES (?,?,?,?)', (mission, agent, digest, note))

    def read(self, agent, token, mission):
        self._authorize(agent, token)
        current = self.evolution.status(mission)
        with closing(sqlite3.connect(self.database)) as db:
            rows = db.execute('SELECT seq,agent,digest,note FROM handoffs WHERE mission=? ORDER BY seq DESC LIMIT 100', (mission,)).fetchall()
        return {'mission': mission, 'notes': [dict(seq=s, agent=a, digest=d, note=n, stale=d != current['digest'] or current['status']=='stale') for s,a,d,n in reversed(rows)], 'deployment_authorized': False}
