"""0.26.0 — passerelle d'action validée : proposition, accord authentifié, exécution unique, vérification,
retour arrière, incidents. Scénarios par rôle (enfant, adulte, admin, inconnu). Données synthétiques."""
import asyncio
import os
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import action_gateway as AG  # noqa: E402
import guardian as GD  # noqa: E402
import omega_runtime as OM  # noqa: E402

ADULTE, ADMIN, AUTRE = "u-adulte", "u-admin", "u-autre"
IDS = OM.Identites([{"ha_user_id": ADULTE, "nom": "Adulte A", "role": "adulte"},
                    {"ha_user_id": ADMIN, "nom": "Admin B", "role": "admin"}])
LAMPE = "light.salon_test"


def run(c):
    return asyncio.new_event_loop().run_until_complete(c)


def ctx(uid):
    return {"id": "c", "user_id": uid, "parent_id": None}


class Horloge:
    def __init__(self):
        self.t = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.t


class Maison:
    """Faux HA : états, appels de service, arrêt d'urgence."""

    def __init__(self, **etats):
        self.etats = {GD.ARRET_URGENCE: "off", LAMPE: "off", "light.cuisine_test": "on", **etats}
        self.appels = []
        self.panne = False
        self.ignore = False  # l'appareil ne réagit pas (écart)

    async def etat(self, e):
        return self.etats.get(e)

    async def appel(self, methode, chemin, donnees=None, delai=60):
        self.appels.append((methode, chemin, donnees))
        if self.panne:
            raise RuntimeError("HA indisponible")
        m = re.fullmatch(r"/services/(\w+)/(turn_on|turn_off)", chemin)
        if m and not self.ignore:
            self.etats[donnees["entity_id"]] = "on" if m.group(2) == "turn_on" else "off"
        return []


def passerelle(tmp_path, maison=None, horloge=None, **opts):
    maison = maison or Maison()
    tmp_path.mkdir(parents=True, exist_ok=True)
    memoire = type("M", (), {"db": sqlite3.connect(":memory:")})()
    gd = GD.Guardian(memoire, maison.etat)
    options = {"omega_actions": True, "omega_actions_entites": [LAMPE, "light.cuisine_test"], **opts}
    gw = AG.ActionGateway(maison, gd, IDS, str(tmp_path / "omega.db"), options,
                          horloge=horloge or Horloge(), pause=lambda s: asyncio.sleep(0), essais_verification=2)
    return gw, maison, gd


def proposer(gw, uid=ADULTE, **k):
    return run(gw.traiter(ctx(uid), {"operation": "proposer", "domaine": "light", "service": "turn_on",
                                     "entite": LAMPE, **k}))


def approuver(gw, p, uid=ADMIN, **k):
    return run(gw.traiter(ctx(uid), {"operation": "approuver", "id": p["id"], "empreinte": p["empreinte"], **k}))


# ------------------------------------------------------------------ fermé par défaut
def test_eteinte_par_defaut(tmp_path):
    gw, maison, _ = passerelle(tmp_path, omega_actions=False)
    assert proposer(gw)["refus"] == "actions_eteintes"
    assert maison.appels == []


def test_perimetre_filtre_a_la_construction(tmp_path):
    gw, _, _ = passerelle(tmp_path, omega_actions_entites=[
        LAMPE, "lock.porte", "input_boolean.adria_core_brain", "light.mandat_x", "climate.salon", "LIGHT.Ok_1", 3])
    assert gw.entites == {LAMPE, "light.ok_1"}


