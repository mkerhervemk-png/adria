import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

from routeur import REPLI, CoupeCircuit, Routeur, Surcharge, nettoyer_ollama, ordonner, reponse_valide  # noqa: E402


Routeur.PAUSE_REESSAI = 0  # pas d'attente de 2 s dans les tests


class FauxHA:
    def __init__(self, reponses, etats=None, lenteurs=None):
        self.reponses = reponses          # moteur -> texte ou Exception
        self.lenteurs = lenteurs or {}    # moteur -> secondes
        self.etats = {"counter.avatar_gemini_calls_today": "3", "input_boolean.ia_gemini_ko": "off",
                      "input_boolean.adria_claude_actif": "off",
                      "input_boolean.adria_ollama_secours_actif": "on", **(etats or {})}
        self.appels, self.notes, self.compteurs, self.statuts = [], [], [], []

    async def etat(self, e):
        return self.etats.get(e)

    async def _rep(self, moteur, prompt):
        self.appels.append((moteur, prompt))
        await asyncio.sleep(self.lenteurs.get(moteur, 0))
        r = self.reponses.get(moteur, "")
        if isinstance(r, Exception):
            raise r
        return r

    async def ai_task(self, entite, prompt, tache):
        moteur = {"ai_task.google_ai_task_5": "gemini", "ai_task.google_ai_task": "gemini_lite",
                  "ai_task.claude_ai_task": "claude"}[entite]
        return await self._rep(moteur, prompt)

    async def ollama(self, prompt):
        return await self._rep("ollama", prompt)

    async def ollama_local(self, prompt):
        return await self._rep("ollama", prompt)

    async def statut(self, t):
        self.statuts.append(t)

    async def incrementer(self, c):
        self.compteurs.append(c)

    async def noter(self, *a):
        self.notes.append(a)


def lancer(coro):
    return asyncio.run(coro)


def test_gemini_ok_et_compteur():
    ha = FauxHA({"gemini": "Bonjour"})
    r = lancer(Routeur(ha).demander("Q", "interactif"))
    assert r["ok"] and r["moteur"] == "gemini" and r["data"] == "Bonjour"
    assert ha.compteurs == ["counter.avatar_gemini_calls_today"]


def test_voix_gemini_lent_bascule_lite(monkeypatch):
    import routeur
    monkeypatch.setitem(routeur.CHAINES, "interactif", [("gemini", 0.05), ("gemini_lite", 0.5),
                                                         ("claude", 0.5)])
    ha = FauxHA({"gemini": "trop tard", "gemini_lite": "Lite"}, lenteurs={"gemini": 0.3})
    r = lancer(Routeur(ha).demander("Q", "interactif"))
    assert r["moteur"] == "gemini_lite"
    assert "counter.adria_gemini_lent_semaine" in ha.compteurs


def test_claude_coupe_saute_et_ollama_prompt_secours():
    ha = FauxHA({"gemini": "", "gemini_lite": "Error 503", "ollama": "<think>x</think>Réponse locale"})
    r = lancer(Routeur(ha).demander("LONG PROMPT", "profond", prompt_secours="COURT"))
    assert r["moteur"] == "ollama" and r["data"] == "Réponse locale"
    assert "claude" not in [a[0] for a in ha.appels]
    assert ha.appels[-1][1].startswith("COURT") and "/no_think" in ha.appels[-1][1]


def test_tout_ko_voix_donne_le_repli():
    ha = FauxHA({"gemini": RuntimeError("503"), "gemini_lite": "", "ollama": "Okay, let me think"})
    r = lancer(Routeur(ha).demander("Q", "interactif"))
    assert not r["ok"] and r["data"] == REPLI
    assert "CIRCUIT OUVERT" in ha.statuts[-1]


def test_quota_gemini_sans_pause(monkeypatch):
    import routeur
    monkeypatch.setitem(routeur.CHAINES, "rapide", [("gemini", 1), ("pause", 5), ("gemini", 1),
                                                     ("gemini_lite", 1)])
    ha = FauxHA({"gemini_lite": "Lite"}, etats={"counter.avatar_gemini_calls_today": "100"})
    import time
    t = time.monotonic()
    r = lancer(Routeur(ha).demander("Q"))
    assert r["moteur"] == "gemini_lite" and time.monotonic() - t < 1  # pas de pause de 5 s


def test_coupe_circuit():
    cc = CoupeCircuit()
    assert not cc.echec("gemini", 100) and not cc.echec("gemini", 200)
    assert cc.echec("gemini", 300) and cc.ouvert("gemini", 400) and not cc.ouvert("gemini", 1300)
    cc2 = CoupeCircuit()
    cc2.echec("gemini", 0)
    cc2.echec("gemini", 100)
    assert not cc2.echec("gemini", 800)  # hors de la fenêtre de 10 min


def test_coupe_circuit_saute_le_moteur():
    ha = FauxHA({"gemini": RuntimeError("503"), "gemini_lite": "Lite"})
    rt = Routeur(ha)
    for _ in range(3):
        lancer(rt.demander("Q", "interactif"))
    n = len([a for a in ha.appels if a[0] == "gemini"])
    lancer(rt.demander("Q", "interactif"))
    assert len([a for a in ha.appels if a[0] == "gemini"]) == n  # Gemini sauté
    assert "gemini" in rt.cc.etat()


def test_validation():
    assert not reponse_valide("Okay, so", "ollama") and reponse_valide("Okay, so", "gemini")
    assert nettoyer_ollama("<think>a\nb</think> ok ") == "ok"


