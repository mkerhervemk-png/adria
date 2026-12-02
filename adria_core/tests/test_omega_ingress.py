"""Private OMEGA requests through the app router with synthetic identities and SQLite."""
import asyncio
import json
from datetime import datetime
from types import SimpleNamespace

from aiohttp import ClientConnectionError, web
from aiohttp.test_utils import TestClient, TestServer

from test_ascension import FauxCore
import brain as BR
import guardian as GD
from ai_council import consult
from notifs import FUSEAU
from omega_ingress import INGRESS_IP, UID_HEADER, OmegaIngress
from test_omega_runtime import ADULTE_UID, ADMIN_UID, IDS, FauxSuivis
from omega_runtime import OmegaRuntime
from routeur import Routeur
from test_routeur import FauxHA
from web import PageFormulaires


def setup(tmp_path, **options):
    core = FauxCore(tmp_path)
    core.guardian = GD.Guardian(core.memoire, core.etat)
    core.suivis = FauxSuivis("2030-01-01")
    core.omega = OmegaRuntime(core, {
        "omega_identites": [{**IDS[0], "entite_quart": "input_select.quart_test"}, IDS[1]],
        "omega_anticipation": True, "omega_apprentissage": True, **options,
    }, str(tmp_path / "omega.db"))
    core.brain = BR.Brain(core, core.guardian, **core.omega.adaptateurs())
    ingress = OmegaIngress(core)
    app = PageFormulaires(None, core, omega=ingress).application()

    @web.middleware
    async def simulate_supervisor(request, handler):
        if request.headers.get("X-Test-Supervisor") == "yes":
            request = request.clone(remote=INGRESS_IP)
        return await handler(request)

    app.middlewares.insert(0, simulate_supervisor)
    return core, ingress, app


def headers(uid=ADMIN_UID):
    return {"X-Test-Supervisor": "yes", UID_HEADER: uid}


def test_panel_auth_and_roles(tmp_path):
    async def run():
        _, _, app = setup(tmp_path)
        async with TestClient(TestServer(app)) as client:
            assert (await client.get("/omega", headers={UID_HEADER: ADMIN_UID})).status == 403
            assert (await client.get("/omega", headers=headers("inconnu"))).status == 403
            response = await client.get("/omega", headers=headers(ADULTE_UID))
            assert response.status == 200 and response.headers["Cache-Control"] == "no-store"
            assert 'id="brain"' not in await response.text()
            response = await client.get("/omega", headers=headers())
            assert 'id="brain"' in await response.text()
            response = await client.post("/omega/brain", headers=headers(ADULTE_UID),
                                         json={"question": "Bonjour", "profil": "admin"})
            assert response.status == 403
            response = await client.post("/omega/apprentissage", headers=headers(), data={"action": "observer"})
            assert response.status == 415
    asyncio.run(run())


def test_learning_http_scoped_to_ha_identity(tmp_path):
    async def run():
        _, _, app = setup(tmp_path)
        async with TestClient(TestServer(app)) as client:
            path = "/omega/apprentissage"
            async def post(user, **data):
                return await (await client.post(path, headers=headers(user), json=data)).json()
            created = await post(ADULTE_UID, action="observer", sujet="thé", contenu="J’aime le thé vert")
            assert created["ok"]
            assert (await post(ADMIN_UID, action="lister", owner=IDS[0]["nom"]))["en_attente"] == []
            assert not (await post(ADMIN_UID, action="confirmer", id=created["id"]))["ok"]
            assert (await post(ADULTE_UID, action="confirmer", id=created["id"]))["ok"]
            assert (await post(ADULTE_UID, action="lister"))["confirmes"][0]["contenu"] == "J’aime le thé vert"
    asyncio.run(run())


def test_briefing_uses_only_configured_shift_and_never_uses_ia(tmp_path):
    async def run():
        core, _, app = setup(tmp_path)
        original = core.etat
        async def state(entity):
            return "matin" if entity == "input_select.quart_test" else await original(entity)
        core.etat = state
        async with TestClient(TestServer(app)) as client:
            response = await client.post("/omega/briefing", headers=headers(ADULTE_UID),
                                         json={"entity_id": "input_select.autre"})
            result = await response.json()
            assert result["quart"] == "matin" and result["echeances"] == []
            response = await client.post("/omega/briefing", headers=headers(), json={})
            assert (await response.json())["quart"] is None
            assert core.routeur.appels == []
    asyncio.run(run())


