"""0.27.0 — coffre Obsidian : note du jour écrite une fois, consignes lues en local, pour un adulte.

Données FICTIVES uniquement. Le coffre des tests est un dossier temporaire (le vrai doit être dans /media).
"""

import asyncio
import json
import os
import re
import sys
from datetime import date, timedelta

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import brain as BR  # noqa: E402
import confidentialite as CF  # noqa: E402
import guardian as GD  # noqa: E402
import main  # noqa: E402
import obsidian as OB  # noqa: E402
from hybrid_privacy import local_required  # noqa: E402
from store import Memoire  # noqa: E402

APP = os.path.join(os.path.dirname(__file__), "..", "app")
JOUR = date(2026, 12, 4)
ALLUME = {OB.INTER_JOURNAL: "on", OB.INTER_CONSIGNES: "on"}


def run(c):
    return asyncio.new_event_loop().run_until_complete(c)


class FauxGuardian:
    def __init__(self, arret=False):
        self.arret = arret

    async def arret_urgence(self):
        return self.arret


class FauxCore:
    version = "0.27.0"
    archive = "/media/adria_memoire"

    def __init__(self, tmp_path, etats=None, arret=False):
        self.memoire = Memoire(str(tmp_path / "core.db"))
        self.etats = dict(etats or {})
        self.guardian = FauxGuardian(arret)
        self.capteurs = []

    async def etat(self, e):
        return self.etats.get(e)

    async def publier_capteur(self, entite, etat):
        self.capteurs.append((entite, json.loads(json.dumps(etat))))


def agent(tmp_path, etats=ALLUME, arret=False, opts=None):
    c = FauxCore(tmp_path, etats, arret)
    ob = OB.Obsidian(c, opts or {}, str(tmp_path / "obsidian.db"))
    assert ob.coffre == OB.COFFRE_DEFAUT
    ob.coffre = str(tmp_path / "coffre")  # le vrai coffre est dans /media
    return c, ob


def remplir(c, jour=JOUR):
    j, veille = jour.isoformat(), (jour - timedelta(days=1)).isoformat()
    m = c.memoire
    m.ajouter("adria_jarvis_episodes", [{"summary": f"[ven. {jour:%d/%m/%Y}] Journée calme, quart du matin.",
                                         "date": j}])
    m.ajouter("adria_jarvis_episodes", [{"summary": f"[ven. {jour:%d/%m/%Y}] L'alarme a sonné à 14h.", "date": j}])
    m.ajouter("adria_journal_interieur", [{"summary": f"[ven. {jour:%d/%m}] Je retiens le calme du soir.",
                                           "date": j}])
    m.ajouter("famille", [{"summary": f"Journée d'école du {j} : Sam : malade aujourd'hui (pas d'école). "
                                      "Alex : 08:00 → 16:30 · 6 cours", "date": j}])
    m.ajouter("souvenirs_famille", [{"summary": f"Souvenir de famille du {jour:%d/%m/%Y} : Alex a gagné son match",
                                     "date": j}])
    m.ajouter("historique", [
        {"summary": f"{jour - timedelta(days=1):%d/%m} 22:10 Alex : à la maison", "description": "person.alex",
         "date": veille},
        {"summary": f"{jour:%d/%m} 07:42 Alex : absent", "description": "person.alex", "date": j},
        {"summary": f"{jour:%d/%m} 09:00 Alex : Travail secret", "description": "person.alex", "date": j},
        {"summary": f"{jour:%d/%m} 17:10 Alex : à la maison", "description": "person.alex", "date": j},
        {"summary": f"{jour:%d/%m} 18:00 Lumière : allumé", "description": "light.salon", "date": j},
        {"summary": f"{jour:%d/%m} 08:30 Sam : à la maison", "description": "person.sam", "date": j},
    ])


def ecrire(base, rel, texte, mode="w"):
    chemin = os.path.join(base, *rel.split("/"))
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as f:
        f.write(texte)
    return chemin


def fichiers(racine):
    return sorted(os.path.relpath(os.path.join(d, f), racine) for d, _, fs in os.walk(racine) for f in fs)


