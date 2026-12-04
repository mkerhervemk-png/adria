"""Measure local SQLite search and rehearse a restore on synthetic data."""
import argparse
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "adria_core" / "app"))
from memory_continuity import compare
from backup_manager import ALLOW
from migration_rehearsal import rehearse
from resilience_gate import capture
from self_learning import SelfLearning
from sens import Sens, emballer
from store import Memoire


def elapsed(function):
    start = time.perf_counter()
    result = function()
    return result, round((time.perf_counter() - start) * 1000, 3)


def measure(root, count):
    primary = root / "adria_core.db"
    secondary = root / "adria_omega.db"
    memory = Memoire(str(primary))
    sens = Sens(memory, "http://127.0.0.1:11434")
    items = [{"summary": f"Témoin fictif planning rotation numéro {i}",
              "description": "donnée de test" * 8, "date": "2026-01-01"} for i in range(count)]
    inserted, write_ms = elapsed(lambda: memory.ajouter("adria_souvenirs", items))
    assert inserted == count
    vector = emballer([1.0] + [0.0] * 1023)
    indexed = min(count, 1000)
    with memory.db:
        memory.db.executemany("INSERT INTO vecteurs VALUES (?, ?, ?)",
                              [(i, sens.modele, vector) for i in range(1, indexed + 1)])
    times = []
    for _ in range(100):
        sample, elapsed_ms = elapsed(lambda: memory.chercher("témoin planning", 6))
        assert sample
        times.append(elapsed_ms)
    memory.db.close()

    learning = SelfLearning(secondary)
    event = learning.observe("Adulte fictif", "préférence fictive", "thé vert", "preuve synthétique")
    learning.transition("Adulte fictif", event, "confirmed", "confirmation fictive", human_verified=True)
    learning.close()

    media = root / "media"
    for name in ALLOW:
        folder = media / name
        folder.mkdir(parents=True)
        (folder / "test.txt").write_text("fichier synthétique", encoding="utf-8")
    (media / "frigate").mkdir()
    (media / "frigate" / "test.mp4").write_bytes(b"synthetic excluded video")

    bundle = root / "bundle"
    target = root / "restored"
    archive_path = "/media/adria_memoire"
    (root / "options.json").write_text(json.dumps({"archive_dossier": archive_path}), encoding="utf-8")
    digest, capture_ms = elapsed(lambda: capture(primary, root, bundle, writers_stopped=True,
                                                 media=media))
    recovery, rehearse_ms = elapsed(lambda: rehearse(bundle, target, digest, require_media=True,
                                                     require_archive=True))
    continuity = compare(primary, target / "memory.db", tables=("lignes", "vecteurs"))
    assert recovery["preserved"] and continuity["preserved"] and all(recovery["secondary"].values())
    assert not recovery["media_missing"] and recovery["media_files"] == len(ALLOW)
    assert not (target / "media" / "frigate").exists()
    return {
        "rows": count, "vector_rows": indexed, "synthetic": True,
        "insert_ms": write_ms, "search_p50_ms": statistics.median(times),
        "search_p95_ms": sorted(times)[94], "search_repeats": len(times),
        "primary_bytes": primary.stat().st_size, "capture_ms": capture_ms,
        "rehearsal_ms": rehearse_ms, "memory_continuity": continuity,
        "secondary_identical": recovery["secondary"], "media_files": recovery["media_files"],
        "archive_dossier": recovery["archive_dossier"],
        "media_missing": recovery["media_missing"], "live_activation": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=10000)
    args = parser.parse_args()
    if not 1 <= args.rows <= 100_000:
        parser.error("--rows doit être entre 1 et 100000")
    with tempfile.TemporaryDirectory(prefix="adria-synthetic-") as directory:
        print(json.dumps(measure(Path(directory), args.rows), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
