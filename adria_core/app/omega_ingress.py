"""Private OMEGA panel on the existing authenticated Supervisor Ingress."""
import asyncio
import json
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from urllib.parse import urlencode

from aiohttp import ClientError, web

import confidentialite as CF
from notifs import FUSEAU
from proactive_intelligence import briefing
from web import INGRESS_IP, page

UID_HEADER = "X-Remote-User-Id"
NO_STORE = {"Cache-Control": "no-store"}
SESSION_TTL = 20 * 60
MAX_SESSIONS = 64


def _calendar_time(boundary, *, all_day):
    if not isinstance(boundary, dict):
        return None
    value = boundary.get("date" if all_day else "dateTime")
    if not isinstance(value, str):
        return None
    try:
        if all_day:
            return datetime.combine(date.fromisoformat(value), datetime.min.time(), FUSEAU)
        when = datetime.fromisoformat(value)
        return when.astimezone(FUSEAU) if when.utcoffset() is not None else None
    except (ValueError, OverflowError):
        return None

ADMIN_PANEL = """
<h2>Conversation privée</h2>
<form id="brain">
  <label for="question">Question</label><br>
  <textarea id="question" name="question" required maxlength="600" rows="3"></textarea><br>
  <label><input type="checkbox" name="suite"> Relier à la question précédente</label><br>
  <button>Interroger ADRIA</button>
</form>
<h2>Conseil multi-IA</h2>
<form id="conseil">
  <label>Question publique <textarea name="question_publique" maxlength="600" required></textarea></label><br>
  <label><input type="checkbox" name="autoriser_cloud" required> Autoriser l’envoi de cette question publique aux fournisseurs configurés</label><br>
  <button>Consulter</button>
</form>
<h2>Diagnostic ADRIA</h2>
<form id="diagnostic"><button>Afficher les problèmes observés</button></form>
<h2>Carnet du soir</h2>
<form id="carnet"><button>Lire le dernier carnet</button></form>
"""

PANEL = """
<h2>Préparer ma journée</h2>
<form id="briefing"><button>Afficher mon briefing</button></form>
<h2>Actions validées</h2>
<form id="action">
  <label>Opération <select name="operation">
    <option value="lister">Lister</option><option value="proposer">Proposer</option>
    <option value="approuver">Accorder (admin)</option><option value="refuser">Refuser</option>
    <option value="annuler">Retour arrière (admin)</option>
  </select></label><br>
  <label>Domaine <select name="domaine"><option>light</option><option>switch</option><option>fan</option>
    <option>input_boolean</option></select></label>
  <label>Service <select name="service"><option value="turn_on">allumer</option>
    <option value="turn_off">éteindre</option></select></label><br>
  <label>Entité <input name="entite" maxlength="120"></label><br>
  <label>Identifiant <input name="id" maxlength="16"></label>
  <label>Empreinte <input name="empreinte" maxlength="64"></label><br>
  <button>Envoyer</button>
</form>
<h2>Apprentissages personnels</h2>
<form id="apprentissage">
  <label>Action <select name="action">
    <option value="lister">Lister</option><option value="observer">Ajouter</option>
    <option value="confirmer">Confirmer</option><option value="revoquer">Révoquer</option>
  </select></label><br>
  <label>Sujet <input name="sujet" maxlength="200"></label><br>
  <label>Contenu <textarea name="contenu" maxlength="2000"></textarea></label><br>
  <label>ID de l’observation <input name="id" type="number" min="1"></label><br>
  <button>Valider</button>
</form>
<pre id="result" aria-live="polite" style="white-space:pre-wrap"></pre>
<script>
const output = document.getElementById("result");
for (const form of document.querySelectorAll("form")) {
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const button = form.querySelector("button");
    button.disabled = true;
    output.textContent = "En cours…";
    const body = Object.fromEntries(new FormData(form));
    body.suite = body.suite === "on";
    body.autoriser_cloud = body.autoriser_cloud === "on";
    try {
      const response = await fetch("omega/" + form.id, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify(body), cache: "no-store"
      });
      const result = await response.json();
      const details = Object.fromEntries(Object.entries(result).filter(([key, value]) =>
        ["preuves", "contradictions", "plan", "sans_contexte_precedent", "service_indisponible"].includes(key)
        && (Array.isArray(value) ? value.length : value)));
      output.textContent = result.texte
        ? result.texte + (Object.keys(details).length ? "\\n\\n" + JSON.stringify(details, null, 2) : "")
        : JSON.stringify(result, null, 2);
    } catch {
      output.textContent = "ADRIA n’a pas pu traiter la demande.";
    } finally { button.disabled = false; }
  });
}
</script>
"""


