"""Persistent, conservative admission ledger. Amounts are integer micro-euros.
Reservations are never refunded automatically, even on timeout or failure.
"""
import sqlite3
from datetime import datetime, timezone

class CouncilBudget:
    def __init__(self, path, limits, global_limits):
        self.path = str(path)
        self.limits = dict(limits)
        self.global_limits = global_limits
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS council_usage (provider TEXT, day TEXT, amount INTEGER)')
            db.execute('CREATE INDEX IF NOT EXISTS council_usage_day ON council_usage(day, provider)')

    def reserve(self, provider, amount):
        if type(amount) is not int or not 0 < amount <= 10**12:
            return False
        caps = self.limits.get(provider)
        if not caps:
            return False
        for pair in (caps, self.global_limits):
            if len(pair) != 2 or any(type(x) is not int or not 0 <= x <= 10**12 for x in pair):
                return False
        day = datetime.now(timezone.utc).date().isoformat()
        month = day[:7] + '-%'
        with sqlite3.connect(self.path, timeout=2) as db:
            db.execute('BEGIN IMMEDIATE')
            for name, limits in ((provider, caps), (None, self.global_limits)):
                for pattern, cap in zip((day, month), limits):
                    used = db.execute('SELECT COALESCE(SUM(amount),0) FROM council_usage WHERE day LIKE ? AND (? IS NULL OR provider=?)', (pattern, name, name)).fetchone()[0]
                    if used + amount > cap:
                        return False
            db.execute('INSERT INTO council_usage VALUES (?,?,?)', (provider, day, amount))
            return True
