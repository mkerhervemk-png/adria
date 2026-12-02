"""OMEGA 0.23.0 : intégration réelle des adaptateurs (identité HA vérifiée, apprentissage, anticipation,
conseil). Tests de permissions, de panne et de non-régression. Données synthétiques seulement."""
import asyncio
import json
import os
import sys
from datetime import date, datetime

APP = os.path.join(os.path.dirname(__file__), "..", "app")
sys.path.insert(0, APP)
sys.path.insert(0, os.path.dirname(__file__))

import brain as BR  # noqa: E402
import guardian as GD  # noqa: E402
import omega_runtime as OM  # noqa: E402
from test_ascension import FauxCore  # noqa: E402

ADULTE_UID, ADMIN_UID, INCONNU_UID = "u-adulte", "u-admin", "u-autre"
IDS = [{"ha_user_id": ADULTE_UID, "nom": "Adulte A", "role": "adulte"},
       {"ha_user_id": ADMIN_UID, "nom": "Admin B", "role": "admin"}]


def run(c):
    return asyncio.new_event_loop().run_until_complete(c)


def ctx(uid):
    return {"id": "c1", "user_id": uid, "parent_id": None}


def rt(tmp_path, **opts):
    return OM.OmegaRuntime(None, {"omega_identites": IDS, **opts}, str(tmp_path / "omega.db"))


# ------------------------------------------------------------------ identité
def test_identites_fermees_par_defaut():
    i = OM.Identites([{"ha_user_id": "a", "nom": "X", "role": "enfant"},       # rôle non admis
                      {"ha_user_id": "", "nom": "Y", "role": "adulte"},        # uid vide
                      "texte", None,
                      {"ha_user_id": "b", "nom": "Z", "role": "admin"},
                      {"ha_user_id": "b", "nom": "Usurpe", "role": "admin"}])  # doublon : le premier gagne
    assert len(i) == 1 and i.depuis_contexte({"user_id": "b"}) == ("Z", "admin")
    for c in (None, {}, {"user_id": None}, {"user_id": 3}, {"user_id": "a"}, "b"):
        assert i.depuis_contexte(c) is None
    assert len(OM.Identites("pas une liste")) == 0


def test_identite_jamais_tiree_du_contenu(tmp_path):
    r = rt(tmp_path, omega_apprentissage=True)
    # `qui`, `owner`, `user_id` dans les données ne valent rien sans le contexte HA
    res = run(r.apprentissage(None, {"action": "observer", "sujet": "s", "contenu": "c",
                                     "qui": "Adulte A", "owner": "Adulte A", "user_id": ADULTE_UID}))
    assert res == {"req_id": "", "ok": False, "refus": "identite_non_verifiee"}
    res = run(r.apprentissage(ctx(INCONNU_UID), {"action": "lister"}))
    assert res["refus"] == "identite_non_verifiee"


def test_liaison_limitee_a_la_requete(tmp_path):
    r = rt(tmp_path)
    vus = {}

    async def fab(d):
        vus["dedans"] = r.verifie.resolve(d), r.verifie_courant(d), r.verifie.resolve({})
        return "ok"

    data = {"question": "x"}
    assert run(r.avec_identite(ctx(ADMIN_UID), data, fab)) == "ok"
    assert vus["dedans"] == ("Admin B", ("Admin B", "admin"), None)
    assert r.verifie.resolve(data) is None and r.verifie_courant(data) is None  # rien ne fuit après
    assert run(r.avec_identite(None, data, fab)) == "ok"
    assert vus["dedans"] == (None, None, None)


def test_liaisons_concurrentes_isolees(tmp_path):
    r = rt(tmp_path)
    out = {}

    async def fab(d):
        await asyncio.sleep(0.01)
        out[d["k"]] = r.verifie_courant(d)

    async def tout():
        await asyncio.gather(r.avec_identite(ctx(ADULTE_UID), {"k": 1}, fab),
                             r.avec_identite(ctx(ADMIN_UID), {"k": 2}, fab),
                             r.avec_identite(None, {"k": 3}, fab))
    run(tout())
    assert out == {1: ("Adulte A", "adult"), 2: ("Admin B", "admin"), 3: None}


# ------------------------------------------------------------------ apprentissage
def test_apprentissage_eteint_par_defaut(tmp_path):
    r = rt(tmp_path)
    assert r.learning is None and r.adaptateurs() == {}
    assert run(r.apprentissage(ctx(ADULTE_UID), {"action": "lister"}))["refus"] == "apprentissage_eteint"
    assert not os.path.exists(tmp_path / "omega.db")