def test_brain_uses_same_identity_history_and_private_only(tmp_path):
    async def run():
        core, ingress, app = setup(tmp_path)
        core.routeur = SimpleNamespace(appels=[])
        async def demander(prompt, *args, **kwargs):
            core.routeur.appels.append((prompt, kwargs))
            return {"ok": True, "data": json.dumps({"action": "repondre", "type": "general",
                                                    "reponse": "Réponse synthétique"})}
        core.routeur.demander = demander
        async with TestClient(TestServer(app)) as client:
            path = "/omega/brain"
            async def post(**payload):
                response = await client.post(path, headers=headers(), json=payload)
                return await response.json()
            first = await post(question="Quel est le sujet synthétique ?", suite=True)
            assert first["ok"] and first["sans_contexte_precedent"]
            again = await post(question="Et la suite ?", suite=True, local_uniquement=False)
            assert again["ok"] and "sans_contexte_precedent" not in again
            assert "sujet synthétique" in core.routeur.appels[-1][0]
            ingress.previous[ADMIN_UID] = (0, "contexte expiré")
            assert (await post(question="Et maintenant ?", suite=True))["sans_contexte_precedent"]
            assert "contexte expiré" not in core.routeur.appels[-1][0]
        assert all(options["local_uniquement"] for _, options in core.routeur.appels)
        assert core.brain.dernier is None and not core.memoire.meta("brain_missions")
    asyncio.run(run())


def test_private_brain_corrects_invalid_reference_once(tmp_path):
    async def run():
        core, _, app = setup(tmp_path)
        core.routeur = SimpleNamespace(appels=[])
        async def demander(prompt, *args, **options):
            core.routeur.appels.append(prompt)
            return {"ok": True, "data": '{"action":"repondre","type":"maison","reponse":"Affirmation inventée","preuves":["O999"]}'}
        core.routeur.demander = demander
        async with TestClient(TestServer(app)) as client:
            result = await (await client.post("/omega/brain", headers=headers(),
                                             json={"question": "À propos du sujet fictif ?"})).json()
        assert len(core.routeur.appels) == 2
        assert "Corrige la réponse" in core.routeur.appels[1]
        assert result["statut"] == "ignore" and "Affirmation inventée" not in result["texte"]
    asyncio.run(run())


def test_council_preserves_fast_advice_when_one_model_times_out():
    async def run():
        ready = asyncio.Event()
        async def demander(prompt, *, seulement, **options):
            if seulement == "gemini":
                ready.set()
                await asyncio.sleep(10)
            await ready.wait()
            return {"ok": True, "moteur": seulement, "data": "Avis indépendant"}
        result = await consult(SimpleNamespace(demander=demander), "Question publique",
                               ["gemini", "claude"], enabled=True, cloud_allowed=True, seconds=0.15)
        assert [x["provider"] for x in result] == ["claude"]
    asyncio.run(run())


def test_strict_local_transport_never_reaches_ha_fallback():
    async def run():
        ha = FauxHA({"ollama": "alias", "gemini": "cloud"})
        async def failure(prompt):
            raise OSError("private network error")
        ha.ollama_local = failure
        result = await Routeur(ha).demander("question privée", "brain", local_uniquement=True)
        assert not result["ok"] and "private network error" not in result["essais"]
        assert ha.appels == []
    asyncio.run(run())


def test_private_identity_rejects_shared_owner(tmp_path):
    async def run():
        _, _, app = setup(tmp_path, omega_identites=[IDS[0], {**IDS[1], "nom": IDS[0]["nom"].upper()}])
        async with TestClient(TestServer(app)) as client:
            assert (await client.get("/omega", headers=headers())).status == 403
            assert (await client.get("/omega", headers=headers(ADULTE_UID))).status == 403
    asyncio.run(run())


def test_private_plan_is_guarded_step_by_step(tmp_path):
    async def run():
        core, _, app = setup(tmp_path)

        async def demander(prompt, *args, **options):
            step = "Préparer une liste des éléments à vérifier"
            if "plan sensible" in prompt:
                step = "Désarmer l'alarme de sécurité"
            payload = {"action": "repondre", "type": "general", "reponse": "Voici une méthode.",
                       "plan": [step, "Relire les étapes avant de commencer"]}
            return {"ok": True, "data": json.dumps(payload)}
        core.routeur.demander = demander

        async with TestClient(TestServer(app)) as client:
            response = await client.post("/omega/brain", headers=headers(), json={"question": "Plan général"})
            assert len((await response.json())["plan"]) == 2
            response = await client.post("/omega/brain", headers=headers(), json={"question": "plan sensible"})
            assert "plan" not in await response.json()
    asyncio.run(run())