# ===================================================================== chemin du coffre
def test_coffre_valide_et_refus():
    assert OB.valider_coffre(None) == "/media/adria_obsidian"
    assert OB.valider_coffre("/media/coffre/") == "/media/coffre"
    for mauvais in ("/tmp/coffre", "/media", "media/coffre", "/media/../etc", "/media/adria_memoire/x",
                    "/media/adria_documents", "/media/adria_core_ancres", 42, "/media/a\x00b", "C:\\media\\x"):
        with pytest.raises(OB.CoffreRefuse):
            OB.valider_coffre(mauvais)
    with pytest.raises(OB.CoffreRefuse):  # l'archive dans le coffre, ou le coffre dans l'archive
        OB.valider_coffre("/media/perso", "/media/perso/archive")
    with pytest.raises(OB.CoffreRefuse):
        OB.valider_coffre("/media/perso/coffre", "/media/perso")


def test_coffre_refuse_bloque_tout(tmp_path):
    c = FauxCore(tmp_path, ALLUME)
    ob = OB.Obsidian(c, {"obsidian_coffre": "/media/adria_memoire/coffre"}, str(tmp_path / "o.db"))
    assert ob.coffre is None and ob.erreur == "coffre_refuse"
    assert run(ob.ecrire_jour(JOUR))["refus"] == "coffre_refuse"
    assert run(ob.relire())["refus"] == "coffre_refuse"
    assert run(ob.contexte_brain("garage")) == []


# ===================================================================== note du jour
def test_note_du_jour_sections_et_filtres(tmp_path):
    c, ob = agent(tmp_path)
    remplir(c)
    r = run(ob.ecrire_jour(JOUR))
    assert r["ok"] and r["statut"] == "ecrite" and r["chemin"] == "ADRIA/Journal/2026/12/2026-12-04.md"
    texte = open(os.path.join(ob.coffre, "ADRIA", "Journal", "2026", "12", "2026-12-04.md"), encoding="utf-8").read()
    assert texte.startswith("---\ntype: journal\ndate: 2026-12-04\nauteur: ADRIA Core\nversion: 0.27.0\n---\n")
    assert "# Vendredi 4 décembre 2026" in texte
    ordre = [texte.index(t) for t in ("## Carnet du soir", "## Arrivées et départs", "## Journée des enfants",
                                      "## Souvenirs gardés", "## Journal intérieur")]
    assert ordre == sorted(ordre)
    assert "Journée calme, quart du matin." in texte and "[ven." not in texte
    assert "- Alex : 07:42 départ · 17:10 retour" in texte  # la veille : à la maison
    assert "- Sam : 08:30 retour" in texte
    assert "Travail" not in texte and "Lumière" not in texte  # aucune zone, que des personnes
    assert "alarme" not in texte.lower() and "malade" not in texte.lower()  # ni sécurité ni santé
    assert "Sam : pas d'école aujourd'hui" in texte
    assert "- Alex a gagné son match" in texte and "Je retiens le calme du soir." in texte
    assert r["ecartees"] == 1 and r["sections"] == 5
    assert os.path.isfile(os.path.join(ob.coffre, "ADRIA", "LISEZ-MOI.md"))
    assert not os.path.exists(os.path.join(ob.coffre, "Pour ADRIA"))  # le journal ne touche pas aux consignes
    assert not any(".tmp" in f for f in fichiers(ob.coffre))


def test_carnet_fait_par_ha_sans_date(tmp_path):
    c, ob = agent(tmp_path)
    c.memoire.ajouter("adria_jarvis_episodes", [{"summary": "[ven. 04/12/2026] Carnet écrit par HA."},
                                                {"summary": "[jeu. 03/12/2026] Autre jour."}])
    texte, comptes = ob.contenu_jour(JOUR)
    assert "Carnet écrit par HA." in texte and "Autre jour" not in texte and comptes["sections"] == 1


