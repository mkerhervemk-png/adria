"""OMEGA 0.23.0 — intégration réelle des adaptateurs OMEGA dans le Core.

Tout est ÉTEINT par défaut (options de l'appli). Rien n'élargit un droit existant :
- Identité : uniquement `context.user_id`, posé par Home Assistant lui-même sur l'événement (le contenu de
  l'événement — `qui`, `owner`, `profil` — n'est JAMAIS une preuve d'identité). Correspondance HA -> personne
  dans l'option privée `omega_identites` (jamais dans le dépôt). Une voix (Alexa) n'est jamais une identité.
- Apprentissage (F08) : journal isolé `/data/adria_omega.db`, ajout seul ; observer / confirmer / révoquer
  par la personne vérifiée elle-même ; sujets interdits refusés avant toute écriture. Rien n'est recopié dans
  la mémoire conversationnelle. BRAIN ne lit que les apprentissages CONFIRMÉS, en local uniquement.
- Anticipation (F09) : briefing à la demande (jamais de notification), à partir des vraies échéances du Core
  (fins d'engagement, fins de garantie) ; heures de silence signalées.
- Conseil multi-IA (F10) : administrateur vérifié, question publique EXPLICITE (`question_publique`), budget
  persistant obligatoire ; jamais de données du foyer envoyées ; avis non fiables, jamais d'action.
- Capteur public `sensor.adria_core_omega` : comptes et états seulement, aucun contenu ni nom.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from contextvars import ContextVar
from datetime import datetime, timedelta

import confidentialite as CF
from council_budget import CouncilBudget
from council_context import CouncilContext
from learning_context import LearningContext
from proactive_context import ProactiveContext
from proactive_intelligence import Candidate
from self_learning import SelfLearning
from verified_context import VerifiedContext

LOG = logging.getLogger("adria_core")
CAPTEUR = "sensor.adria_core_omega"
EVENEMENT = "adria_core_apprentissage"
ROLES = {"adulte": "adult", "admin": "admin"}
FOURNISSEURS_CONSEIL = ("gemini", "claude")
MICRO_PAR_CENTIME = 10_000
_ROLE: ContextVar = ContextVar("adria_omega_role", default=None)


class Identites:
    """HA user_id -> (nom, rôle). Entrée invalide ignorée (fermé par défaut)."""

    def __init__(self, entrees) -> None:
        self._table: dict[str, tuple[str, str]] = {}
        self.quarts: dict[str, str] = {}
        self.agendas: dict[str, str] = {}
        for e in entrees if isinstance(entrees, list) else []:
            if not isinstance(e, dict):
                continue
            uid, nom, role = (str(e.get(k) or "").strip() for k in ("ha_user_id", "nom", "role"))
            if uid and nom and len(uid) <= 64 and len(nom) <= 200 and role in ROLES and uid not in self._table:
                self._table[uid] = (nom, ROLES[role])
                entity = e.get("entite_quart")
                if isinstance(entity, str) and re.fullmatch(r"input_select\.[a-z0-9_]+", entity):
                    self.quarts[uid] = entity
                calendar = e.get("agenda_briefing")
                if isinstance(calendar, str) and re.fullmatch(r"calendar\.[a-z0-9_]+", calendar):
                    self.agendas[uid] = calendar
        self._owners = Counter(name.casefold() for name, _ in self._table.values())

    def __len__(self) -> int:
        return len(self._table)

    def depuis_contexte(self, contexte, *, prive=False) -> tuple[str, str] | None:
        if not isinstance(contexte, dict):
            return None
        uid = contexte.get("user_id")
        identity = self._table.get(uid) if isinstance(uid, str) else None
        if prive and identity and self._owners[identity[0].casefold()] != 1:
            return None
        return identity


def _entier_positif(v) -> int | None:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if 0 < n <= 10**6 else None


class OmegaRuntime:
    def __init__(self, core, opts: dict, chemin_base: str) -> None:
        self.core = core
        self.identites = Identites(opts.get("omega_identites") or [])
        self.verifie = VerifiedContext()
        self.apprentissage_actif = opts.get("omega_apprentissage") is True
        self.anticipation_actif = opts.get("omega_anticipation") is True
        self.chemin = chemin_base
        self.learning: SelfLearning | None = None
        self.budget: CouncilBudget | None = None
        self.conseil_motif = "eteint"
        self.dernier: dict = {}
        if self.apprentissage_actif:
            self.learning = SelfLearning(chemin_base)
        if opts.get("omega_conseil") is True:
            self._preparer_conseil(opts)

    # ---------------------------------------------------------------- conseil
    def _preparer_conseil(self, opts: dict) -> None:
        jour = _entier_positif(opts.get("omega_conseil_plafond_jour_centimes"))
        mois = _entier_positif(opts.get("omega_conseil_plafond_mois_centimes"))
        cout = _entier_positif(opts.get("omega_conseil_cout_appel_centimes")) or 2
        if not jour or not mois or jour > mois:
            self.conseil_motif = "budget_absent"  # budget obligatoire en production
            return
        brut = opts.get("omega_conseil_fournisseurs") or list(FOURNISSEURS_CONSEIL)
        fournisseurs = tuple(dict.fromkeys(p for p in brut if isinstance(p, str) and p in
                                           ("gemini", "gemini_lite", "claude", "openai", "copilot")))[:3]
        if not fournisseurs:
            self.conseil_motif = "aucun_fournisseur"
            return
        plafonds = (jour * MICRO_PAR_CENTIME, mois * MICRO_PAR_CENTIME)
        self.budget = CouncilBudget(self.chemin, {p: plafonds for p in fournisseurs}, plafonds)
        self.fournisseurs = fournisseurs
        self.cout = cout * MICRO_PAR_CENTIME
        self.conseil_motif = "actif"

    def _question_publique(self, data: dict):
        ident = self.verifie_courant(data)
        if ident is None or ident[1] != "admin":
            return None
        q = data.get("question_publique")
        if not isinstance(q, str) or not q.strip() or CF.sujet_interdit(q):
            return None
        return q.strip()

    # ---------------------------------------------------------------- identité
    def verifie_courant(self, data: dict) -> tuple[str, str] | None:
        nom = self.verifie.resolve(data)
        role = _ROLE.get()
        return (nom, role[1]) if nom and role and role[0] is data else None

    async def avec_identite(self, contexte, data: dict, fabrique):
        """Exécute `fabrique(data)` avec l'identité HA vérifiée liée à CETTE requête (si connue)."""
        if not isinstance(data, dict):
            data = {}
        ident = self.identites.depuis_contexte(contexte)
        if ident is None:
            return await fabrique(data)
        nom, role = ident
        jeton = _ROLE.set((data, role))
        try:
            with self.verifie.bind(data, nom, role=role):
                return await fabrique(data)
        finally:
            _ROLE.reset(jeton)

    # ---------------------------------------------------------------- adaptateurs BRAIN
    def adaptateurs(self) -> dict:
        res = {}
        if self.learning is not None:
            res["learning_context"] = LearningContext(self.learning, self.verifie.resolve)
        if self.anticipation_actif:
            res["proactive_context"] = ProactiveContext(self.verifie.resolve, self.candidats)
        if self.budget is not None:
            res["council_context"] = CouncilContext(
                self._question_publique, self.budget, {p: self.cout for p in self.fournisseurs},
                self.fournisseurs)
        return res

    def candidats(self, owner: str, *, maintenant=None) -> list[Candidate]:
        """Échéances réelles du Core (abonnements, garanties) pour aujourd'hui. Lecture seule."""
        from notifs import FUSEAU
        import suivis as S
        maintenant = maintenant or datetime.now(FUSEAU)
        jour = maintenant.date()
        sv = getattr(self.core, "suivis", None)
        if sv is None:
            return []
        try:
            messages = S.rappels(sv.factures(), sv.garanties(), jour)
        except Exception:
            LOG.warning("OMEGA : échéances illisibles")
            return []
        debut = maintenant.replace(hour=0, minute=0, second=0, microsecond=0)
        return [Candidate(owner=owner, key=f"suivi:{i}:{m[:40]}", text=m, observed=debut,
                          due=debut, expires=debut + timedelta(days=1)) for i, m in enumerate(messages)]

    # ---------------------------------------------------------------- événement apprentissage
    async def apprentissage(self, contexte, data: dict) -> dict:
        data = data if isinstance(data, dict) else {}
        res = {"req_id": str(data.get("req_id") or "")[:64], "ok": False}
        if self.learning is None:
            return {**res, "refus": "apprentissage_eteint"}
        ident = self.identites.depuis_contexte(contexte)
        if ident is None:
            return {**res, "refus": "identite_non_verifiee"}
        owner = ident[0]
        action = str(data.get("action") or "").strip().lower()
        try:
            if action in ("observer", "hypothese"):
                sujet, contenu = str(data.get("sujet") or ""), str(data.get("contenu") or "")
                preuve = str(data.get("preuve") or "déclaré par la personne vérifiée dans Home Assistant")
                if CF.sujet_interdit(sujet + " " + contenu + " " + preuve):
                    return {**res, "refus": "sujet_interdit"}
                i = self.learning.observe(owner, sujet, contenu, preuve, hypothesis=action == "hypothese")
                res.update(ok=True, id=i, etat="hypothesis" if action == "hypothese" else "observation")
            elif action in ("confirmer", "revoquer"):
                preuve = str(data.get("preuve") or f"{action} par la personne vérifiée dans Home Assistant")
                if CF.sujet_interdit(preuve):
                    return {**res, "refus": "sujet_interdit"}
                i = self.learning.transition(owner, int(data.get("id")),
                                             "confirmed" if action == "confirmer" else "revoked",
                                             preuve, human_verified=True)
                res.update(ok=True, id=i, etat="confirmed" if action == "confirmer" else "revoked")
            elif action == "lister":
                res.update(ok=True,
                           en_attente=[{"id": r[0], "sujet": r[1], "contenu": r[2][:300], "etat": r[3]}
                                       for r in self.learning.heads(owner)][-20:],
                           confirmes=[{"id": r[0], "sujet": r[1], "contenu": r[2][:300]}
                                      for r in self.learning.confirmed(owner)][-20:])
            else:
                return {**res, "refus": "action_inconnue"}
        except (ValueError, TypeError, PermissionError) as e:
            return {**res, "refus": type(e).__name__, "detail": str(e)[:120]}
        self.dernier = {"action": action, "ok": res["ok"], "quand": datetime.now().isoformat(timespec="seconds")}
        return res

    # ---------------------------------------------------------------- capteur public
    def etat(self, version: str, backup_actif: bool, strict: bool) -> dict:
        comptes = {}
        if self.learning is not None:
            try:
                comptes = self.learning.counts()
            except Exception:
                comptes = {"erreur": 1}
        return {"state": "actif" if (self.learning or self.anticipation_actif or self.budget) else "eteint",
                "attributes": {
                    "friendly_name": "ADRIA — OMEGA", "icon": "mdi:brain", "version": version,
                    "identites_configurees": len(self.identites),
                    "apprentissage": self.learning is not None, "apprentissage_comptes": comptes,
                    "anticipation": self.anticipation_actif, "conseil": self.conseil_motif,
                    "sauvegarde_omega": backup_actif, "ingress_strict": strict,
                    "voix_personnalisee": False, "api_agents_exposee": False,
                    "dernier_apprentissage": {k: v for k, v in self.dernier.items() if k != "id"}}}
