"""Routeur IA d'ADRIA (sans IA lui-même) : choisit le moteur, borne les délais.

Chaîne identique au routeur YAML du 11/11 :
- interactif (voix) : Gemini 12 s -> Gemini Lite 8 s -> [Claude 15 s] -> repli
  (Ollama retiré de la voix le 24/11, R3 : 0 réponse dans les 18 s en 7 jours)
- rapide (défaut)   : Gemini 60 s -> nouvel essai 45 s plus tard -> [Claude] -> Gemini Lite 20 s -> Ollama 90 s
- profond           : [Claude] -> Gemini 60 s -> Gemini Lite 20 s -> Ollama 90 s
[Claude] seulement si input_boolean.adria_claude_actif est ON.

Coupe-circuit : un moteur qui échoue 3 fois en 10 min est sauté 15 min.
Surcharge Gemini (R3, 24/11) : une erreur 500/503 rapide est réessayée une fois après 2 s ;
3 erreurs 500/503 en 30 min -> Gemini Lite passe devant Gemini pendant 30 min
(voix et rapide ; le mode profond garde son ordre).
Gemini, Gemini Lite et Claude passent par Home Assistant (ai_task) ; Ollama est
appelé en direct, ce qui permet de l'arrêter vraiment au délai.
"""

import asyncio
from omega_router import Deadline, telemetry, quota_allows
import re
import time
from collections import defaultdict, deque

REPLI = "Mes IA ne répondent pas assez vite pour l'instant. Réessaie dans quelques minutes."
ERREUR = re.compile(r"^(Sorry, I had a problem|Error)")
RAISONNEMENT = re.compile(r"^(Okay|OK,|Ok,|Alright|Let me|Let.s|First|Hmm|So,|Well,|I need|The user)", re.I)
RAISONNEMENT_2 = re.compile(r"(the user|let me|I need to)", re.I)
ENTITES = {
    "gemini": "ai_task.google_ai_task_5",
    "gemini_lite": "ai_task.google_ai_task",
    "claude": "ai_task.claude_ai_task",
    "openai": "ai_task.adria_openai",
    "copilot": "ai_task.adria_copilot",
}
CHAINES = {
    "interactif": [("gemini", 12), ("gemini_lite", 8), ("claude", 15)],
    "rapide": [("gemini", 60), ("pause", 45), ("gemini", 60), ("claude", 60),
               ("gemini_lite", 20), ("ollama", 90)],
    "profond": [("claude", 60), ("gemini", 60), ("gemini_lite", 20), ("ollama", 90)],
    # v0.22.5 : chaîne propre à BRAIN — Gemini Lite d'abord (≈ 3 s), Gemini en secours (52 erreurs 500 et
    # 23 dépassements de 12 s en 7 jours au 25/11), puis Claude s'il est actif. La voix ne change pas.
    "brain": [("gemini_lite", 10), ("gemini", 12), ("claude", 15)],
}
CONSIGNE_OLLAMA = {
    "interactif": "\n\n[Mode secours local : reponds directement en francais, phrases courtes, "
                  "aucune introduction, aucun raisonnement.] /no_think",
    "autre": "\n\n[Mode secours local : reponds directement en francais, respecte EXACTEMENT le "
             "format et le nombre de lignes demandes, aucune phrase d'introduction, aucun "
             "raisonnement.] /no_think",
}


SURCHARGE = re.compile(r"\b50[03]\b")


def nettoyer_ollama(texte: str) -> str:
    return re.sub(r"(?s)<think>.*?</think>", "", texte or "").strip()


def reponse_valide(texte: str, moteur: str) -> bool:
    t = (texte or "").strip()
    if not t or ERREUR.search(t):
        return False
    if moteur == "ollama" and (RAISONNEMENT.search(t) or RAISONNEMENT_2.search(t)):
        return False
    return True


class CoupeCircuit:
    def __init__(self, echecs: int = 3, fenetre: float = 600, pause: float = 900):
        self.echecs, self.fenetre, self.pause = echecs, fenetre, pause
        self.historique: dict[str, deque] = defaultdict(deque)
        self.ouvert_jusqu_a: dict[str, float] = {}

    def ouvert(self, moteur: str, maintenant: float | None = None) -> bool:
        return (time.time() if maintenant is None else maintenant) < self.ouvert_jusqu_a.get(moteur, 0)

    def echec(self, moteur: str, maintenant: float | None = None) -> bool:
        """Note un échec ; renvoie True si le moteur vient d'être coupé."""
        t = time.time() if maintenant is None else maintenant
        h = self.historique[moteur]
        h.append(t)
        while h and t - h[0] > self.fenetre:
            h.popleft()
        if len(h) >= self.echecs:
            self.ouvert_jusqu_a[moteur] = t + self.pause
            h.clear()
            return True
        return False

    def succes(self, moteur: str) -> None:
        self.historique[moteur].clear()

    def etat(self, maintenant: float | None = None) -> dict[str, int]:
        t = time.time() if maintenant is None else maintenant
        return {m: int(f - t) for m, f in self.ouvert_jusqu_a.items() if f > t}


