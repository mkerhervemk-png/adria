"""Synthetic persistent database migration and backward-read compatibility."""
import sqlite3
from store import Memoire
from pathlib import Path


def test_legacy_database_migration_preserves_rows(tmp_path):
    path = str(tmp_path / 'legacy.db')
    with sqlite3.connect(path) as db:
        db.executescript('''CREATE TABLE lignes (id INTEGER PRIMARY KEY, source TEXT NOT NULL,
        uid TEXT, resume TEXT NOT NULL, detail TEXT, empreinte TEXT NOT NULL UNIQUE,
        first_seen TEXT NOT NULL, last_seen TEXT NOT NULL);
        INSERT INTO lignes VALUES (42,'archive/test','u','souvenir migration','detail','hash','2026-01-01','2026-01-01');''')
    m = Memoire(path)
    assert m.db.execute('SELECT id,resume,empreinte,date_evt FROM lignes').fetchone()[:] == (42,'souvenir migration','hash',None)
    assert m.db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    m.db.close()
    m = Memoire(path)
    assert m.stats()['lignes'] == 1
    m.db.close()


def test_snapshot_and_reopen_preserves_memory(tmp_path):
    path = str(tmp_path / 'core.db')
    m = Memoire(path)
    m.ajouter('archive/test', [{'summary':'souvenir migration unique'}])
    m.meta('migration_test','original')
    with sqlite3.connect(str(tmp_path / 'snapshot.db')) as snapshot:
        m.db.backup(snapshot)
    m.ajouter('archive/test',[{'summary':'nouvelle information'}])
    restored = Memoire(str(tmp_path / 'snapshot.db'))
    assert restored.stats()['lignes'] == 1
    assert restored.meta('migration_test') == 'original'
    assert restored.chercher('souvenir migration')
    assert restored.db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    restored.db.close()
    m.db.close()