def test_council_http_explicit_public_prompt_only(tmp_path):
    async def run():
        core, _, app = setup(tmp_path, omega_conseil=True,
                             omega_conseil_plafond_jour_centimes=5,
                             omega_conseil_plafond_mois_centimes=20)
        received = []
        async def demander(prompt, *, seulement, **options):
            received.append(prompt)
            return {"ok": True, "moteur": seulement, "data": "Comparer les limites."}
        core.routeur.demander = demander

        async with TestClient(TestServer(app)) as client:
            path = "/omega/conseil"
            data = {"question": "Contexte à garder local", "question_publique": "Comment comparer deux hypothèses ?"}
            response = await client.post(path, headers=headers(), json=data)
            assert (await response.json())["refus"] == "accord_cloud_requis"
            assert received == []
            response = await client.post(path, headers=headers(ADULTE_UID), json={**data, "autoriser_cloud": True})
            assert response.status == 403
            response = await client.post(path, headers=headers(), json={**data, "autoriser_cloud": True})
            result = await response.json()
            assert result["etat"] == "accord_textuel" and result["avis"]["verified"] is False
            assert received == [data["question_publique"]] * 2
    asyncio.run(run())


def test_briefing_calendar_filtered_and_bound_to_server_configuration(tmp_path):
    async def run():
        core, _, app = setup(tmp_path, omega_identites=[IDS[0], {**IDS[1], "agenda_briefing": "calendar.test"}])
        calls = []
        today = datetime.now(FUSEAU).date()
        async def appel(method, path):
            calls.append((method, path))
            return [{"start": {"date": today.isoformat()}, "summary": "Quart synthétique",
                     "description": "champ privé inutile"},
                    {"start": {"date": "2000-01-01"}, "summary": "Trop ancien"},
                    {"start": {"date": "invalide"}, "summary": "Date invalide"}]
        core.appel = appel
        async with TestClient(TestServer(app)) as client:
            response = await client.post("/omega/briefing", headers=headers(ADULTE_UID), json={})
            assert (await response.json())["agenda"] is None and not calls
            response = await client.post("/omega/briefing", headers=headers(),
                                         json={"agenda_briefing": "calendar.autre"})
            result = await response.json()
            assert result["agenda"]["evenements"] == [{"debut": today.isoformat(), "titre": "Quart synthétique"}]
            assert calls[0][0] == "GET" and calls[0][1].startswith("/calendars/calendar.test?start=")
    asyncio.run(run())


def test_briefing_includes_the_night_shift_crossing_midnight(tmp_path):
    async def run():
        core, ingress, _ = setup(tmp_path)

        async def appel(method, path):
            return [
                {"start": {"dateTime": "2026-11-30T22:00:00+01:00"},
                 "end": {"dateTime": "2026-12-01T06:00:00+01:00"}, "summary": "Nuit"},
                {"start": {"dateTime": "2026-11-30T20:00:00+01:00"},
                 "end": {"dateTime": "2026-12-01T00:00:00+01:00"}, "summary": "Terminé"},
                {"start": {"date": "2026-11-30"}, "end": {"date": "2026-12-02"},
                 "summary": "Sur plusieurs jours"},
                {"start": {"date": "2026-12-03"}, "summary": "Hors fenêtre"},
            ]

        core.appel = appel
        result = await ingress._agenda("calendar.test", datetime(2026, 12, 1, 2, tzinfo=FUSEAU))
        assert result["evenements"] == [
            {"debut": "2026-11-30", "titre": "Sur plusieurs jours"},
            {"debut": "2026-11-30T22:00:00+01:00", "titre": "Nuit"},
        ]
    asyncio.run(run())