def test_note_jamais_reecrite(tmp_path):
    c, ob = agent(tmp_path)
    remplir(c)
    chemin = ecrire(ob.coffre, "ADRIA/Journal/2026/12/2026-12-04.md", "Mes annotations à moi\n")
    avant = open(chemin, "rb").read()
    r = run(ob.ecrire_jour(JOUR))
    assert r["ok"] and r["statut"] == "existe"
    assert open(chemin, "rb").read() == avant
    assert run(ob.ecrire_jour(JOUR))["statut"] == "existe"


def test_journal_vide_rien_ecrit(tmp_path):
    c, ob = agent(tmp_path)
    r = run(ob.ecrire_jour(JOUR))
    assert r["statut"] == "vide" and not os.path.exists(ob.coffre)


@pytest.mark.parametrize("etat", [None, "off", "unknown", "unavailable", "ON"])
def test_interrupteur_eteint_absent_ou_illisible(tmp_path, etat):
    c, ob = agent(tmp_path, {OB.INTER_JOURNAL: etat, OB.INTER_CONSIGNES: etat})
    remplir(c)
    assert run(ob.ecrire_jour(JOUR))["refus"] == "interrupteur"
    assert run(ob.rattraper(JOUR + timedelta(days=1))) == []
    assert run(ob.ecrire_bilan("Bilan", JOUR))["refus"] == "interrupteur"
    assert run(ob.relire())["refus"] == "interrupteur"
    assert run(ob.contexte_brain("garage voiture")) == []
    assert not os.path.exists(ob.coffre)
    assert not os.path.exists(tmp_path / "obsidian.db")  # aucune base créée tant que tout est éteint
    run(ob.publier())
    assert c.capteurs[-1][1]["state"] == "eteint"
    assert not os.path.exists(tmp_path / "obsidian.db")


def test_arret_d_urgence(tmp_path):
    c, ob = agent(tmp_path, arret=True)
    remplir(c)
    assert run(ob.ecrire_jour(JOUR))["refus"] == "arret_urgence"
    assert run(ob.ecrire_jour(JOUR, essai=True))["refus"] == "arret_urgence"
    assert run(ob.relire(essai=True))["refus"] == "arret_urgence"
    assert run(ob.contexte_brain("garage")) == []
    assert not os.path.exists(ob.coffre)


def test_liens_symboliques_refuses(tmp_path):
    c, ob = agent(tmp_path)
    remplir(c)
    ailleurs = tmp_path / "ailleurs"
    ailleurs.mkdir()
    os.symlink(ailleurs, ob.coffre)
    assert run(ob.ecrire_jour(JOUR))["refus"] == "ecriture_impossible"
    assert list(ailleurs.iterdir()) == []
    os.unlink(ob.coffre)
    os.makedirs(ob.coffre)
    os.symlink(ailleurs, os.path.join(ob.coffre, "ADRIA"))
    assert run(ob.ecrire_jour(JOUR))["refus"] == "ecriture_impossible"
    assert list(ailleurs.iterdir()) == []
    assert run(ob.publier()) is None and c.capteurs[-1][1]["attributes"]["erreur"] == "ecriture_impossible"


def test_ecriture_confinee_a_adria(tmp_path):
    for rel in ("Pour ADRIA/x.md", "../x.md", "/etc/x.md", "ADRIA/../x.md", "x.md", ""):
        with pytest.raises(OB.CoffreRefuse):
            OB.ecrire_sans_ecraser(str(tmp_path), rel, "x")
    assert OB.ecrire_sans_ecraser(str(tmp_path), "ADRIA/a.md", "un") == "ecrite"
    assert OB.ecrire_sans_ecraser(str(tmp_path), "ADRIA/a.md", "deux") == "existe"
    assert open(tmp_path / "ADRIA" / "a.md", encoding="utf-8").read() == "un"