class Surcharge:
    """Gemini saturé côté Google : 3 erreurs 500/503 en 30 min -> Lite devant pendant 30 min."""

    def __init__(self, erreurs: int = 3, fenetre: float = 1800, duree: float = 1800):
        self.erreurs, self.fenetre, self.duree = erreurs, fenetre, duree
        self.historique: deque = deque()
        self.jusqu_a = 0.0

    def noter(self, maintenant: float | None = None) -> bool:
        t = time.time() if maintenant is None else maintenant
        self.historique.append(t)
        while self.historique and t - self.historique[0] > self.fenetre:
            self.historique.popleft()
        if len(self.historique) >= self.erreurs and t >= self.jusqu_a:
            self.jusqu_a = t + self.duree
            self.historique.clear()
            return True
        return False

    def active(self, maintenant: float | None = None) -> bool:
        return (time.time() if maintenant is None else maintenant) < self.jusqu_a

    def reste(self, maintenant: float | None = None) -> int:
        t = time.time() if maintenant is None else maintenant
        return max(0, int(self.jusqu_a - t))


def ordonner(chaine: list, surcharge: bool, prof: str) -> list:
    """En surcharge, Gemini Lite passe en tête (sauf mode profond ; déjà en tête pour brain)."""
    if not surcharge or prof in ("profond", "brain") or not any(m == "gemini_lite" for m, _ in chaine):
        return chaine
    lite = [e for e in chaine if e[0] == "gemini_lite"][:1]
    return lite + [e for e in chaine if e[0] != "gemini_lite"]


