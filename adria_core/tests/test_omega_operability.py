"""Integration checks for a historical database, nightly indexing, and the development API."""
import asyncio
import base64
import json
from pathlib import Path
import shutil
import stat
import sys

from aiohttp.test_utils import TestClient, TestServer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "adria_core" / "app"))
sys.path.insert(0, str(ROOT / "tools"))

from agent_workbench import prepare
import main
from memory_continuity import compare
from sens import Sens
from store import Memoire


def test_candidate_reopens_a_historical_database_without_losing_rows(tmp_path, monkeypatch):
    fixture = Path(__file__).parent / "fixtures" / "base_v0220.db"
    copy = tmp_path / "adria_core.db"
    shutil.copyfile(fixture, copy)
    monkeypatch.setattr(main, "BASE", str(copy))
    monkeypatch.setattr(main, "BASE_OMEGA", str(tmp_path / "adria_omega.db"))
    monkeypatch.setattr(main, "BASE_OBSIDIAN", str(tmp_path / "adria_obsidian.db"))
    monkeypatch.setattr(main, "lire_options", lambda: {})
    core = main.Core()
    try:
        assert core.version == "0.27.0"
        assert compare(fixture, copy)["preserved"]
        assert not core.omega_prive and not core.backup_runtime.enabled
        assert not (tmp_path / "adria_omega.db").exists()
        # 0.27.0 : coffre Obsidian présent mais éteint -> aucune base des consignes créée
        assert core.obsidian is not None and core.obsidian.coffre == "/media/adria_obsidian"
        assert not (tmp_path / "adria_obsidian.db").exists()
    finally:
        core.memoire.db.close()


def test_indexation_batch_limit_keeps_every_vector(tmp_path):
    async def run():
        memory = Memoire(str(tmp_path / "test.db"))
        memory.ajouter("adria_souvenirs", [{"summary": f"Témoin {i}"} for i in range(10)])
        sense = Sens(memory, "http://127.0.0.1:11434", lot=3)
        sizes = []
        async def embeddings(texts):
            sizes.append(len(texts))
            return [[1.0, 0.0] for _ in texts]
        sense.vecteurs = embeddings
        try:
            result = await sense.indexer(max_lignes=10, pause=0)
            assert result["ajoutes"] == 10 and sizes == [3, 3, 3, 1]
            assert memory.db.execute("SELECT COUNT(*) FROM vecteurs").fetchone()[0] == 10
        finally:
            memory.db.close()
    asyncio.run(run())


def test_workbench_separate_tokens_proposal_and_review(tmp_path):
    async def run():
        session = tmp_path / "session"
        base = "1" * 40
        app = prepare(session, base, ["a", "b"], ["b"])
        def headers(agent):
            path = session / "credentials" / (agent + ".json")
            assert stat.S_IMODE(path.stat().st_mode) == 0o600
            return json.loads(path.read_text())
        async with TestClient(TestServer(app)) as client:
            assert (await client.get("/v1/capabilities")).status == 401
            path = "adria_core/app/proposition.py"
            payload = {"proposal": {"agent": "a", "base_commit": base, "paths": [path]},
                       "files": {path: base64.b64encode(b"VALUE = 1\n").decode()}}
            response = await client.post("/v1/proposals", headers=headers("a"), json=payload)
            assert response.status == 200
            proposal = await response.json()
            review = "/v1/proposals/" + proposal["id"] + "/review"
            assert (await client.post(review, headers=headers("a"), json={"decision": "approve"})).status == 403
            result = await (await client.post(review, headers=headers("b"),
                                              json={"decision": "approve"})).json()
            assert result["status"] == "peer_reviewed" and not result["deployment_authorized"]
            assert (session / "proposals" / proposal["id"] / "payload" / path).read_bytes() == b"VALUE = 1\n"
    asyncio.run(run())


def test_core_026_actions_et_voix_eteintes_par_defaut_puis_activables(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "BASE", str(tmp_path / "adria_core.db"))
    monkeypatch.setattr(main, "BASE_OMEGA", str(tmp_path / "adria_omega.db"))
    monkeypatch.setattr(main, "lire_options", lambda: {})
    core = main.Core()
    try:
        assert core.voice_context is None and core.actions is not None and not core.actions.actif
        assert not (tmp_path / "adria_omega.db").exists()
        refus = asyncio.run(core.actions.traiter({"user_id": "x"}, {"operation": "proposer"}))
        assert refus["refus"] == "actions_eteintes"
    finally:
        core.memoire.db.close()
    monkeypatch.setattr(main, "lire_options", lambda: {
        "omega_actions": True, "omega_actions_entites": ["light.essai"],
        "omega_voix": True, "omega_voix_appareils": ["media_player.essai"]})
    core = main.Core()
    try:
        assert core.voice_context is not None and core.actions.actif
        assert core.actions.entites == {"light.essai"}
        assert (tmp_path / "adria_omega.db").exists()
    finally:
        core.memoire.db.close()