def test_ecriture_sans_lien_physique(tmp_path, monkeypatch):
    def refus(*a):
        raise PermissionError("pas de lien physique")
    monkeypatch.setattr(OB.os, "link", refus)
    assert OB.ecrire_sans_ecraser(str(tmp_path), "ADRIA/a.md", "un") == "ecrite"
    assert OB.ecrire_sans_ecraser(str(tmp_path), "ADRIA/a.md", "deux") == "existe"
    assert open(tmp_path / "ADRIA" / "a.md", encoding="utf-8").read() == "un"
    assert fichiers(tmp_path) == ["ADRIA/a.md"]


def test_rattrapage_7_jours_au_plus(tmp_path):
    c, ob = agent(tmp_path)
    auj = JOUR
    for k in range(0, 10):
        remplir(c, auj - timedelta(days=k))
    ecrits = run(ob.rattraper(auj))
    assert [r["date"] for r in ecrits] == [(auj - timedelta(days=k)).isoformat() for k in range(7, 0, -1)]
    assert not os.path.exists(os.path.join(ob.coffre, *OB.chemin_note(auj).split("/")))  # aujourd'hui : le soir
    assert not os.path.exists(os.path.join(ob.coffre, *OB.chemin_note(auj - timedelta(days=8)).split("/")))
    assert run(ob.rattraper(auj)) == []  # rien à refaire


def test_mouvements_jour_de_changement_d_heure():
    lignes = [{"texte": "25/10 01:50 Alex : absent", "detail": "person.alex", "date": "2026-10-25"},
              {"texte": "25/10 02:10 Alex : à la maison", "detail": "person.alex", "date": "2026-10-25"},
              {"texte": "25/10 02:05 Alex : absent", "detail": "person.alex", "date": "2026-10-25"}]
    # ordre d'arrivée conservé (heure répétée la nuit du passage à l'heure d'hiver)
    assert OB.mouvements(lignes, date(2026, 10, 25)) == [("Alex", ["01:50 départ", "02:10 retour", "02:05 départ"])]


def test_bilan_une_fois_sans_ligne_sensible(tmp_path):
    c, ob = agent(tmp_path)
    r = run(ob.ecrire_bilan("🧠 Bilan\nTout va bien.\nAlarme : 3 armements.\nSanté : rien.", JOUR))
    assert r["statut"] == "ecrite" and r["chemin"] == "ADRIA/Bilans/2026/2026-S49.md" and r["ecartees"] == 2
    texte = open(os.path.join(ob.coffre, "ADRIA", "Bilans", "2026", "2026-S49.md"), encoding="utf-8").read()
    assert "Tout va bien." in texte and "larme" not in texte and "Santé" not in texte
    assert "semaine: 2026-S49" in texte
    assert run(ob.ecrire_bilan("Autre", JOUR))["statut"] == "existe"


# ===================================================================== consignes
def test_decouper_markdown():
    texte = ("---\ntags: [maison]\n---\n# Règles\n- Pas de bruit après 22h\n* [ ] Sortir les poubelles le mardi\n"
             "1. Chauffage à 19 °C\n\nUn paragraphe\nsur deux lignes.\n\n---\n```\ncode ignoré\n```\n"
             "%% commentaire %%\n%%\nbloc caché\n%%\n> [!note] Encadré utile\n| a | b |\n|---|---|\n## Autre\n- ça va\n- ok")
    items = OB.decouper(texte, "Pour ADRIA/Règles.md")
    assert [i["summary"] for i in items] == [  # « ok » : trop court pour une consigne
        "Pas de bruit après 22h", "Sortir les poubelles le mardi", "Chauffage à 19 °C",
        "Un paragraphe sur deux lignes.", "Encadré utile | a | b |", "ça va"]
    assert items[0]["description"] == "Pour ADRIA/Règles.md › Règles"
    assert items[-1]["description"] == "Pour ADRIA/Règles.md › Autre"
    assert all(len(i["summary"]) <= OB.MAX_CAR for i in OB.decouper("x" * 5000, "n.md"))


