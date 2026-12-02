"""0.26.0 — voix raccordée dans le Core : enveloppe HA de confiance, appareil autorisé, voix inconnue,
heures de silence, anti-rejeu, chemin historique inchangé quand l'option est éteinte. Données synthétiques."""
import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone

APP = os.path.join(os.path.dirname(__file__), "..", "app")
sys.path.insert(0, APP)

import main  # noqa: E402
import omega_runtime as OM  # noqa: E402
import voice_ingress as VX  # noqa: E402

ECHO = "media_player.echo_cuisine_test"
ADMIN = "u-admin"


def run(c):
    return asyncio.new_event_loop().run_until_complete(c)


def evenement(data, eid="ctx-1", age=timedelta(seconds=1), uid=None):
    return {"event_type": "adria_core_brain", "data": data,
            "time_fired": (datetime.now(timezone.utc) - age).isoformat(),
            "context": {"id": eid, "user_id": uid, "parent_id": None}}


class FauxBrain:
    def __init__(self):
        self.recus = []

    async def repondre(self, data, **k):
        self.recus.append(dict(data))
        return {"ok": True, "req_id": data.get("req_id", ""), "profil": data.get("profil")}

    def etat(self):
        return {"state": "ok", "attributes": {}}


class FauxCore:
    strict_event_ingress = False
    omega_prive = False

    def __init__(self, opts, silence=False):
        self.brain = FauxBrain()
        self.voice_context = VX.construire(opts, lambda t: silence)
        self.omega = OM.OmegaRuntime(None, {"omega_identites": [
            {"ha_user_id": ADMIN, "nom": "Admin B", "role": "admin"}]}, ":memory:")

    async def publier_capteur(self, *a):
        pass

    async def brain_voix(self, data):
        return await main.Core.brain_voix(self, data)

    def traiter(self, e):
        return run(main.Core.brain_evenement(self, e))


ACTIF = {"omega_voix": True, "omega_voix_appareils": [ECHO, "lock.porte", "assist_satellite.salon_test", 4]}


def test_eteinte_par_defaut_et_sans_appareil():
    assert VX.construire({}, lambda t: False) is None
    assert VX.construire({"omega_voix": True}, lambda t: False) is None
    assert VX.construire({"omega_voix": "true", "omega_voix_appareils": [ECHO]}, lambda t: False) is None
    assert VX.appareils_valides(ACTIF["omega_voix_appareils"]) == {ECHO, "assist_satellite.salon_test"}


def test_chemin_historique_inchange_si_eteinte():
    c = FauxCore({})
    c.traiter(evenement({"question": "Quelle heure ?", "voix": "true", "profil": "adulte"}))
    assert c.brain.recus[0]["profil"] == "adulte"  # comportement historique conservé


def test_voix_toujours_inconnue_meme_avec_compte_admin():
    c = FauxCore(ACTIF)
    res = c.traiter(evenement({"question": "Qu'est-ce qu'on mange ?", "voix": "true", "appareil": ECHO,
                               "qui": "Admin B", "profil": "adulte", "req_id": "r1"}, uid=ADMIN))
    assert res["ok"]
    recu = c.brain.recus[0]
    assert recu == {"question": "Qu'est-ce qu'on mange ?", "req_id": "r1", "voix": True, "profil": "inconnu"}


def test_appareil_non_autorise_ou_absent():
    c = FauxCore(ACTIF)
    for app in ("media_player.autre", "lock.porte", "", None):
        r = c.traiter(evenement({"question": "q", "voix": "true", "appareil": app}, eid=f"e-{app}"))
        assert r["refus"] == "voice_policy"
    assert c.brain.recus == []


def test_rejeu_et_age():
    c = FauxCore(ACTIF)
    d = {"question": "q", "voix": "true", "appareil": ECHO}
    assert c.traiter(evenement(d, eid="x"))["ok"]
    assert c.traiter(evenement(d, eid="x"))["refus"] == "voice_policy"  # même context.id : rejeu
    assert c.traiter(evenement(d, eid="vieux", age=timedelta(minutes=10)))["refus"] == "voice_policy"
    assert c.traiter(evenement(d, eid="futur", age=-timedelta(minutes=1)))["refus"] == "voice_policy"
    assert len(c.brain.recus) == 1


def test_enveloppe_absente_ou_falsifiee():
    c = FauxCore(ACTIF)
    d = {"question": "q", "voix": "true", "appareil": ECHO, "event_id": "forge", "occurred": "now"}
    e = evenement(d)
    e["context"] = None
    assert c.traiter(e)["refus"] == "voice_policy"
    e = evenement(d)
    e["time_fired"] = "pas une date"
    assert c.traiter(e)["refus"] == "voice_policy"
    # appel direct sans enveloppe liée (la ContextVar est vide)
    assert run(c.brain_voix(d))["refus"] == "voice_policy"


def test_heures_de_silence():
    c = FauxCore(ACTIF, silence=True)
    r = c.traiter(evenement({"question": "q", "voix": "true", "appareil": ECHO}))
    assert r["refus"] == "voice_policy" and c.brain.recus == []


def test_demande_non_vocale_inchangee():
    c = FauxCore(ACTIF)
    c.traiter(evenement({"question": "q", "profil": "enfant"}))
    assert c.brain.recus[0]["profil"] == "enfant"


def test_liaison_reinitialisee_apres_la_requete():
    c = FauxCore(ACTIF)
    c.traiter(evenement({"question": "q", "voix": "true", "appareil": ECHO}))
    assert VX.EVENEMENT_HA.get() is None
