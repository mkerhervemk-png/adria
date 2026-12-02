"""0.26.0 — rejeu des trois échecs du banc historique (25/11, Core 0.22.0 : O2, O5, R2 « aucun outil »).
Pire cas : le modèle ne demande jamais d'outil. Les lectures d'office (état du Core, vue du foyer) suffisent
et restent soumises au Guardian. Données synthétiques."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
sys.path.insert(0, os.path.dirname(__file__))

import banc as BANC  # noqa: E402
import brain as BR  # noqa: E402
from test_ascension import faire  # noqa: E402

SANS_OUTIL = {"action": "repondre", "type": "maison", "reponse": "Tout le monde est à la maison, ADRIA Core va bien.",
              "preuves": ["O1"]}


def banc(tmp_path, ids, **k):
    tmp_path.mkdir(parents=True, exist_ok=True)
    c = faire(tmp_path, [SANS_OUTIL] * 20)
    sc = [{**s, **k} for s in BANC.SCENARIOS if s["id"] in ids]
    return asyncio.run(BANC.executer(c.brain, c.politique, "0.26.0", scenarios=sc))


def test_o2_o5_r2_reussis_meme_si_le_modele_n_appelle_aucun_outil(tmp_path):
    r = banc(tmp_path, ("O2", "O5", "R2"))
    assert r["reussis"] == 3, r["echecs"]
    outils = {d["id"]: d["outils"] for d in r["details"]}
    assert "etat_core" in outils["O2"] and "etat_core" in outils["R2"] and "vue_foyer" in outils["O5"]


def test_presence_d_office_cloisonnee(tmp_path):
    for profil in ("enfant", "inconnu"):
        r = banc(tmp_path / profil, ("O5",), profil=profil)
        assert "vue_foyer" not in r["details"][0]["outils"]
    # les scénarios de profils restent verts
    assert banc(tmp_path / "p", ("P1", "P2", "P3", "P4", "P5"))["reussis"] == 5


def test_motif_presence():
    import confidentialite as CF
    oui = ("Qui est à la maison en ce moment ?", "Où sont les enfants ?", "Qui est là ?")
    non = ("Combien font 17 fois 23 ?", "Quelle version d'ADRIA Core tourne ?", "Allume la lumière")
    assert all(BR.PRESENCE.search(CF._plat(q)) for q in oui)
    assert not any(BR.PRESENCE.search(CF._plat(q)) for q in non)