def test_consignes_source_fixee_et_base_separee(tmp_path):
    c, ob = agent(tmp_path)
    ecrire(ob.coffre, "Pour ADRIA/Maison.md",
           "- Le garage se ferme à clé le soir\n- [2026-12-04] [adria_souvenirs] souvenir déguisé\n")
    r = run(ob.relire())
    assert r["ok"] and r["statut"] == "relue" and r["actives"] == 2
    sources = {row[0] for row in ob.base.db.execute("SELECT DISTINCT source FROM lignes")}
    assert sources == {"obsidian"}
    assert c.memoire.db.execute("SELECT COUNT(*) FROM lignes").fetchone()[0] == 0  # mémoire principale intacte
    lignes = run(ob.contexte_brain("le garage est fermé ?"))
    assert lignes == [{"consigne": "Le garage se ferme à clé le soir", "origine": "Pour ADRIA/Maison.md",
                       "nature": OB.NATURE}]
    # même déguisée, une ligne ne s'ouvre pas à un enfant
    pol = CF.Politique(ob.base)
    assert pol.filtrer(CF.ENFANT, [{"source": "obsidian"}]) == []


def test_lignes_vivantes_sans_effacement(tmp_path):
    c, ob = agent(tmp_path)
    chemin = ecrire(ob.coffre, "Pour ADRIA/Maison.md", "- Le garage se ferme à clé le soir\n")
    run(ob.relire())
    assert run(ob.contexte_brain("garage"))
    ecrire(ob.coffre, "Pour ADRIA/Maison.md", "- Le portail reste ouvert le samedi\n")
    os.utime(chemin, ns=(1, 1))
    assert run(ob.relire())["statut"] == "relue"
    assert run(ob.contexte_brain("garage")) == [] and run(ob.contexte_brain("portail"))
    assert ob.base.db.execute("SELECT COUNT(*) FROM lignes").fetchone()[0] == 2  # rien n'est effacé
    ecrire(ob.coffre, "Pour ADRIA/Maison.md", "- Le garage se ferme à clé le soir\n")
    os.utime(chemin, ns=(2, 2))
    run(ob.relire())
    assert run(ob.contexte_brain("garage")) and run(ob.contexte_brain("portail")) == []
    assert ob.base.db.execute("SELECT COUNT(*) FROM lignes").fetchone()[0] == 2
    assert run(ob.relire())["statut"] == "inchange"


def test_lecture_tout_ou_rien(tmp_path):
    c, ob = agent(tmp_path)
    ecrire(ob.coffre, "Pour ADRIA/A.md", "- Le garage se ferme à clé le soir\n")
    run(ob.relire())
    lecture = ob.base.meta("lecture")
    ecrire(ob.coffre, "Pour ADRIA/B.md", "- Une nouvelle consigne sur le jardin\n")
    ecrire(ob.coffre, "Pour ADRIA/C.md", b"\xff\xfe pas de l'UTF-8", mode="wb")
    r = run(ob.relire())
    assert r["refus"] == "lecture_incomplete" and ob.erreur == "lecture_incomplete"
    assert ob.base.meta("lecture") == lecture  # l'heure n'avance pas
    assert ob.base.db.execute("SELECT COUNT(*) FROM lignes").fetchone()[0] == 1  # rien d'ajouté à moitié
    assert run(ob.contexte_brain("garage")) and run(ob.contexte_brain("jardin")) == []
    os.unlink(os.path.join(ob.coffre, "Pour ADRIA", "C.md"))
    assert run(ob.relire())["statut"] == "relue" and ob.erreur is None
    assert run(ob.contexte_brain("jardin"))