def test_stats_ia():
    from store import Memoire
    m = Memoire(":memory:")
    m.noter_ia("gemini", "interactif", True, 2.0, None, quand=1000)
    m.noter_ia("gemini", "interactif", False, 12.0, "trop lent", quand=1000)
    m.noter_ia("ollama", "rapide", True, 30.0, None, quand=10)
    s = m.stats_ia(500, maintenant=1100)
    assert s == {"gemini": {"appels": 2, "ok": 1, "moy_s": 2.0}}


def test_mode_test_un_seul_moteur():
    ha = FauxHA({"gemini": "G", "ollama": "Réponse locale"})
    r = lancer(Routeur(ha).demander("Q", "interactif", seulement="ollama"))
    assert r["moteur"] == "ollama" and [a[0] for a in ha.appels] == ["ollama"]


def test_echecs_par_raison():
    import os, tempfile, sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
    from store import Memoire
    m = Memoire(os.path.join(tempfile.mkdtemp(), "t.db"))
    m.noter_ia("gemini", "interactif", False, 12.0, "trop lent (> 12 s)", quand=1000)
    m.noter_ia("gemini", "interactif", False, 12.0, "trop lent (> 12 s) -> coupé 15 min", quand=1001)
    m.noter_ia("ollama", "rapide", False, 1.0, "erreur : connexion refusée sur le port 11434 très long texte", quand=1002)
    m.noter_ia("gemini", "rapide", True, 3.0, None, quand=1003)
    e = m.stats_ia_echecs(10_000, maintenant=2000)
    assert e["gemini"] == {"trop lent (> 12 s)": 2}
    assert list(e["ollama"].values()) == [1] and len(list(e["ollama"])[0]) <= 40


def test_r3_ollama_hors_de_la_voix():
    ha = FauxHA({"gemini": "", "gemini_lite": "", "ollama": "Réponse locale"})
    r = lancer(Routeur(ha).demander("Q", "interactif"))
    assert not r["ok"] and "ollama" not in [a[0] for a in ha.appels]


def test_r3_reessai_unique_sur_503():
    class Flanche(FauxHA):
        n = 0

        async def ai_task(self, entite, prompt, tache):
            if entite == "ai_task.google_ai_task_5":
                Flanche.n += 1
                self.appels.append(("gemini", prompt))
                if Flanche.n == 1:
                    raise RuntimeError("503, message='Service Unavailable'")
                return "Re-OK"
            return await super().ai_task(entite, prompt, tache)
    ha = Flanche({})
    r = lancer(Routeur(ha).demander("Q", "interactif"))
    assert r["moteur"] == "gemini" and r["data"] == "Re-OK"
    assert [a[0] for a in ha.appels] == ["gemini", "gemini"]


def test_r3_lent_pas_de_reessai():
    ha = FauxHA({"gemini": "", "gemini_lite": "Lite"})
    lancer(Routeur(ha).demander("Q", "interactif"))
    assert [a[0] for a in ha.appels].count("gemini") == 1  # réponse vide : pas de nouvel essai


def test_r3_surcharge_lite_devant():
    s = Surcharge()
    assert not s.noter(0) and not s.noter(100)
    assert s.noter(200) and s.active(1000) and not s.active(2001)
    s2 = Surcharge()
    s2.noter(0); s2.noter(100)
    assert not s2.noter(1901)  # hors de la fenêtre de 30 min
    ch = [("gemini", 12), ("gemini_lite", 8), ("claude", 15)]
    assert ordonner(ch, True, "interactif")[0][0] == "gemini_lite"
    assert ordonner(ch, False, "interactif") == ch
    assert ordonner(ch, True, "profond") == ch


def test_r3_routeur_bascule_apres_3_erreurs_500():
    ha = FauxHA({"gemini": RuntimeError("500, message='Internal Server Error'"),
                 "gemini_lite": "Lite"})
    rt = Routeur(ha, coupe_circuit=CoupeCircuit(echecs=99))
    for _ in range(3):
        lancer(rt.demander("Q", "interactif"))
    assert rt.surcharge.active() and rt.surcharge.reste() > 0
    ha.appels.clear()
    r = lancer(rt.demander("Q", "interactif"))
    assert r["moteur"] == "gemini_lite" and [a[0] for a in ha.appels] == ["gemini_lite"]


def test_omega_quota_invalide():
    ha = FauxHA({'gemini_lite': 'Bonjour'}, {'counter.avatar_gemini_calls_today': 'unavailable'})
    r = lancer(Routeur(ha).demander('Q', 'interactif'))
    assert r['moteur'] == 'gemini_lite'


def test_omega_telemetrie_indisponible():
    ha = FauxHA({'gemini': 'Bonjour'})
    async def panne(*args):
        raise RuntimeError('offline')
    ha.noter = ha.statut = panne
    assert lancer(Routeur(ha).demander('Q', 'interactif'))['ok']


def test_omega_local_only_never_cloud():
    ha = FauxHA({'gemini': 'Cloud', 'ollama': 'Locale'})
    r = lancer(Routeur(ha).demander('Prive', 'profond', local_uniquement=True))
    assert r['moteur'] == 'ollama'
    assert [a[0] for a in ha.appels] == ['ollama']


def test_omega_local_only_conflicting_override():
    ha = FauxHA({'gemini': 'Cloud'})
    r = lancer(Routeur(ha).demander('Prive', seulement='gemini', local_uniquement=True))
    assert not r['ok'] and not ha.appels


def test_omega_local_only_disabled():
    ha = FauxHA({'gemini': 'Cloud'}, {'input_boolean.adria_ollama_secours_actif': 'off'})
    r = lancer(Routeur(ha).demander('Prive', local_uniquement=True))
    assert not r['ok'] and not ha.appels