# ------------------------------------------------------------------ parcours complet
def test_parcours_complet_puis_retour_arriere(tmp_path):
    gw, maison, gd = passerelle(tmp_path)
    p = proposer(gw)
    assert p["ok"] and p["action"] == {"domaine": "light", "service": "turn_on", "entite": LAMPE, "etat_avant": "off"}
    assert maison.appels == []  # une proposition n'agit pas
    r = approuver(gw, p)
    assert r["ok"] and r["statut"] == "executee" and r["etat_apres"] == "on"
    assert maison.appels == [("POST", "/services/light/turn_on", {"entity_id": LAMPE})]
    # l'accord exécuté figure dans le journal chaîné du Guardian, intègre
    raisons = [x[0] for x in gd.memoire.db.execute("SELECT raison FROM guardian_journal WHERE autorise = 1")]
    assert any(p["id"] in x for x in raisons) and gd.verifier_chaine()["ok"]
    # retour arrière : une fois, par l'admin
    a = run(gw.traiter(ctx(ADMIN), {"operation": "annuler", "id": p["id"]}))
    assert a["ok"] and a["statut"] == "annulee" and maison.etats[LAMPE] == "off"
    assert run(gw.traiter(ctx(ADMIN), {"operation": "annuler", "id": p["id"]}))["refus"] == "rien_a_annuler"
    evts = [r[0] for r in gw.db.execute("SELECT evenement FROM action_journal ORDER BY id")]
    assert evts == ["proposee", "accordee", "executee", "annulee"]
    assert gw.etat()["comptes"] == {"annulee": 1} and gw.etat()["incidents_7j"] == 0


def test_accord_a_usage_unique(tmp_path):
    gw, maison, _ = passerelle(tmp_path)
    p = proposer(gw)
    assert approuver(gw, p)["ok"]
    maison.etats[LAMPE] = "off"
    again = approuver(gw, p)
    assert again["refus"] == "deja_utilisee" and len(maison.appels) == 1


def test_accords_concurrents_une_seule_execution(tmp_path):
    gw, maison, _ = passerelle(tmp_path)
    p = proposer(gw)

    async def deux():
        return await asyncio.gather(*(gw.traiter(ctx(ADMIN), {"operation": "approuver", "id": p["id"],
                                                               "empreinte": p["empreinte"]}) for _ in range(2)))
    res = run(deux())
    assert sorted(bool(r["ok"]) for r in res) == [False, True] and len(maison.appels) == 1


def test_accord_expire(tmp_path):
    h = Horloge()
    gw, maison, _ = passerelle(tmp_path, horloge=h)
    p = proposer(gw)
    h.t += AG.PROPOSITION_TTL + timedelta(seconds=1)
    assert approuver(gw, p)["refus"] == "proposition_expiree"
    assert approuver(gw, p)["refus"] == "deja_utilisee" and maison.appels == []


def test_accord_lie_a_l_action_precise(tmp_path):
    gw, maison, _ = passerelle(tmp_path)
    p1 = proposer(gw)
    p2 = proposer(gw, entite="light.cuisine_test", service="turn_off")
    faux = {"id": p1["id"], "empreinte": p2["empreinte"]}
    assert approuver(gw, faux)["refus"] == "empreinte_differente"
    assert approuver(gw, {"id": "inexistant", "empreinte": "x"})["refus"] == "proposition_inconnue"
    assert maison.appels == []


# ------------------------------------------------------------------ rôles
def test_roles_enfant_inconnu_adulte_admin(tmp_path):
    gw, maison, _ = passerelle(tmp_path)
    # enfant (aucune identité OMEGA), voix ou compte inconnu, contenu falsifié : refus avant toute lecture
    for c in (None, ctx(AUTRE), {"user_id": None}, "admin"):
        assert run(gw.traiter(c, {"operation": "proposer", "domaine": "light", "service": "turn_on",
                                  "entite": LAMPE, "qui": "Admin B", "user_id": ADMIN}))["refus"] == \
            "identite_non_verifiee"
    # l'adulte propose mais n'accorde ni n'annule
    p = proposer(gw, uid=ADULTE)
    assert approuver(gw, p, uid=ADULTE)["refus"] == "accord_reserve_admin"
    assert approuver(gw, p)["ok"]
    assert run(gw.traiter(ctx(ADULTE), {"operation": "annuler", "id": p["id"]}))["refus"] == "retour_reserve_admin"
    # l'adulte ne voit que ses propositions ; l'admin voit tout
    proposer(gw, uid=ADMIN, entite="light.cuisine_test", service="turn_off")
    assert len(run(gw.traiter(ctx(ADULTE), {"operation": "lister"}))["propositions"]) == 1
    assert len(run(gw.traiter(ctx(ADMIN), {"operation": "lister"}))["propositions"]) == 2
    assert len(maison.appels) == 1