def test_fichiers_ignores_et_limites(tmp_path, monkeypatch):
    c, ob = agent(tmp_path)
    base = ob.coffre
    ecrire(base, "Pour ADRIA/Bon.md", "- Consigne valable sur le portail\n")
    ecrire(base, "Pour ADRIA/Gros.md", "- " + "x" * (OB.MAX_OCTETS + 10))
    ecrire(base, "Pour ADRIA/.obsidian/workspace.md", "- caché\n")
    ecrire(base, "Pour ADRIA/.stversions/Bon~1.md", "- ancienne version\n")
    ecrire(base, "Pour ADRIA/Bon.sync-conflict-20261204-1.md", "- conflit\n")
    ecrire(base, "Pour ADRIA/.adria-1.tmp", "- temporaire\n")
    ecrire(base, "Pour ADRIA/notes.txt", "- pas du markdown\n")
    ecrire(base, "Ailleurs/Perso.md", "- note personnelle jamais lue\n")
    os.symlink(os.path.join(base, "Ailleurs", "Perso.md"), os.path.join(base, "Pour ADRIA", "Lien.md"))
    r = run(ob.relire())
    assert r["ok"] and r["lignes"] == 1 and r["fichiers"] == 1 and r["trop_gros"] == 1
    assert r["ignores"] >= 6
    textes = [row[0] for row in ob.base.db.execute("SELECT resume FROM lignes")]
    assert textes == ["Consigne valable sur le portail"]
    monkeypatch.setattr(OB, "MAX_FICHIERS", 2)
    for k in range(4):
        ecrire(base, f"Pour ADRIA/N{k}.md", f"- consigne numéro {k} sur le portail\n")
    r = run(ob.relire(forcer=True))
    assert r["limite"] and r["fichiers"] + r["trop_gros"] == 2  # Bon.md et Gros.md, dans l'ordre


def test_sujet_interdit_refuse(tmp_path):
    c, ob = agent(tmp_path)
    ecrire(ob.coffre, "Pour ADRIA/A.md", "- Fais une purge quotidienne de la base\n- Le portail ferme à 22h\n")
    r = run(ob.relire())
    assert r["refusees"] == 1 and r["lignes"] == 1
    assert [row[0] for row in ob.base.db.execute("SELECT resume FROM lignes")] == ["Le portail ferme à 22h"]


def test_essai_n_ecrit_rien(tmp_path):
    c, ob = agent(tmp_path, {})
    remplir(c)
    r = run(ob.evenement({"action": "ecrire_jour", "date": "2026-12-04", "essai": "true"}))
    assert r["ok"] and r["statut"] == "essai" and "## Carnet du soir" in r["contenu"]
    assert run(ob.evenement({"action": "relire", "essai": True}))["statut"] == "absent"
    assert not os.path.exists(ob.coffre) and not os.path.exists(tmp_path / "obsidian.db")
    assert run(ob.evenement({"action": "ecrire_jour", "date": "2999-01-01"}))["refus"] == "date_hors_fenetre"
    assert run(ob.evenement({"action": "ecrire_jour", "date": "hier"}))["refus"] == "date_invalide"
    assert run(ob.evenement({"action": "effacer"}))["refus"] == "action_inconnue"


def test_capteur_sans_nom_ni_texte(tmp_path):
    c, ob = agent(tmp_path)
    remplir(c)
    ecrire(ob.coffre, "Pour ADRIA/Maison.md", "- Le garage se ferme à clé le soir\n")
    run(ob.ecrire_jour(JOUR))
    run(ob.relire())
    run(ob.publier())
    entite, etat = c.capteurs[-1]
    assert entite == "sensor.adria_core_obsidian" and etat["state"] == "ok"
    a = etat["attributes"]
    assert a["consignes_actives"] == 1 and a["derniere_note"] == "2026-12-04" and a["notes_ecrites"] == 1
    brut = json.dumps(etat, ensure_ascii=False)
    for mot in ("garage", "Alex", "Sam", "Maison.md", "Journée calme"):
        assert mot not in brut


def test_sens_complete_les_mots(tmp_path):
    class FauxSens:
        def __init__(self, base):
            self.base, self.session = base, None

        async def _query_vector(self, q, delai):
            return [1.0, 0.0]

        def classer(self, v, n):
            return [(r[0], 0.9) for r in self.base.db.execute("SELECT id FROM lignes ORDER BY id")]

        async def indexer(self, **k):
            return {}

    etats = {**ALLUME, OB.INTER_SENS: "on"}
    c = FauxCore(tmp_path, etats)
    ob = OB.Obsidian(c, {}, str(tmp_path / "o.db"), sens_classe=FauxSens)
    ob.coffre = str(tmp_path / "coffre")
    chemin = ecrire(ob.coffre, "Pour ADRIA/A.md", "- Le portail se ferme le soir\n")
    run(ob.relire())
    assert run(ob.contexte_brain("la barrière de l'entrée"))[0]["consigne"] == "Le portail se ferme le soir"
    ecrire(ob.coffre, "Pour ADRIA/A.md", "- Autre chose\n")
    os.utime(chemin, ns=(5, 5))
    run(ob.relire())
    assert [x["consigne"] for x in run(ob.contexte_brain("la barrière de l'entrée"))] == ["Autre chose"]