def test_briefing_orders_repeated_hour_by_instant(tmp_path):
    async def run():
        core, ingress, _ = setup(tmp_path)

        async def appel(method, path):
            return [
                {"start": {"dateTime": "2026-10-25T02:10:00+01:00"}, "summary": "Second"},
                {"start": {"dateTime": "2026-10-25T02:45:00+02:00"}, "summary": "Premier"},
            ]

        core.appel = appel
        result = await ingress._agenda("calendar.test", datetime(2026, 10, 25, 4, tzinfo=FUSEAU))
        assert [event["titre"] for event in result["evenements"]] == ["Premier", "Second"]
    asyncio.run(run())


def test_briefing_retains_shift_when_calendar_is_unreachable(tmp_path):
    async def run():
        core, _, app = setup(tmp_path, omega_identites=[
            {**IDS[0], "entite_quart": "input_select.quart_test", "agenda_briefing": "calendar.test"},
            IDS[1],
        ])
        original = core.etat

        async def etat(entity):
            return "nuit" if entity == "input_select.quart_test" else await original(entity)

        async def appel(method, path):
            raise ClientConnectionError("synthetic outage")

        core.etat, core.appel = etat, appel
        async with TestClient(TestServer(app)) as client:
            response = await client.post("/omega/briefing", headers=headers(ADULTE_UID), json={})
            result = await response.json()
            assert result["quart"] == "nuit"
            assert result["agenda"] == {"etat": "indisponible", "evenements": []}
    asyncio.run(run())


def test_carnet_lisible_seulement_par_l_admin_verifie(tmp_path):
    """0.26.0 : le contenu du carnet quitte le capteur public et se lit dans le panel admin."""
    import main
    carnet = {"ok": True, "quand": "2026-12-01T23:40:04", "moteur": "gemini", "essai": False,
              "carnet": "Carnet fictif", "reflexion": "Réflexion fictive", "presences": "Présences fictives"}
    publics = main.etat_carnet(carnet)
    assert publics == {"ok": True, "quand": "2026-12-01T23:40:04", "moteur": "gemini", "essai": False}
    assert main.etat_carnet(None) is None and main.etat_carnet("texte") is None

    async def run():
        core, _, app = setup(tmp_path)
        core.agent_memoire.dernier = carnet
        async with TestClient(TestServer(app)) as client:
            assert (await client.post("/omega/carnet", headers=headers(ADULTE_UID), json={})).status == 403
            assert (await client.post("/omega/carnet", headers={UID_HEADER: ADMIN_UID}, json={})).status == 403
            res = await (await client.post("/omega/carnet", headers=headers(), json={})).json()
            assert res["ok"] and res["carnet"] == "Carnet fictif"
            core.etats[GD.ARRET_URGENCE] = "on"
            response = await client.post("/omega/carnet", headers=headers(), json={})
            assert response.status == 403 and (await response.json())["refus"] == "arret_urgence"
    asyncio.run(run())


def test_actions_depuis_le_panel(tmp_path):
    """0.26.0 : l'adulte propose, seul l'admin accorde ; les champs en trop sont ignorés."""
    import action_gateway as AG

    async def run():
        core, _, app = setup(tmp_path)
        core.etats.update({"light.essai": "off", GD.ARRET_URGENCE: "off"})
        services = []

        async def appel(methode, chemin, donnees=None, delai=60):
            services.append(chemin)
            if chemin == "/services/light/turn_on":
                core.etats["light.essai"] = "on"
            return {}
        core.appel = appel
        core.actions = AG.ActionGateway(core, core.guardian, core.omega.identites, str(tmp_path / "a.db"),
                                        {"omega_actions": True, "omega_actions_entites": ["light.essai"]})
        async with TestClient(TestServer(app)) as client:
            async def post(uid, **data):
                return await (await client.post("/omega/action", headers=headers(uid), json=data)).json()
            p = await post(ADULTE_UID, operation="proposer", domaine="light", service="turn_on",
                           entite="light.essai", id="x", empreinte="y", brightness=255)
            assert p["ok"], p
            assert (await post(ADULTE_UID, operation="approuver", id=p["id"],
                               empreinte=p["empreinte"]))["refus"] == "accord_reserve_admin"
            r = await post(ADMIN_UID, operation="approuver", id=p["id"], empreinte=p["empreinte"])
            assert r["ok"] and services == ["/services/light/turn_on"]
            assert (await post(ADMIN_UID, operation="executer"))["refus"] == "operation_inconnue"
            assert (await client.post("/omega/action", headers={UID_HEADER: ADMIN_UID},
                                      json={"operation": "lister"})).status == 403
    asyncio.run(run())