def test_refus_par_l_auteur_ou_l_admin(tmp_path):
    gw, maison, _ = passerelle(tmp_path)
    p = proposer(gw, uid=ADULTE)
    assert run(gw.traiter(ctx(ADULTE), {"operation": "refuser", "id": p["id"]}))["ok"]
    assert approuver(gw, p)["refus"] == "deja_utilisee" and maison.appels == []


# ------------------------------------------------------------------ périmètre et Guardian
def test_hors_perimetre_et_sensible(tmp_path):
    gw, maison, _ = passerelle(tmp_path)
    cas = [
        ({"domaine": "lock", "service": "unlock", "entite": "lock.porte"}, "hors_perimetre_pilote"),
        ({"domaine": "light", "service": "toggle"}, "hors_perimetre_pilote"),
        ({"domaine": "switch", "entite": LAMPE}, "hors_perimetre_pilote"),
        ({"entite": "light.non_listee"}, "entite_non_autorisee"),
        ({"entite": "input_boolean.adria_core_brain", "domaine": "input_boolean"}, "entite_non_autorisee"),
        ({"brightness": 255}, "parametres_non_admis"),
    ]
    for k, refus in cas:
        assert proposer(gw, **k)["refus"] == refus, k
    assert maison.appels == []


def test_arret_urgence_bloque_proposition_et_execution(tmp_path):
    gw, maison, _ = passerelle(tmp_path)
    p = proposer(gw)
    maison.etats[GD.ARRET_URGENCE] = "on"  # activé entre l'accord demandé et l'exécution
    r = approuver(gw, p)
    assert r["refus"] == "guardian" and r["statut"] == "bloquee" and maison.appels == []
    assert proposer(gw, entite="light.cuisine_test", service="turn_off")["refus"] == "guardian"
    maison.etats[GD.ARRET_URGENCE] = "unavailable"  # illisible = arrêt actif
    assert proposer(gw, entite="light.cuisine_test", service="turn_off")["refus"] == "guardian"


def test_etat_non_reversible_ou_deja_atteint(tmp_path):
    gw, maison, _ = passerelle(tmp_path, maison=Maison(**{LAMPE: "unavailable"}))
    assert proposer(gw)["refus"] == "etat_non_reversible"
    maison.etats[LAMPE] = "on"
    assert proposer(gw)["refus"] == "deja_dans_cet_etat"


def test_etat_change_entre_proposition_et_accord(tmp_path):
    gw, maison, _ = passerelle(tmp_path)
    p = proposer(gw)
    maison.etats[LAMPE] = "on"  # quelqu'un l'a allumée à la main
    r = approuver(gw, p)
    assert r["refus"] == "etat_change" and r["statut"] == "perimee" and maison.appels == []


# ------------------------------------------------------------------ résultat et incidents
def test_ecart_et_echec_sont_des_incidents_puis_suspension(tmp_path):
    h = Horloge()
    gw, maison, _ = passerelle(tmp_path, horloge=h)
    maison.ignore = True
    r = approuver(gw, proposer(gw))
    assert r["statut"] == "ecart" and r["refus"] == "resultat_non_verifie"
    maison.ignore, maison.panne = False, True
    r = approuver(gw, proposer(gw))
    assert r["statut"] == "echec" and gw.incidents_recents() == 2
    # 2 incidents en 7 jours : suspension, quelle que soit l'option
    maison.panne = False
    assert proposer(gw)["refus"] == "suspendue_incidents" and gw.etat()["suspendue"]
    h.t += AG.INCIDENTS_FENETRE + timedelta(minutes=1)
    assert proposer(gw)["ok"]