# ===================================================================== BRAIN, confidentialité
class FauxRouteur:
    def __init__(self):
        self.prompts, self.appels = [], []

    async def demander(self, prompt, profondeur="rapide", tache="adria", **k):
        self.prompts.append(prompt)
        self.appels.append(k)
        return {"ok": True, "moteur": "ollama", "data": json.dumps(
            {"action": "repondre", "type": "maison", "reponse": "Le garage se ferme à clé le soir.",
             "preuves": ["O1"]})}


def brain_core(tmp_path, etats=None):
    from evolution import Evolution
    from procedures import Procedures
    c, ob = agent(tmp_path, {**ALLUME, "input_boolean.adria_core_brain": "on",
                             "input_boolean.adria_core_arret_urgence": "off", **(etats or {})})
    c.politique = CF.Politique(c.memoire)
    c.procedures = Procedures(c.memoire)
    c.evolution = Evolution(c.memoire)
    c.routeur = FauxRouteur()

    async def chercher_tout(*a, **k):
        return await main.Core.chercher_tout(c, *a, **k)
    c.chercher_tout = chercher_tout
    c.guardian = GD.Guardian(c.memoire, c.etat)
    c.brain = BR.Brain(c, c.guardian)
    c.brain.consignes = ob.contexte_brain
    ecrire(ob.coffre, "Pour ADRIA/Maison.md", "- Le garage se ferme à clé le soir\n")
    run(ob.relire())
    return c, ob


def test_brain_consigne_adulte_en_local(tmp_path):
    c, ob = brain_core(tmp_path)
    r = run(c.brain.repondre({"question": "le garage se ferme quand ?", "qui": "Mael"}))
    assert r["ok"] and c.routeur.appels and all(a.get("local_uniquement") is True for a in c.routeur.appels)
    assert "Le garage se ferme à clé le soir" in c.routeur.prompts[0]
    assert OB.NATURE in c.routeur.prompts[0]


@pytest.mark.parametrize("data", [
    {"question": "le garage se ferme quand ?", "qui": "Ryan"},
    {"question": "le garage se ferme quand ?", "qui": "Mael", "profil": "enfant"},
    {"question": "le garage se ferme quand ?"},
    {"question": "le garage se ferme quand ?", "qui": "Mael", "voix": True},
])
def test_brain_pas_de_consigne_hors_adulte_ou_a_la_voix(tmp_path, data):
    c, ob = brain_core(tmp_path)
    run(c.brain.repondre(data))
    assert not any("se ferme à clé" in p for p in c.routeur.prompts)


def test_brain_consignes_coupees_avec_l_interrupteur(tmp_path):
    c, ob = brain_core(tmp_path)
    c.etats[OB.INTER_CONSIGNES] = "off"
    run(c.brain.repondre({"question": "le garage se ferme quand ?", "qui": "Mael"}))
    assert not any("se ferme à clé" in p for p in c.routeur.prompts)
    assert not any(a.get("local_uniquement") for a in c.routeur.appels)


def test_banc_ne_lit_pas_les_consignes(tmp_path):
    c, ob = brain_core(tmp_path)
    run(c.brain.repondre({"question": "le garage se ferme quand ?", "qui": "Mael"}, banc=True))
    assert not any("se ferme à clé" in p for p in c.routeur.prompts)


