"""Raccordement de l'identité vocale OMEGA dans le Core (0.26.0) — étape 6.

ÉTEINT par défaut (option `omega_voix`). Une fois activé, une demande `adria_core_brain` marquée
`voix: true` passe par `VoiceContext` / `VoiceGateway` :

- Les éléments de confiance viennent de l'ENVELOPPE de l'événement posée par Home Assistant
  (`context.id`, `time_fired`), jamais de son contenu. Le Core les lie à la requête par une ContextVar.
- L'appareil (`appareil` : entity_id de l'Echo ou du satellite Assist) n'est qu'une destination. Il doit
  figurer dans l'option `omega_voix_appareils` et ne prouve aucune identité.
- Une voix n'est JAMAIS une identité : profil « inconnu », contexte public seulement, aucune mémoire
  personnelle (un haut-parleur partagé n'est pas un canal privé).
- Heures de silence (22 h – 7 h, `notifs.calme`) : la demande vocale est ignorée.
- Rejeu, demande trop ancienne ou datée dans le futur : ignorée (anti-rejeu par `context.id`).
"""

from __future__ import annotations

import re
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone

from voice_context import VoiceContext
from voice_gateway import VoiceGateway

EVENEMENT_HA: ContextVar = ContextVar("adria_evenement_ha", default=None)
MAX_APPAREILS = 64


def meta(evenement) -> dict | None:
    """Champs de confiance de l'enveloppe HA (pas de `data`)."""
    if not isinstance(evenement, dict):
        return None
    ctx = evenement.get("context") if isinstance(evenement.get("context"), dict) else {}
    return {"event_id": ctx.get("id"), "time_fired": evenement.get("time_fired")}


def appareils_valides(brut) -> frozenset:
    return frozenset(a.strip().lower() for a in (brut if isinstance(brut, list) else [])[:MAX_APPAREILS]
                     if isinstance(a, str) and re.fullmatch(r"(media_player|assist_satellite)\.[a-z0-9_]+",
                                                            a.strip().lower()))


class ResolveurVoix:
    def __init__(self, calme, horloge=None) -> None:
        self.calme = calme
        self.horloge = horloge or (lambda: datetime.now(timezone.utc))

    def __call__(self, request: dict) -> dict | None:
        m = EVENEMENT_HA.get()
        if not m or not isinstance(m.get("event_id"), str):
            return None
        try:
            occurred = datetime.fromisoformat(str(m.get("time_fired")))
        except ValueError:
            return None
        return {"event_id": m["event_id"], "device": str(request.get("appareil") or "").strip().lower(),
                "occurred": occurred, "profile": "inconnu", "identity_verified": False,
                "silent": bool(self.calme(self.horloge())), "private": False}


def construire(opts: dict, calme, ttl=timedelta(minutes=2)) -> VoiceContext | None:
    if opts.get("omega_voix") is not True:
        return None
    appareils = appareils_valides(opts.get("omega_voix_appareils"))
    if not appareils:
        return None
    return VoiceContext(VoiceGateway(appareils, ttl=ttl), ResolveurVoix(calme))