class OmegaIngress:
    def __init__(self, core):
        self.core = core
        self.runtime = core.omega
        self.previous: dict[str, tuple[float, str]] = {}
        self.brain_lock = asyncio.Lock()
        self.council_lock = asyncio.Lock()

    def routes(self):
        return [
            web.get("/omega", self.panel),
            web.post("/omega/{operation:brain|briefing|apprentissage|conseil|diagnostic|carnet|action}", self.post),
        ]

    def _identity(self, request):
        ids = request.headers.getall(UID_HEADER, [])
        if request.remote != INGRESS_IP or len(ids) != 1:
            raise web.HTTPForbidden()
        context = {"user_id": ids[0]}
        identity = self.runtime.identites.depuis_contexte(context, prive=True)
        if identity is None:
            raise web.HTTPForbidden()
        return context, identity

    async def panel(self, request):
        _, (_, role) = self._identity(request)
        admin = ADMIN_PANEL if role == "admin" else ""
        response = page('<p><a href="./">Formulaires ADRIA</a></p>' + admin + PANEL)
        response.headers.update(NO_STORE)
        return response

    @staticmethod
    def _response(result, status=200):
        return web.json_response(result, status=status, headers=NO_STORE)

    async def post(self, request):
        context, (_, role) = self._identity(request)
        if request.content_type != "application/json":
            return self._response({"ok": False, "refus": "json_requis"}, 415)
        try:
            async with asyncio.timeout(3):
                raw = await request.content.readexactly(8193)
        except asyncio.IncompleteReadError as error:
            raw = error.partial
        except TimeoutError:
            return self._response({"ok": False, "refus": "delai_requete"}, 408)
        if len(raw) > 8192:
            return self._response({"ok": False, "refus": "requete_trop_longue"}, 413)
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            return self._response({"ok": False, "refus": "json_invalide"}, 400)
        operation = request.match_info["operation"]
        if operation in {"brain", "conseil", "diagnostic", "carnet"} and role != "admin":
            raise web.HTTPForbidden()
        if operation == "apprentissage":
            if await self.core.guardian.arret_urgence():
                return self._response({"ok": False, "refus": "arret_urgence"}, 403)
            return self._response(await self.runtime.apprentissage(context, data))
        if operation == "briefing":
            return self._response(await self._briefing(context, role))
        if operation == "conseil":
            return self._response(await self._council(context, data))
        if operation == "diagnostic":
            return self._response(await self._diagnostic())
        if operation == "action":
            return self._response(await self._action(context, data))
        if operation == "carnet":
            if await self.core.guardian.arret_urgence():
                return self._response({"ok": False, "refus": "arret_urgence"}, 403)
            carnet = getattr(getattr(self.core, "agent_memoire", None), "dernier", None)
            carnet = carnet if isinstance(carnet, dict) else {}
            return self._response({"ok": bool(carnet), **{k: carnet.get(k) for k in
                                   ("quand", "carnet", "reflexion", "presences", "moteur")}})
        return await self._brain(context, data)

    CHAMPS_ACTION = {"proposer": ("domaine", "service", "entite"), "approuver": ("id", "empreinte"),
                     "refuser": ("id",), "annuler": ("id",), "lister": ()}

    async def _action(self, context, data):
        """0.26.0 : passerelle d'action. Identité = en-tête Ingress du Supervisor, rôle vérifié par la passerelle."""
        actions = getattr(self.core, "actions", None)
        if actions is None:
            return {"ok": False, "refus": "passerelle_indisponible"}
        operation = str(data.get("operation") or "")
        if operation not in self.CHAMPS_ACTION:
            return {"ok": False, "refus": "operation_inconnue"}
        propre = {"operation": operation, **{k: str(data.get(k) or "").strip() for k in self.CHAMPS_ACTION[operation]}}
        res = await actions.traiter(context, propre)
        publier = getattr(self.core, "publier_omega", None)
        if callable(publier):
            await publier()
        return res

    async def _brain(self, context, data):
        question = data.get("question")
        if not isinstance(question, str) or not question.strip() or len(question) > 600:
            return self._response({"ok": False, "refus": "question_invalide"}, 400)
        if self.brain_lock.locked():
            return self._response({"ok": False, "refus": "mission_en_cours"}, 429)
        async with self.brain_lock:
            uid = context["user_id"]
            now = time.monotonic()
            self.previous = {key: value for key, value in self.previous.items() if value[0] > now}
            previous = self.previous.get(uid) if data.get("suite") is True else None
            request = {"question": question.strip(), "local_uniquement": True}

            async def answer(payload):
                return await self.core.brain.repondre(payload, prive=True,
                    question_precedente=previous[1] if previous else "")

            result = await self.runtime.avec_identite(context, request, answer)
            if result["ok"]:
                self.previous.pop(uid, None)
                if len(self.previous) >= MAX_SESSIONS:
                    self.previous.pop(next(iter(self.previous)))
                self.previous[uid] = (time.monotonic() + SESSION_TTL, question.strip())
            if data.get("suite") is True and previous is None:
                result["sans_contexte_precedent"] = True
            return self._response(result)

    async def _briefing(self, context, role):
        if not self.runtime.anticipation_actif:
            return {"ok": False, "refus": "anticipation_eteinte"}
        mission = uuid.uuid4().hex[:12]
        try:
            decision = await self.core.guardian.decider("agenda", CF.ADULTE, {}, mission)
            if not decision.autorise:
                return {"ok": False, "refus": decision.raison}
            owner, _ = self.runtime.identites.depuis_contexte(context)
            now = datetime.now(FUSEAU)
            candidates = self.runtime.candidats(owner, maintenant=now) if role == "admin" else []
            result = briefing(owner, candidates, now)
            uid = context["user_id"]
            shift, agenda = await asyncio.gather(
                self._shift(self.runtime.identites.quarts.get(uid)),
                self._agenda(self.runtime.identites.agendas.get(uid), now))
            return {"ok": True, "date": now.date().isoformat(), "quart": shift,
                    "quart_disponible": shift is not None, "heures_de_silence": result["quiet_hours"],
                    "echeances": [item.text for item in result["suggestions"]],
                    "agenda": agenda}
        finally:
            self.core.guardian.fin_mission(mission)

    async def _shift(self, entity):
        if not entity:
            return None
        try:
            async with asyncio.timeout(3):
                state = await self.core.etat(entity)
        except (TimeoutError, OSError, ClientError):
            return None
        return state[:80] if isinstance(state, str) and state not in {"unknown", "unavailable", ""} else None

    async def _agenda(self, entity, now):
        if not entity:
            return None
        debut = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = debut + timedelta(days=2)
        query = urlencode({"start": debut.isoformat(), "end": end.isoformat()})
        try:
            async with asyncio.timeout(3):
                events = await self.core.appel("GET", f"/calendars/{entity}?{query}")
        except (TimeoutError, OSError, ClientError):
            return {"etat": "indisponible", "evenements": []}
        if not isinstance(events, list):
            return {"etat": "indisponible", "evenements": []}
        start_utc, end_utc = debut.astimezone(UTC), end.astimezone(UTC)
        rows = []
        for event in events[:100]:
            if not isinstance(event, dict) or not isinstance(event.get("start"), dict):
                continue
            start = event["start"]
            summary = event.get("summary")
            if not isinstance(summary, str) or not summary.strip():
                continue
            all_day = isinstance(start.get("date"), str)
            when = _calendar_time(start, all_day=all_day)
            if when is None:
                continue
            instant = when.astimezone(UTC)
            if instant >= end_utc:
                continue
            if instant < start_utc:
                until = _calendar_time(event.get("end"), all_day=all_day)
                if until is None or until.astimezone(UTC) <= start_utc:
                    continue
            rows.append((instant, summary.strip()[:120], when, all_day))
        rows.sort(key=lambda row: (row[0], row[1]))
        return {"etat": "ok", "evenements": [
            {"debut": when.date().isoformat() if all_day else when.isoformat(), "titre": title}
            for _, title, when, all_day in rows[:8]]}

    async def _diagnostic(self):
        mission = uuid.uuid4().hex[:12]
        try:
            decision = await self.core.guardian.decider("etat_core", CF.ADULTE, {}, mission)
            if not decision.autorise:
                return {"ok": False, "refus": decision.raison}
            return {"ok": True, **self.core.maintenance.suggestions_reparation(datetime.now(FUSEAU))}
        finally:
            self.core.guardian.fin_mission(mission)

    async def _council(self, context, data):
        council = self.runtime.adaptateurs().get("council_context")
        if council is None:
            return {"ok": False, "refus": self.runtime.conseil_motif}
        if data.get("autoriser_cloud") is not True:
            return {"ok": False, "refus": "accord_cloud_requis"}
        if await self.core.guardian.arret_urgence():
            return {"ok": False, "refus": "arret_urgence"}

        async def review(payload):
            return await council.review(self.core.routeur, payload, [], 10)

        if self.council_lock.locked():
            return {"ok": False, "refus": "conseil_en_cours"}
        async with self.council_lock:
            result = await self.runtime.avec_identite(
                context, {"question_publique": data.get("question_publique")}, review)
        if result is None:
            return {"ok": False, "avis": None, "etat": "aucun_avis"}
        status = "avis_unique"
        if sum(len(group["providers"]) for group in result["groups"]) > 1:
            status = "accord_textuel" if result["distinct_responses"] == 1 else "divergence_a_revoir"
        return {"ok": True, "avis": result, "etat": status}