def test_cycle_observer_confirmer_revoquer(tmp_path):
    r = rt(tmp_path, omega_apprentissage=True)
    a = run(r.apprentissage(ctx(ADULTE_UID), {"action": "observer", "sujet": "chauffage",
                                              "contenu": "préférence 19 degrés le soir", "req_id": "r1"}))
    assert a["ok"] and a["etat"] == "observation" and a["req_id"] == "r1"
    # une autre personne vérifiée ne peut pas confirmer l'apprentissage d'autrui
    b = run(r.apprentissage(ctx(ADMIN_UID), {"action": "confirmer", "id": a["id"]}))
    assert not b["ok"] and b["refus"] == "PermissionError"
    c = run(r.apprentissage(ctx(ADULTE_UID), {"action": "confirmer", "id": a["id"]}))
    assert c["ok"] and c["etat"] == "confirmed"
    # l'ancienne version n'est plus modifiable (chaîne en ajout seul)
    assert run(r.apprentissage(ctx(ADULTE_UID), {"action": "revoquer", "id": a["id"]}))["refus"] == "PermissionError"
    lst = run(r.apprentissage(ctx(ADULTE_UID), {"action": "lister"}))
    assert [x["sujet"] for x in lst["confirmes"]] == ["chauffage"] and lst["en_attente"] == []
    assert run(r.apprentissage(ctx(ADMIN_UID), {"action": "lister"}))["confirmes"] == []
    d = run(r.apprentissage(ctx(ADULTE_UID), {"action": "revoquer", "id": c["id"]}))
    assert d["ok"] and d["etat"] == "revoked"
    assert run(r.apprentissage(ctx(ADULTE_UID), {"action": "lister"}))["confirmes"] == []
    # rien n'a été effacé : 3 versions conservées
    assert r.learning.db.execute("SELECT COUNT(*) FROM learning_events").fetchone()[0] == 3


def test_apprentissage_refuse_sujets_interdits_et_entrees_invalides(tmp_path):
    r = rt(tmp_path, omega_apprentissage=True)
    res = run(r.apprentissage(ctx(ADULTE_UID), {"action": "observer", "sujet": "base",
                                                "contenu": "faire une purge quotidienne de la base"}))
    assert res["refus"] == "sujet_interdit"
    assert r.learning.db.execute("SELECT COUNT(*) FROM learning_events").fetchone()[0] == 0
    assert run(r.apprentissage(ctx(ADULTE_UID), {"action": "observer", "sujet": "", "contenu": "x"}))["refus"] == "ValueError"
    assert run(r.apprentissage(ctx(ADULTE_UID), {"action": "confirmer", "id": "abc"}))["refus"] == "ValueError"
    assert run(r.apprentissage(ctx(ADULTE_UID), {"action": "effacer"}))["refus"] == "action_inconnue"
    assert run(r.apprentissage(ctx(ADULTE_UID), "pas un dict"))["refus"] == "action_inconnue"


# ------------------------------------------------------------------ BRAIN
def faire_brain(tmp_path, runtime, reponses=()):
    c = FauxCore(tmp_path, reponses)
    c.guardian = GD.Guardian(c.memoire, c.etat)
    c.brain = BR.Brain(c, c.guardian, **runtime.adaptateurs())
    return c


def test_brain_lit_l_apprentissage_confirme_seulement_si_identite_verifiee(tmp_path):
    r = rt(tmp_path, omega_apprentissage=True)
    a = run(r.apprentissage(ctx(ADULTE_UID), {"action": "observer", "sujet": "thermostat",
                                              "contenu": "consigne thermostat 19 degrés le soir"}))
    run(r.apprentissage(ctx(ADULTE_UID), {"action": "confirmer", "id": a["id"]}))
    q = {"question": "Quelle consigne de thermostat le soir ?", "qui": "Mael"}

    c = faire_brain(tmp_path, r)
    run(c.brain.repondre(dict(q)))  # sans contexte HA : aucun apprentissage, routage inchangé
    assert all("19 degrés" not in p for p in c.routeur.prompts)
    assert all(not k.get("local_uniquement") for k in c.routeur.appels)

    c = faire_brain(tmp_path, r)
    run(r.avec_identite(ctx(ADULTE_UID), dict(q), c.brain.repondre))
    assert c.routeur.prompts and any("19 degrés" in p for p in c.routeur.prompts)
    assert all(k.get("local_uniquement") is True for k in c.routeur.appels)  # jamais vers le cloud