def test_retour_arriere_borne(tmp_path):
    h = Horloge()
    gw, maison, _ = passerelle(tmp_path, horloge=h)
    p = proposer(gw)
    approuver(gw, p)
    maison.etats[LAMPE] = "off"  # modifiée à la main depuis : le retour n'écrase rien
    r = run(gw.traiter(ctx(ADMIN), {"operation": "annuler", "id": p["id"]}))
    assert r["refus"] == "etat_modifie_depuis" and len(maison.appels) == 1
    maison.etats[LAMPE] = "on"
    h.t += AG.RETOUR_TTL + timedelta(seconds=1)
    assert run(gw.traiter(ctx(ADMIN), {"operation": "annuler", "id": p["id"]}))["refus"] == "retour_expire"


def test_journal_en_ajout_seul(tmp_path):
    gw, _, _ = passerelle(tmp_path)
    proposer(gw)
    for ordre in ("UPDATE action_journal SET qui = 'x'", "DELETE FROM action_journal"):
        try:
            gw.db.execute(ordre)
        except sqlite3.IntegrityError:
            continue
        raise AssertionError(ordre)


def test_capteur_public_sans_entite_ni_personne(tmp_path):
    gw, _, _ = passerelle(tmp_path)
    approuver(gw, proposer(gw))
    texte = repr(gw.etat())
    assert "salon" not in texte and "Admin" not in texte and "Adulte" not in texte


def test_operation_inconnue(tmp_path):
    gw, _, _ = passerelle(tmp_path)
    assert run(gw.traiter(ctx(ADMIN), {"operation": "executer_directement"}))["refus"] == "operation_inconnue"


# ------------------------------------------------------------------ notification à boutons
def test_notification_a_boutons_vers_l_admin(tmp_path):
    gw, maison, _ = passerelle(tmp_path, omega_actions_notifier="notify.mobile_app_telephone_admin_test")
    p = proposer(gw)
    envoi = [a for a in maison.appels if a[1].startswith("/services/notify/")]
    assert envoi and envoi[0][1] == "/services/notify/mobile_app_telephone_admin_test"
    boutons = [b["action"] for b in envoi[0][2]["data"]["actions"]]
    assert boutons == [f"ADRIA_ACTION_OK|{p['id']}|{p['empreinte']}", f"ADRIA_ACTION_NON|{p['id']}|{p['empreinte']}"]
    # clic depuis un autre compte (enfant, adulte, inconnu) : refusé ; le texte du bouton ne prouve rien
    for uid in (ADULTE, AUTRE, None):
        r = run(gw.recevoir_notification(ctx(uid), {"action": boutons[0]}))
        assert not r["ok"]
    assert [a for a in maison.appels if "light" in a[1]] == []
    r = run(gw.recevoir_notification(ctx(ADMIN), {"action": boutons[0]}))
    assert r["ok"] and r["statut"] == "executee"
    assert run(gw.recevoir_notification(ctx(ADMIN), {"action": boutons[0]}))["refus"] == "deja_utilisee"
    assert run(gw.recevoir_notification(ctx(ADMIN), {"action": "AUTRE_ACTION"})) is None


def test_notification_refus_et_bouton_falsifie(tmp_path):
    gw, maison, _ = passerelle(tmp_path, omega_actions_notifier="notify.mobile_app_telephone_admin_test")
    p = proposer(gw)
    faux = f"ADRIA_ACTION_OK|{p['id']}|{'0' * 64}"
    assert run(gw.recevoir_notification(ctx(ADMIN), {"action": faux}))["refus"] == "empreinte_differente"
    non = f"ADRIA_ACTION_NON|{p['id']}|{p['empreinte']}"
    assert run(gw.recevoir_notification(ctx(ADMIN), {"action": non}))["statut"] == "refusee"
    assert [a for a in maison.appels if "light" in a[1]] == []


def test_notifier_filtre_et_panne_sans_effet(tmp_path):
    for valeur in ("light.salon", "notify.notify", "notify.mobile_app_X", 3):
        gw, _, _ = passerelle(tmp_path / str(len(str(valeur))), omega_actions_notifier=valeur)
        assert gw.notifier is None
    gw, maison, _ = passerelle(tmp_path, omega_actions_notifier="notify.mobile_app_t")
    maison.panne = True
    p = proposer(gw)  # la notification échoue : la proposition existe quand même
    assert p["ok"]
