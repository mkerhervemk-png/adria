"""Journal F08 isolé. L'identité du propriétaire doit être vérifiée par l'appelant.
Aucune publication automatique vers la mémoire conversationnelle.
"""
import sqlite3
from datetime import datetime, timezone


class SelfLearning:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute('''CREATE TABLE IF NOT EXISTS learning_events (
            id INTEGER PRIMARY KEY, subject TEXT NOT NULL, owner TEXT NOT NULL,
            content TEXT NOT NULL, evidence TEXT NOT NULL, state TEXT NOT NULL,
            previous INTEGER REFERENCES learning_events(id), created TEXT NOT NULL)''')
        self.db.execute('CREATE UNIQUE INDEX IF NOT EXISTS learning_next ON learning_events(previous) WHERE previous IS NOT NULL')
        self.db.commit()

    @staticmethod
    def _text(value, limit=2000):
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ValueError('texte invalide')
        return value.strip()

    def _append(self, subject, owner, content, evidence, state, previous=None):
        with self.db:
            return self.db.execute('INSERT INTO learning_events(subject,owner,content,evidence,state,previous,created) VALUES (?,?,?,?,?,?,?)',
                (subject, owner, content, evidence, state, previous, datetime.now(timezone.utc).isoformat())).lastrowid

    def observe(self, owner, subject, content, evidence, *, hypothesis=False):
        return self._append(self._text(subject, 200), self._text(owner, 200), self._text(content), self._text(evidence), 'hypothesis' if hypothesis else 'observation')

    def transition(self, owner, event_id, state, evidence, *, human_verified=False):
        if human_verified is not True:
            raise PermissionError('validation humaine requise')
        row = self.db.execute('SELECT subject,owner,content,state FROM learning_events WHERE id=? AND owner=? AND NOT EXISTS (SELECT 1 FROM learning_events n WHERE n.previous=learning_events.id)', (event_id, owner)).fetchone()
        if row is None:
            raise PermissionError('evenement inaccessible ou obsolete')
        allowed = {'observation': {'confirmed', 'revoked'}, 'hypothesis': {'confirmed', 'revoked'}, 'confirmed': {'revoked'}, 'revoked': set()}
        if state not in allowed[row[3]]:
            raise ValueError('transition interdite')
        return self._append(row[0], row[1], row[2], self._text(evidence), state, event_id)

    def confirmed(self, owner):
        return self.db.execute("SELECT id,subject,content FROM learning_events e WHERE owner=? AND state='confirmed' AND NOT EXISTS (SELECT 1 FROM learning_events n WHERE n.previous=e.id) ORDER BY id", (self._text(owner, 200),)).fetchall()

    def heads(self, owner, states=('observation', 'hypothesis')):
        """Dernier etat de chaque chaine du proprietaire (lecture seule)."""
        place = ','.join('?' for _ in states)
        return self.db.execute(f"SELECT id,subject,content,state FROM learning_events e WHERE owner=? AND state IN ({place}) AND NOT EXISTS (SELECT 1 FROM learning_events n WHERE n.previous=e.id) ORDER BY id", (self._text(owner, 200), *states)).fetchall()

    def counts(self):
        """Comptes par etat courant, sans contenu ni proprietaire (capteur public)."""
        return dict(self.db.execute("SELECT state, COUNT(*) FROM learning_events e WHERE NOT EXISTS (SELECT 1 FROM learning_events n WHERE n.previous=e.id) GROUP BY state").fetchall())

    def close(self):
        self.db.close()