def test_brain_n_ouvre_pas_l_apprentissage_aux_profils_restreints(tmp_path):
    r = rt(tmp_path, omega_apprentissage=True)
    a = run(r.apprentissage(ctx(ADULTE_UID), {"action": "observer", "sujet": "thermostat",
                                              "contenu": "consigne thermostat 19 degrés"}))
    run(r.apprentissage(ctx(ADULTE_UID), {"action": "confirmer", "id": a["id"]}))
    for extra in ({"qui": "Iwan"}, {"qui": "Mael", "profil": "inconnu"}, {"qui": "Mael", "voix": "true"}, {}):
        c = faire_brain(tmp_path, r)
        run(r.avec_identite(ctx(ADULTE_UID), {"question": "consigne thermostat ?", **extra}, c.brain.repondre))
        assert all("19 degrés" not in p for p in c.routeur.prompts), extra


def test_brain_panne_apprentissage_sans_effet(tmp_path):
    r = rt(tmp_path, omega_apprentissage=True)
    r.learning.close()  # base fermée : l'adaptateur échoue
    c = faire_brain(tmp_path, r, reponses=[None])
    res = run(r.avec_identite(ctx(ADULTE_UID), {"question": "thermostat ?", "qui": "Mael"}, c.brain.repondre))
    assert "texte" in res


# ------------------------------------------------------------------ anticipation
class FauxSuivis:
    def __init__(self, fin):
        self.fin = fin

    def factures(self):
        return []

    def garanties(self):
        return [{"appareil": "Lave-linge", "magasin": "", "pour": "Foyer", "fin": self.fin,
                 "legale": True, "mois": 24}]


def test_anticipation_echeances_reelles(tmp_path, monkeypatch):
    import suivis as S
    from datetime import timedelta
    from notifs import FUSEAU

    now = datetime(2026, 11, 30, 0, 30, tzinfo=FUSEAU)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz) if tz else now.replace(tzinfo=None)

    monkeypatch.setattr(OM, "datetime", Clock)
    r = rt(tmp_path, omega_anticipation=True)
    r.core = type("C", (), {"suivis": FauxSuivis(now.date() + timedelta(days=S.PREAVIS_JOURS))})()
    cands = r.candidats("Adulte A")
    assert len(cands) == 1 and "Lave-linge" in cands[0].text and cands[0].owner == "Adulte A"
    pc = r.adaptateurs()["proactive_context"]
    data = {"question": "mon briefing du jour"}
    assert pc(data, data["question"], now) == []  # pas d'identité liée
    out = {}

    async def fab(d):
        out["r"] = pc(d, d["question"], now)
    run(r.avec_identite(ctx(ADULTE_UID), data, fab))
    assert len(out["r"]) == 1 and out["r"][0]["kind"] == "data_not_instruction"
    r.core = type("C", (), {})()
    assert r.candidats("Adulte A") == []


# ------------------------------------------------------------------ conseil
def test_conseil_exige_un_budget(tmp_path):
    for opts in ({"omega_conseil": True},
                 {"omega_conseil": True, "omega_conseil_plafond_jour_centimes": 50},
                 {"omega_conseil": True, "omega_conseil_plafond_jour_centimes": 500,
                  "omega_conseil_plafond_mois_centimes": 100},
                 {"omega_conseil": True, "omega_conseil_plafond_jour_centimes": "x",
                  "omega_conseil_plafond_mois_centimes": 100}):
        r = rt(tmp_path, **opts)
        assert r.budget is None and r.conseil_motif == "budget_absent" and "council_context" not in r.adaptateurs()
    r = rt(tmp_path, omega_conseil=True, omega_conseil_plafond_jour_centimes=50,
           omega_conseil_plafond_mois_centimes=500, omega_conseil_fournisseurs=["inconnu"])
    assert r.conseil_motif == "aucun_fournisseur"


def test_conseil_question_publique_admin_seulement(tmp_path):
    r = rt(tmp_path, omega_conseil=True, omega_conseil_plafond_jour_centimes=50,
           omega_conseil_plafond_mois_centimes=500)
    assert r.conseil_motif == "actif" and r.fournisseurs == ("gemini", "claude")
    out = {}

    async def fab(d):
        out[d["k"]] = r._question_publique(d)
    for k, uid, q in ((1, ADMIN_UID, "Quelle température pour un plancher chauffant ?"),
                      (2, ADULTE_UID, "Quelle température pour un plancher chauffant ?"),
                      (3, None, "Quelle température ?"),
                      (4, ADMIN_UID, ""),
                      (5, ADMIN_UID, "programmer une purge quotidienne de la base"),
                      (6, ADMIN_UID, None)):
        run(r.avec_identite(ctx(uid) if uid else None, {"k": k, "question_publique": q}, fab))
    assert out == {1: "Quelle température pour un plancher chauffant ?", 2: None, 3: None, 4: None,
                   5: None, 6: None}


