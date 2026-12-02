"""Passerelle d'action validée (0.26.0) — étape 5 « Encadrer l'autonomie ».

Chaîne complète, ÉTEINTE par défaut (option `omega_actions`) :

    proposition  ->  accord authentifié  ->  exécution unique  ->  vérification  ->  retour arrière

- Proposition : une personne VÉRIFIÉE (adulte ou admin, via `context.user_id` posé par Home Assistant)
  propose une action précise : domaine, service, entité. Le contenu de l'événement ne prouve jamais
  l'identité. L'action reçoit une empreinte SHA-256 de sa forme canonique et expire après PROPOSITION_TTL.
- Périmètre pilote : actions réversibles non sensibles seulement. Services `turn_on` / `turn_off` sur les
  domaines de PILOTE, sans aucun paramètre, et seulement pour les entités listées dans l'option privée
  `omega_actions_entites`. Le Guardian contrôle d'abord la demande. Il refuse les entités sensibles, les
  garde-fous d'ADRIA et les demandes pendant l'arrêt d'urgence, et il garde la décision dans son journal
  chaîné. L'état précédent doit être exactement « on » ou « off », sinon l'action n'est pas réversible et
  la proposition est refusée.
- Accord : seul un ADMINISTRATEUR vérifié peut accorder. L'accord doit reprendre l'empreinte de
  l'action, sinon il est refusé. Il est consommé de façon atomique (UPDATE conditionnel) : un second accord,
  un accord après expiration ou un accord sur une autre action est refusé.
- Exécution : le Guardian est consulté à nouveau juste avant l'appel, car l'arrêt d'urgence peut avoir
  été activé entre-temps. Si l'entité n'est plus dans l'état observé à la proposition, rien n'est exécuté.
  Après l'appel, l'état obtenu est relu et comparé à l'état attendu.
- Retour arrière : un administrateur vérifié peut l'utiliser une fois, pendant RETOUR_TTL, pour rétablir
  l'état d'avant. Si l'entité a été modifiée par quelqu'un d'autre depuis l'exécution, rien n'est touché.
- Incidents (échec, écart constaté, retour arrière impossible) : MAX_INCIDENTS en INCIDENTS_FENETRE
  suspendent la passerelle (règle des mandats ADRIA « Confiance », non contournable par option).
- Journal d'actions en ajout seul dans la base OMEGA. Chaque accord exécuté est aussi inscrit dans le
  journal chaîné du Guardian.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

import guardian as G

LOG = logging.getLogger("adria_core")
EVENEMENT = "adria_core_action"
PROPOSITION_TTL = timedelta(minutes=5)
RETOUR_TTL = timedelta(hours=1)
INCIDENTS_FENETRE = timedelta(days=7)
MAX_INCIDENTS = 2
MAX_ENTITES = 50
# Domaines pilotes : on/off réversibles, sans effet de sécurité. Aucune donnée de service acceptée.
PILOTE = ("light", "switch", "fan", "input_boolean")
INVERSE = {"turn_on": "turn_off", "turn_off": "turn_on"}
ATTENDU = {"turn_on": "on", "turn_off": "off"}
SERVICE_POUR = {"on": "turn_on", "off": "turn_off"}
# Boutons de notification : le contexte HA du clic (compte du téléphone) prouve l'identité, jamais le texte.
BOUTON_OK, BOUTON_NON = "ADRIA_ACTION_OK", "ADRIA_ACTION_NON"
BOUTON = re.compile(r"^(ADRIA_ACTION_OK|ADRIA_ACTION_NON)\|([0-9a-f]{16})\|([0-9a-f]{64})$")

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS action_proposition ("
    " id TEXT PRIMARY KEY, cree TEXT NOT NULL, expire TEXT NOT NULL, auteur TEXT NOT NULL,"
    " domaine TEXT NOT NULL, service TEXT NOT NULL, entite TEXT NOT NULL, empreinte TEXT NOT NULL,"
    " etat_avant TEXT NOT NULL, statut TEXT NOT NULL, approbateur TEXT, approuve TEXT, etat_apres TEXT,"
    " termine TEXT, annule_par TEXT, annule TEXT)",
    "CREATE TABLE IF NOT EXISTS action_journal ("
    " id INTEGER PRIMARY KEY, quand TEXT NOT NULL, proposition TEXT, evenement TEXT NOT NULL,"
    " qui TEXT, detail TEXT, incident INTEGER NOT NULL DEFAULT 0)",
    "CREATE TRIGGER IF NOT EXISTS action_journal_ajout_seul_maj BEFORE UPDATE ON action_journal"
    " BEGIN SELECT RAISE(ABORT, 'journal en ajout seul'); END",
    "CREATE TRIGGER IF NOT EXISTS action_journal_ajout_seul_suppr BEFORE DELETE ON action_journal"
    " BEGIN SELECT RAISE(ABORT, 'journal en ajout seul'); END",
)


def empreinte(domaine: str, service: str, entite: str, etat_avant: str, pid: str) -> str:
    canon = json.dumps({"id": pid, "domaine": domaine, "service": service, "entite": entite,
                        "etat_avant": etat_avant}, sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(canon.encode()).hexdigest()


def _maintenant() -> datetime:
    return datetime.now(timezone.utc)


class ActionGateway:
    """`core` fournit `etat(entity_id)` et `appel(methode, chemin, donnees)` ; `guardian` décide."""

    def __init__(self, core, guardian, identites, chemin: str, opts: dict, *,
                 horloge=_maintenant, pause=asyncio.sleep, essais_verification: int = 6) -> None:
        self.core = core
        self.guardian = guardian
        self.identites = identites
        self.horloge = horloge
        self.pause = pause
        self.essais = max(1, int(essais_verification))
        self.actif = opts.get("omega_actions") is True
        notifier = opts.get("omega_actions_notifier")
        self.notifier = notifier if isinstance(notifier, str) and re.fullmatch(
            r"notify\.mobile_app_[a-z0-9_]+", notifier) else None
        brut = opts.get("omega_actions_entites") or []
        self.entites = frozenset(
            e.strip().lower() for e in (brut if isinstance(brut, list) else [])[:MAX_ENTITES]
            if isinstance(e, str) and re.fullmatch(r"[a-z_]+\.[a-z0-9_]+", e.strip().lower())
            and e.strip().lower().split(".", 1)[0] in PILOTE and G.entite_autorisee(e))
        self.verrou = asyncio.Lock()
        self.db = None  # éteinte : aucune base créée, aucun fichier touché
        if self.actif:
            self.db = sqlite3.connect(chemin, timeout=5, isolation_level=None)
            for ordre in SCHEMA:
                self.db.execute(ordre)

    # ------------------------------------------------------------------ outils internes
    def _iso(self, t: datetime | None = None) -> str:
        return (t or self.horloge()).isoformat(timespec="seconds")

    def _journal(self, pid, evenement: str, qui: str, detail: str = "", incident: bool = False) -> None:
        self.db.execute("INSERT INTO action_journal (quand, proposition, evenement, qui, detail, incident)"
                        " VALUES (?, ?, ?, ?, ?, ?)", (self._iso(), pid, evenement, qui, detail[:200], int(incident)))

    def incidents_recents(self) -> int:
        if self.db is None:
            return 0
        depuis = self._iso(self.horloge() - INCIDENTS_FENETRE)
        return self.db.execute("SELECT COUNT(*) FROM action_journal WHERE incident = 1 AND quand >= ?",
                               (depuis,)).fetchone()[0]

    def suspendue(self) -> bool:
        return self.incidents_recents() >= MAX_INCIDENTS

    def _ligne(self, pid: str) -> dict | None:
        cur = self.db.execute("SELECT * FROM action_proposition WHERE id = ?", (pid,))
        r = cur.fetchone()
        return dict(zip([c[0] for c in cur.description], r)) if r else None

    async def _guardian(self, entite: str, service: str, mission: str) -> G.Decision:
        """Le Guardian classe `service_ha` : seule une décision ACTION « besoin d'accord » est acceptable."""
        try:
            return await self.guardian.decider("service_ha", "adulte",
                                               {"entity_id": entite, "service": service}, mission)
        finally:
            self.guardian.fin_mission(mission)

    async def _etat_stable(self, entite: str, attendu: str) -> str | None:
        etat = None
        for i in range(self.essais):
            etat = await self.core.etat(entite)
            if etat == attendu:
                return etat
            if i + 1 < self.essais:
                await self.pause(0.5)
        return etat

    # ------------------------------------------------------------------ point d'entrée
    async def traiter(self, contexte, data) -> dict:
        data = data if isinstance(data, dict) else {}
        res = {"req_id": str(data.get("req_id") or "")[:64], "ok": False}
        if not self.actif:
            return {**res, "refus": "actions_eteintes"}
        ident = self.identites.depuis_contexte(contexte, prive=True)
        if ident is None:
            return {**res, "refus": "identite_non_verifiee"}
        operation = str(data.get("operation") or "").strip().lower()
        async with self.verrou:  # une seule opération à la fois : pas de course entre deux accords
            try:
                if operation == "proposer":
                    return {**res, **await self.proposer(ident, data)}
                if operation == "approuver":
                    return {**res, **await self.approuver(ident, data)}
                if operation == "refuser":
                    return {**res, **self.refuser(ident, data)}
                if operation == "annuler":
                    return {**res, **await self.annuler(ident, data)}
                if operation == "lister":
                    return {**res, **self.lister(ident)}
            except sqlite3.Error:
                LOG.exception("Passerelle d'action : base indisponible")
                return {**res, "refus": "base_indisponible"}
        return {**res, "refus": "operation_inconnue"}

    # ------------------------------------------------------------------ étapes
    async def proposer(self, ident, data: dict) -> dict:
        nom, _ = ident
        if self.suspendue():
            return {"refus": "suspendue_incidents"}
        domaine, service = str(data.get("domaine") or ""), str(data.get("service") or "")
        entite = str(data.get("entite") or "").strip().lower()
        if set(data) - {"operation", "req_id", "domaine", "service", "entite"}:
            return {"refus": "parametres_non_admis"}  # pas de données de service : action précise et bornée
        if domaine not in PILOTE or service not in INVERSE or not entite.startswith(domaine + "."):
            return {"refus": "hors_perimetre_pilote"}
        if entite not in self.entites:
            return {"refus": "entite_non_autorisee"}
        pid = uuid.uuid4().hex[:16]
        d = await self._guardian(entite, service, "action:" + pid)
        if d.classe != G.ACTION or not d.besoin_accord:
            return {"refus": "guardian", "raison": d.raison}
        avant = await self.core.etat(entite)
        if avant not in SERVICE_POUR:
            return {"refus": "etat_non_reversible"}
        if avant == ATTENDU[service]:
            return {"refus": "deja_dans_cet_etat"}
        maintenant = self.horloge()
        h = empreinte(domaine, service, entite, avant, pid)
        self.db.execute(
            "INSERT INTO action_proposition (id, cree, expire, auteur, domaine, service, entite, empreinte,"
            " etat_avant, statut) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'proposee')",
            (pid, self._iso(maintenant), self._iso(maintenant + PROPOSITION_TTL), nom, domaine, service, entite,
             h, avant))
        self._journal(pid, "proposee", nom, f"{domaine}.{service} {entite}")
        await self._notifier(pid, h, domaine, service, entite, nom)
        return {"ok": True, "id": pid, "empreinte": h, "expire": self._iso(maintenant + PROPOSITION_TTL),
                "action": {"domaine": domaine, "service": service, "entite": entite, "etat_avant": avant}}

    async def approuver(self, ident, data: dict) -> dict:
        nom, role = ident
        if role != "admin":
            return {"refus": "accord_reserve_admin"}
        pid, h = str(data.get("id") or ""), str(data.get("empreinte") or "")
        ligne = self._ligne(pid)
        if ligne is None:
            return {"refus": "proposition_inconnue"}
        if ligne["empreinte"] != h:
            self._journal(pid, "accord_refuse", nom, "empreinte differente")
            return {"refus": "empreinte_differente"}
        if self.suspendue():
            return {"refus": "suspendue_incidents"}
        maintenant = self._iso()
        # Consommation ATOMIQUE de l'accord : une seule ligne passe de « proposee » à « en_cours ».
        n = self.db.execute(
            "UPDATE action_proposition SET statut = 'en_cours', approbateur = ?, approuve = ?"
            " WHERE id = ? AND empreinte = ? AND statut = 'proposee' AND expire > ?",
            (nom, maintenant, pid, h, maintenant)).rowcount
        if n != 1:
            if ligne["statut"] == "proposee":
                self.db.execute("UPDATE action_proposition SET statut = 'expiree', termine = ? WHERE id = ?"
                                " AND statut = 'proposee'", (maintenant, pid))
                self._journal(pid, "expiree", nom)
                return {"refus": "proposition_expiree"}
            return {"refus": "deja_utilisee", "statut": ligne["statut"]}
        self._journal(pid, "accordee", nom)
        return await self._executer(ligne, nom)

    async def _executer(self, ligne: dict, nom: str) -> dict:
        pid, entite, service, domaine = ligne["id"], ligne["entite"], ligne["service"], ligne["domaine"]

        def clore(statut: str, apres=None, incident: bool = False, detail: str = "", **k) -> dict:
            self.db.execute("UPDATE action_proposition SET statut = ?, etat_apres = ?, termine = ? WHERE id = ?",
                            (statut, apres, self._iso(), pid))
            self._journal(pid, statut, nom, detail, incident)
            return {"ok": statut == "executee", "id": pid, "statut": statut, "etat_apres": apres, **k}

        d = await self._guardian(entite, service, "execution:" + pid)
        if d.classe != G.ACTION or not d.besoin_accord:
            return clore("bloquee", detail=d.raison, refus="guardian", raison=d.raison)
        actuel = await self.core.etat(entite)
        if actuel != ligne["etat_avant"]:
            return clore("perimee", actuel, detail="etat change depuis la proposition", refus="etat_change")
        # L'accord authentifié est inscrit dans le journal chaîné du Guardian AVANT l'appel réel.
        trace = G.Decision(True, G.ACTION, f"accord authentifié {pid} ({ligne['empreinte'][:12]})")
        if not self.guardian.noter("execution:" + pid, "admin", "service_ha", trace):
            return clore("bloquee", detail="journal guardian indisponible", refus="journal_guardian")
        try:
            await self.core.appel("POST", f"/services/{domaine}/{service}", {"entity_id": entite})
        except Exception as e:
            return clore("echec", incident=True, detail=type(e).__name__, refus="appel_impossible")
        apres = await self._etat_stable(entite, ATTENDU[service])
        if apres != ATTENDU[service]:
            return clore("ecart", apres, incident=True, detail=f"attendu {ATTENDU[service]}",
                         refus="resultat_non_verifie")
        return clore("executee", apres, retour_possible_jusqua=self._iso(self.horloge() + RETOUR_TTL))

    async def _notifier(self, pid, h, domaine, service, entite, auteur) -> None:
        """Notification à boutons vers le téléphone de l'admin (option). Un échec n'annule pas la proposition."""
        if self.notifier is None:
            return
        verbe = "allumer" if service == "turn_on" else "éteindre"
        try:
            await self.core.appel("POST", "/services/notify/" + self.notifier.split(".", 1)[1], {
                "title": "ADRIA — accord demandé",
                "message": f"{auteur} propose de {verbe} {entite}. Valable 5 min, une seule fois.",
                "data": {"tag": "adria_action_" + pid, "channel": "ADRIA actions", "actions": [
                    {"action": f"{BOUTON_OK}|{pid}|{h}", "title": "Accorder"},
                    {"action": f"{BOUTON_NON}|{pid}|{h}", "title": "Refuser"}]}})
        except Exception as e:
            LOG.warning("Passerelle d'action : notification non envoyée (%s)", type(e).__name__)

    async def recevoir_notification(self, contexte, data) -> dict | None:
        """Clic sur un bouton de notification. None si l'action ne concerne pas la passerelle."""
        m = BOUTON.match(str((data or {}).get("action") or "")) if isinstance(data, dict) else None
        if m is None:
            return None
        operation = "approuver" if m.group(1) == BOUTON_OK else "refuser"
        return await self.traiter(contexte, {"operation": operation, "id": m.group(2), "empreinte": m.group(3)})

    def refuser(self, ident, data: dict) -> dict:
        nom, role = ident
        pid = str(data.get("id") or "")
        ligne = self._ligne(pid)
        if ligne is None:
            return {"refus": "proposition_inconnue"}
        if role != "admin" and ligne["auteur"] != nom:
            return {"refus": "non_autorise"}
        n = self.db.execute("UPDATE action_proposition SET statut = 'refusee', termine = ? WHERE id = ?"
                            " AND statut = 'proposee'", (self._iso(), pid)).rowcount
        if n != 1:
            return {"refus": "deja_utilisee", "statut": ligne["statut"]}
        self._journal(pid, "refusee", nom)
        return {"ok": True, "id": pid, "statut": "refusee"}

    async def annuler(self, ident, data: dict) -> dict:
        """Retour arrière unique de l'action exécutée `id`."""
        nom, role = ident
        if role != "admin":
            return {"refus": "retour_reserve_admin"}
        pid = str(data.get("id") or "")
        ligne = self._ligne(pid)
        if ligne is None:
            return {"refus": "proposition_inconnue"}
        if ligne["statut"] != "executee":
            return {"refus": "rien_a_annuler", "statut": ligne["statut"]}
        if self.horloge() > datetime.fromisoformat(ligne["termine"]) + RETOUR_TTL:
            return {"refus": "retour_expire"}
        entite, avant = ligne["entite"], ligne["etat_avant"]
        service = SERVICE_POUR[avant]
        d = await self._guardian(entite, service, "retour:" + pid)
        if d.classe != G.ACTION or not d.besoin_accord:
            return {"refus": "guardian", "raison": d.raison}
        actuel = await self.core.etat(entite)
        if actuel != ligne["etat_apres"]:
            # Quelqu'un a modifié l'entité depuis : on ne l'écrase pas.
            self._journal(pid, "retour_refuse", nom, f"etat actuel {actuel}")
            return {"refus": "etat_modifie_depuis", "etat_actuel": actuel}
        n = self.db.execute("UPDATE action_proposition SET statut = 'annulation', annule_par = ?, annule = ?"
                            " WHERE id = ? AND statut = 'executee'", (nom, self._iso(), pid)).rowcount
        if n != 1:
            return {"refus": "deja_utilisee"}
        if not self.guardian.noter("retour:" + pid, "admin", "service_ha",
                                   G.Decision(True, G.ACTION, f"retour arrière authentifié {pid}")):
            self.db.execute("UPDATE action_proposition SET statut = 'executee' WHERE id = ?", (pid,))
            return {"refus": "journal_guardian"}
        try:
            await self.core.appel("POST", f"/services/{ligne['domaine']}/{service}", {"entity_id": entite})
            obtenu = await self._etat_stable(entite, avant)
        except Exception as e:
            obtenu, detail = None, type(e).__name__
        else:
            detail = f"etat {obtenu}"
        ok = obtenu == avant
        self.db.execute("UPDATE action_proposition SET statut = ? WHERE id = ?",
                        ("annulee" if ok else "annulation_echouee", pid))
        self._journal(pid, "annulee" if ok else "annulation_echouee", nom, detail, incident=not ok)
        return {"ok": ok, "id": pid, "statut": "annulee" if ok else "annulation_echouee", "etat": obtenu}

    def lister(self, ident) -> dict:
        nom, role = ident
        sql = ("SELECT id, cree, auteur, domaine, service, entite, statut, empreinte, expire FROM action_proposition"
               + ("" if role == "admin" else " WHERE auteur = ?") + " ORDER BY cree DESC LIMIT 20")
        lignes = self.db.execute(sql, () if role == "admin" else (nom,)).fetchall()
        cles = ("id", "cree", "auteur", "domaine", "service", "entite", "statut", "empreinte", "expire")
        return {"ok": True, "propositions": [dict(zip(cles, r)) for r in lignes]}

    # ------------------------------------------------------------------ capteur public (comptes seulement)
    def etat(self) -> dict:
        comptes = dict(self.db.execute("SELECT statut, COUNT(*) FROM action_proposition GROUP BY statut")) \
            if self.db is not None else {}
        return {"actif": self.actif, "entites_pilote": len(self.entites), "suspendue": self.suspendue(),
                "incidents_7j": self.incidents_recents(), "comptes": comptes}