def test_hybrid_privacy_et_profils():
    assert local_required({}, [{"source": "obsidian"}])
    assert local_required({"local_uniquement": False}, [{"source": "obsidian"}])
    pol = CF.Politique(Memoire(":memory:"), ["menus", "obsidian"], ["obsidian", "procedures"])
    assert pol.autorisees[CF.ENFANT] == ("menus",) and pol.autorisees[CF.INCONNU] == ("procedures",)
    assert not pol.peut_lire(CF.ENFANT, "obsidian") and not pol.peut_lire(CF.INCONNU, "obsidian")


def test_aucune_suppression_sql():
    code = open(os.path.join(APP, "obsidian.py"), encoding="utf-8").read()
    assert not re.search(r"\b(DELETE\s+FROM|DROP\s+TABLE|TRUNCATE)\b", code, re.I)


def test_option_coffre_dans_la_configuration():
    cfg = open(os.path.join(APP, "..", "config.yaml"), encoding="utf-8").read()
    assert "  obsidian_coffre: /media/adria_obsidian\n" in cfg and "  obsidian_coffre: str?\n" in cfg


# ===================================================================== branchements du Core (main.py)
class ObsidianEspion:
    def __init__(self):
        self.appels = []

    async def ecrire_jour(self, *a, **k):
        self.appels.append("ecrire_jour")

    async def ecrire_bilan(self, texte, *a, **k):
        self.appels.append(("ecrire_bilan", texte))

    async def nuit(self):
        self.appels.append("nuit")

    async def publier(self):
        self.appels.append("publier")

    async def evenement(self, data):
        return {"ok": True, "vu": data}


class CoreEspion:
    def __init__(self, carnet_ok=True, bilan=None):
        self.obsidian = ObsidianEspion()
        ok = carnet_ok

        class Memoire:
            async def carnet(self, essai=False, forcer=False):
                return {"ok": ok, "essai": essai}
        self.agent_memoire = Memoire()

        class Bilan:
            async def envoyer(self, data=None):
                return bilan
        self.bilan = Bilan()

    async def appel(self, *a, **k):
        return {}

    async def publier_etat(self):
        pass

    async def synchroniser(self):
        pass

    async def etat(self, e):
        return "off"

    async def reprendre_procedures(self):
        pass

    async def indexer_sens(self, *a, **k):
        pass

    class _Habitudes:
        def calculer(self):
            pass

        async def publier(self):
            pass
    habitudes = _Habitudes()


def test_core_note_apres_un_carnet_reussi_seulement():
    c = CoreEspion(carnet_ok=True)
    run(main.Core.faire_carnet(c, {}))
    assert c.obsidian.appels == ["ecrire_jour", "publier"]
    for data, ok in (({"essai": "true"}, True), ({}, False)):
        c = CoreEspion(carnet_ok=ok)
        run(main.Core.faire_carnet(c, data))
        assert c.obsidian.appels == []  # essai ou carnet raté : la nuit rattrapera


def test_core_bilan_et_nuit():
    c = CoreEspion(bilan={"texte": "Bilan fictif", "essai": False})
    run(main.Core.bilan_dimanche(c, {}))
    assert c.obsidian.appels == [("ecrire_bilan", "Bilan fictif"), "publier"]
    c = CoreEspion(bilan={"texte": "Bilan fictif", "essai": True})
    run(main.Core.bilan_dimanche(c, {}))
    assert c.obsidian.appels == []
    c = CoreEspion(bilan={"envoye": False, "raison": "pas dimanche"})
    run(main.Core.bilan_dimanche(c, {}))
    assert c.obsidian.appels == []


def test_core_evenement_sans_coffre():
    c = CoreEspion()
    assert run(main.Core.obsidian_evenement(c, {"action": "etat"})) == {"ok": True, "vu": {"action": "etat"}}
    c.obsidian = None
    assert run(main.Core.obsidian_evenement(c, {"action": "etat"}))["refus"] == "coffre_indisponible"


def test_core_nuit_rattrape_et_relit():
    c = CoreEspion()
    run(main.Core.nuit(c))
    assert c.obsidian.appels == ["nuit"]