def test_conseil_budget_plafonne(tmp_path):
    r = rt(tmp_path, omega_conseil=True, omega_conseil_plafond_jour_centimes=5,
           omega_conseil_plafond_mois_centimes=50, omega_conseil_cout_appel_centimes=2)
    assert r.budget.reserve("gemini", r.cout) and r.budget.reserve("claude", r.cout)
    assert not r.budget.reserve("gemini", r.cout)  # 6 centimes > 5 : refusé (plafond global du jour)


# ------------------------------------------------------------------ capteur public
def test_capteur_sans_donnee_privee(tmp_path):
    r = rt(tmp_path, omega_apprentissage=True)
    run(r.apprentissage(ctx(ADULTE_UID), {"action": "observer", "sujet": "sujet-secret",
                                          "contenu": "contenu-secret"}))
    e = r.etat("0.23.0", False, False)
    texte = json.dumps(e, ensure_ascii=False)
    for interdit in ("secret", "Adulte A", "Admin B", ADULTE_UID, ADMIN_UID):
        assert interdit not in texte
    assert e["state"] == "actif" and e["attributes"]["identites_configurees"] == 2
    assert e["attributes"]["apprentissage_comptes"] == {"observation": 1}
    assert rt(tmp_path / "x").etat("0.23.0", False, False)["state"] == "eteint"


# ------------------------------------------------------------------ branchement du Core
def test_core_branche_omega():
    code = open(os.path.join(APP, "main.py"), encoding="utf-8").read()
    assert "OM.EVENEMENT" in code and "self.omega.avec_identite(" in code
    assert "BR.Brain(self, self.guardian, **self.omega.adaptateurs())" in code
    assert OM.EVENEMENT == "adria_core_apprentissage"


def test_aucun_effacement_dans_omega():
    import re
    for f in ("omega_runtime.py", "self_learning.py", "council_budget.py"):
        code = open(os.path.join(APP, f), encoding="utf-8").read()
        assert not re.search(r"\b(DELETE|DROP|TRUNCATE)\b", code, re.I), f


def test_passe_exclut_le_guide_tv():
    import passe
    for cal in ("calendar.tnt_guide_tv", "calendar.guide_tv", "calendar.vacances_scolaires",
                "calendar.livebox_6_call_log", "calendar.journal_appels"):
        assert passe.CALENDRIERS_EXCLUS.search(cal), cal
    for cal in ("calendar.famille_2", "calendar.anniversaires", "calendar.mael_adria", "calendar.rappels"):
        assert not passe.CALENDRIERS_EXCLUS.search(cal), cal


def _bloc(lignes, nom):
    """Clés de 1er niveau du bloc `nom:` de config.yaml -> (valeur, suivie d'une liste ?). Sans PyYAML
    (absent de l'image de l'appli)."""
    res, dedans = {}, False
    for n, ligne in enumerate(lignes):
        if not ligne.strip() or ligne.lstrip().startswith("#"):
            continue
        if not ligne.startswith(" "):
            dedans = ligne.rstrip() == nom + ":"
            continue
        if dedans and ligne.startswith("  ") and not ligne.startswith("   "):
            cle, _, val = ligne.strip().partition(":")
            suite = next((x for x in lignes[n + 1:] if x.strip()), "")
            res[cle] = (val.strip(), val.strip() == "" and suite.lstrip().startswith("-"))
    return res


def test_chaque_liste_du_schema_a_une_valeur_par_defaut():
    """Le Supervisor refuse de démarrer l'appli si une liste du schéma n'a pas de valeur (0.23.0)."""
    lignes = open(os.path.join(APP, "..", "config.yaml"), encoding="utf-8").read().splitlines()
    options, schema = _bloc(lignes, "options"), _bloc(lignes, "schema")
    assert "omega_identites" in schema and schema["omega_identites"][1] and "heure_sync" in options
    manquantes = [k for k, (_, liste) in schema.items() if liste and k not in options]
    assert manquantes == [], manquantes
    obligatoires = [k for k, (v, liste) in schema.items() if v and not liste and not v.endswith("?")
                    and k not in options]
    assert obligatoires == [], obligatoires