class Routeur:
    """`ha` doit fournir : etat(entity_id) -> str|None, ai_task(entite, prompt, tache) -> str,
    ollama(prompt) -> str, statut(texte), incrementer(counter), noter(moteur, prof, ok, duree, raison)."""

    PAUSE_REESSAI = 2.0  # secondes avant le nouvel essai sur erreur 500/503 rapide

    def __init__(self, ha, coupe_circuit: CoupeCircuit | None = None,
                 surcharge: Surcharge | None = None):
        self.ha = ha
        self.cc = coupe_circuit or CoupeCircuit()
        self.surcharge = surcharge or Surcharge()

    async def autorise(self, moteur: str, force_gemini: bool) -> str | None:
        """Renvoie la raison de sauter le moteur, ou None s'il peut être utilisé."""
        if self.cc.ouvert(moteur):
            return "coupe-circuit"
        if moteur == "gemini":
            n = await self.ha.etat("counter.avatar_gemini_calls_today")
            ko = await self.ha.etat("input_boolean.ia_gemini_ko") == "on"
            if not force_gemini and (not quota_allows(n) or ko):
                return "quota ou Gemini KO"
        if moteur == "claude" and await self.ha.etat("input_boolean.adria_claude_actif") != "on":
            return "Claude coupé"
        if moteur in ("openai", "copilot"):
            if await self.ha.etat(f"input_boolean.adria_{moteur}_actif") != "on":
                return f"{moteur} coupé"
            if await self.ha.etat(ENTITES[moteur]) in (None, "unknown", "unavailable"):
                return f"{moteur} indisponible"
        if moteur == "ollama" and await self.ha.etat("input_boolean.adria_ollama_secours_actif") != "on":
            return "Ollama coupé"
        return None

    async def appeler(self, moteur: str, prompt: str, tache: str, *, local_direct=False) -> str:
        if moteur == "ollama":
            appel = self.ha.ollama_local if local_direct else self.ha.ollama
            return nettoyer_ollama(await appel(prompt))
        return await self.ha.ai_task(ENTITES[moteur], prompt, f"{tache}_{moteur}")

    @staticmethod
    def erreur_surcharge(raison: str | None) -> bool:
        return bool(raison and raison.startswith("erreur") and SURCHARGE.search(raison))

    async def essayer(self, moteur: str, prompt: str, tache: str, delai: float, *, local_direct=False):
        try:
            appel = self.appeler(moteur, prompt, tache, local_direct=True) if local_direct else self.appeler(moteur, prompt, tache)
            rep = await asyncio.wait_for(appel, delai)
            ok = reponse_valide(rep, moteur)
            return rep, ok, (None if ok else "réponse vide ou invalide")
        except asyncio.TimeoutError:
            return "", False, f"trop lent (> {delai} s)"
        except Exception as e:  # erreur réseau, service absent…
            if local_direct:
                return "", False, "Ollama direct indisponible"
            if moteur in ("openai", "copilot"):
                return "", False, "erreur fournisseur externe"
            return "", False, f"erreur : {str(e)[:80]}"

    async def demander(self, prompt: str, profondeur: str = "rapide", tache: str = "adria",
                       prompt_secours: str = "", force_gemini: bool = False,
                       seulement: str = "", *, local_uniquement: bool = False) -> dict:
        prof = profondeur if profondeur in CHAINES else "rapide"
        chaine = list(CHAINES[prof])
        if not local_uniquement:
            for moteur in ("openai", "copilot"):
                if seulement == moteur or not seulement:
                    pos = next((i+1 for i, (m, _) in enumerate(chaine) if m == "claude"), len(chaine))
                    if moteur == "copilot" and pos < len(chaine) and chaine[pos][0] == "openai":
                        pos += 1
                    chaine.insert(pos, (moteur, 15 if prof in ("brain", "interactif") else 60))
        if seulement:  # mode test : un seul moteur, délai le plus long prévu pour lui
            delais = [60] if seulement in ("openai", "copilot") else [d for m, d in sum(CHAINES.values(), []) if m == seulement]
            chaine = [(seulement, max(delais))] if delais else []
        else:
            chaine = ordonner(chaine, self.surcharge.active(), prof)
        # Explicit trusted caller policy: never fall back to cloud.
        if local_uniquement:
            chaine = [("ollama", 90)] if seulement in ("", "ollama") else []
        # 0.23.0 : les chaînes de fond (rapide, profond) gardent leur durée historique complète, pour que le
        # secours local (Ollama) reste atteignable ; seules les chaînes interactives ont un plafond court.
        budget = Deadline(sum(d for _, d in chaine) + 5 if seulement or prof in ("rapide", "profond") else
                          {"interactif": 25, "brain": 30}[prof])
        essais = []
        for moteur, delai in chaine:
            if budget.remaining() <= 0:
                break
            if moteur == "pause":  # nouvel essai Gemini seulement s'il a vraiment été appelé
                if essais and essais[-1][0] == "gemini" and essais[-1][2]:
                    await asyncio.sleep(min(delai, budget.remaining()))
                continue
            try:
                raison = await budget.call(lambda: self.autorise(moteur, force_gemini), 5)
            except Exception:
                raison = "autorisation indisponible"
            if raison:
                essais.append((moteur, raison, False))
                continue
            texte_prompt = prompt
            if moteur == "ollama":
                base = prompt_secours.strip() or prompt
                texte_prompt = base[:3000] + CONSIGNE_OLLAMA["interactif" if prof == "interactif" else "autre"]
            if budget.remaining() <= 0:
                break
            debut = time.monotonic()
            if local_uniquement:
                rep, ok, raison = await self.essayer(moteur, texte_prompt, tache, min(delai, budget.remaining()),
                                                      local_direct=True)
            else:
                rep, ok, raison = await self.essayer(moteur, texte_prompt, tache, min(delai, budget.remaining()))
            if (not ok and moteur.startswith("gemini") and self.erreur_surcharge(raison)
                    and time.monotonic() - debut < 3 and not seulement):
                await asyncio.sleep(min(self.PAUSE_REESSAI, budget.remaining()))  # Google saturé : un seul nouvel essai
                if budget.remaining() > 0:
                    rep, ok, raison = await self.essayer(moteur, texte_prompt, tache, min(delai, budget.remaining()))
            if not ok and moteur == "gemini" and self.erreur_surcharge(raison):
                if self.surcharge.noter():
                    raison += " -> Lite devant 30 min"
            duree = round(time.monotonic() - debut, 1)
            await telemetry(lambda: self.ha.noter(moteur, prof, ok, duree, raison), budget)
            if ok:
                self.cc.succes(moteur)
                if moteur == "gemini":
                    await self.ha.incrementer("counter.avatar_gemini_calls_today")
                if moteur == "claude":
                    await self.ha.incrementer("counter.adria_claude_calls_today")
                await telemetry(lambda: self.ha.statut(f"{moteur} OK ({prof}, {duree} s) [Core]"), budget)
                return {"ok": True, "data": rep.strip(), "moteur": moteur, "duree": duree}
            if moteur == "gemini" and prof == "interactif" and raison and raison.startswith("trop lent"):
                await self.ha.incrementer("counter.adria_gemini_lent_semaine")
            if self.cc.echec(moteur):
                raison += " -> coupé 15 min"
            essais.append((moteur, raison, True))
        resume = ", ".join(f"{m} : {r}" for m, r, _ in essais)
        await telemetry(lambda: self.ha.statut(f"CIRCUIT OUVERT {prof} [Core] — {resume}"), budget)
        return {"ok": False, "data": REPLI if prof == "interactif" else "", "moteur": None,
                "duree": None, "essais": resume}
