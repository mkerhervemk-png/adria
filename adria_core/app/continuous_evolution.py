"""Local evolution ledger. Trusted host only; no deployment or code execution."""
import sqlite3
import uuid
from contextlib import closing


class ContinuousEvolution:
    def __init__(self, database, collaboration):
        self.database = database
        self.collaboration = collaboration
        with closing(sqlite3.connect(database)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS evolution_requests (id TEXT PRIMARY KEY, description TEXT NOT NULL, proposal TEXT, digest TEXT, evidence TEXT)')

    def request(self, description):
        if not isinstance(description, str) or not description.strip() or len(description) > 4000:
            raise ValueError('invalid request')
        ident = uuid.uuid4().hex
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute('INSERT INTO evolution_requests (id, description) VALUES (?, ?)', (ident, description))
        return ident

    def attach(self, ident, proposal):
        snapshot = self.collaboration.status(proposal)
        with closing(sqlite3.connect(self.database)) as db, db:
            result = db.execute('UPDATE evolution_requests SET proposal=?, digest=?, evidence=NULL WHERE id=?', (proposal, snapshot['digest'], ident))
            if result.rowcount != 1:
                raise KeyError(ident)

    def record_test_evidence(self, ident, digest, evidence):
        # Only a trusted test runner may call this method; evidence is not verified here.
        if not isinstance(evidence, str) or not evidence.strip() or len(evidence) > 2000:
            raise ValueError('invalid evidence')
        with closing(sqlite3.connect(self.database)) as db, db:
            result = db.execute('UPDATE evolution_requests SET evidence=? WHERE id=? AND digest=?', (evidence, ident, digest))
            if result.rowcount != 1:
                raise ValueError('unknown request or stale digest')

    def status(self, ident):
        with closing(sqlite3.connect(self.database)) as db:
            row = db.execute('SELECT description, proposal, digest, evidence FROM evolution_requests WHERE id=?', (ident,)).fetchone()
        if row is None:
            raise KeyError(ident)
        description, proposal, digest, evidence = row
        state = 'requested'
        if proposal:
            current = self.collaboration.status(proposal)
            state = 'stale' if current['digest'] != digest else current['status']
            if state == 'peer_reviewed' and evidence:
                state = 'evidence_recorded_pending_validation'
        return dict(id=ident, description=description, proposal=proposal, digest=digest, status=state, deployment_authorized=False)
