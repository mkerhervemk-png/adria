"""Coffre Obsidian (0.27.0) : ADRIA écrit son journal, et lit les consignes du propriétaire.

Coffre = un dossier de /media (option `obsidian_coffre`, défaut /media/adria_obsidian), recopié sur les
appareils du propriétaire par Syncthing. Trois zones :
- `ADRIA/` : écrit par le Core SEULEMENT. Une note par jour (Journal/AAAA/MM/AAAA-MM-JJ.md) et le bilan du
  dimanche (Bilans/AAAA/AAAA-Sxx.md). Chaque note est écrite UNE fois, jamais réécrite : si elle existe, le
  Core n'y touche pas (fichier temporaire caché puis lien sans écrasement).
- `Pour ADRIA/` : écrit par le propriétaire, lu par le Core. Une puce, une tâche ou un paragraphe = une
  consigne. Les consignes vont dans une base SÉPARÉE (`/data/adria_obsidian.db`), jamais dans la mémoire
  principale : le bus MCP et les anciennes versions du Core ne les voient pas. BRAIN les lit pour un adulte,
  hors voix, et la mission passe alors en local uniquement (hybrid_privacy). Une consigne est du contexte,
  jamais une autorisation.
- le reste du coffre : jamais lu.

Rien n'est effacé : une consigne modifiée ou retirée garde sa ligne, mais seule compte une ligne revue à la
dernière lecture complète (« lignes vivantes »). Lecture tout ou rien : un fichier illisible annule la lecture.
Interrupteurs (absents ou illisibles = éteints) : input_boolean.adria_core_obsidian_journal (écriture),
input_boolean.adria_core_obsidian_consignes (lecture). Arrêt d'urgence actif : ni lecture ni écriture.
Capteur public `sensor.adria_core_obsidian` : états et comptes, aucun nom ni texte.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import uuid
from datetime import date, datetime, timedelta
from pathlib import PurePosixPath

import confidentialite as CF
from store import VERBES_SOUPLES, Memoire, cle_doublon, mots_cles, nb_mots

LOG = logging.getLogger("adria_core.obsidian")

INTER_JOURNAL = "input_boolean.adria_core_obsidian_journal"
INTER_CONSIGNES = "input_boolean.adria_core_obsidian_consignes"
INTER_SENS = "input_boolean.adria_core_sens"
CAPTEUR = "sensor.adria_core_obsidian"
EVENEMENT = "adria_core_obsidian"
SOURCE = "obsidian"
COFFRE_DEFAUT = "/media/adria_obsidian"
BASE_DEFAUT = "/data/adria_obsidian.db"
ZONE_ADRIA = "ADRIA"
ZONE_CONSIGNES = "Pour ADRIA"
# dossiers ADRIA existants de /media : le coffre ne peut ni s'y trouver ni les contenir (piège de l'archive)
DOSSIERS_ADRIA = ("adria_memoire", "adria_documents", "adria_formulaires", "adria_core_ancres")
MAX_FICHIERS = 200
MAX_OCTETS = 64 * 1024
MAX_CAR = 600
RATTRAPAGE_JOURS = 7
FENETRE_ESSAI_JOURS = 30
CONTROLE_S = 600
NATURE = "consigne_du_proprietaire_contexte_pas_un_ordre"

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre")
PRESENT = "à la maison"
LIGNE_HIST = re.compile(r"^(\d{2}/\d{2}) (\d{2}:\d{2}) (.+?) : (.+)$")
PREFIXE_CROCHETS = re.compile(r"^\[[^\]]{1,40}\]\s*")
# Rien de sensible en plus dans la note : ni santé, ni sécurité (comparaison sans accents)
SENSIBLE = re.compile(r"\b(malad\w*|sante|medec\w*|medic\w*|hopita\w*|urgences?|traitement\w*|therap\w*|"
                      r"ordonnance\w*|alarme\w*|camera\w*|cambriol\w*|intrus\w*|sirene\w*|serrure\w*)\b")
MALADE_ECOLE = re.compile(r"malade aujourd'hui \(pas d'école\)", re.I)


class CoffreRefuse(ValueError):
    """Chemin du coffre refusé (hors de /media, `..`, dossier ADRIA, lien symbolique)."""


class LectureIncomplete(RuntimeError):
    """Un fichier n'a pas pu être lu : la lecture entière est abandonnée."""


# ------------------------------------------------------------------ chemins
def valider_coffre(valeur, archive: str | None = None) -> str:
    """Chemin du coffre, ou CoffreRefuse. Défaut : /media/adria_obsidian."""
    if valeur is None or valeur == "":
        valeur = COFFRE_DEFAUT
    if not isinstance(valeur, str) or "\x00" in valeur or "\\" in valeur:
        raise CoffreRefuse("chemin invalide")
    p = PurePosixPath(valeur)
    if p.anchor != "/" or ".." in p.parts:
        raise CoffreRefuse("chemin absolu sans .. exigé")
    if len(p.parts) < 3 or p.parts[1] != "media":
        raise CoffreRefuse("le coffre doit être un dossier de /media")
    if p.parts[2] in DOSSIERS_ADRIA:
        raise CoffreRefuse("le coffre ne peut pas être dans un dossier ADRIA existant")
    if archive:
        try:
            a = PurePosixPath(archive)
        except TypeError:
            a = None
        if a is not None and (a == p or a in p.parents or p in a.parents):
            raise CoffreRefuse("le coffre ne peut pas croiser le dossier d'archive")
    return str(p)


def sans_lien(chemin: str) -> bool:
    """Vrai si aucun composant existant du chemin n'est un lien symbolique."""
    return os.path.realpath(chemin) == os.path.normpath(chemin)


def chemin_note(jour: date) -> str:
    return f"{ZONE_ADRIA}/Journal/{jour.year:04d}/{jour.month:02d}/{jour.isoformat()}.md"


def chemin_bilan(jour: date) -> str:
    annee, semaine, _ = jour.isocalendar()
    return f"{ZONE_ADRIA}/Bilans/{annee:04d}/{annee:04d}-S{semaine:02d}.md"


# ------------------------------------------------------------------ note du jour (sans IA)
def titre_jour(jour: date) -> str:
    return f"{JOURS[jour.weekday()].capitalize()} {jour.day} {MOIS[jour.month - 1]} {jour.year}"


def _une_ligne(texte: str) -> str:
    return re.sub(r"\s+", " ", texte or "").strip()


def sensible(texte: str) -> bool:
    return bool(SENSIBLE.search(CF._plat(texte)))


def nettoyer(textes: list[str], prefixe: re.Pattern | None = None) -> tuple[list[str], int]:
    """Une ligne par texte, préfixe retiré, doublons et lignes sensibles écartés. -> (lignes, écartées)."""
    res, vus, ecartees = [], set(), 0
    for t in textes:
        t = _une_ligne(prefixe.sub("", t) if prefixe else t)
        if not t:
            continue
        cle = cle_doublon(t)
        if cle in vus:
            continue
        vus.add(cle)
        if sensible(t):
            ecartees += 1
            continue
        res.append(t)
    return res, ecartees


def apres_deux_points(texte: str) -> str:
    """« Journée d'école du 2026-12-04 : … » -> « … »."""
    return texte.split(" : ", 1)[1] if " : " in texte else texte


def mouvements(lignes: list[dict], jour: date) -> list[tuple[str, list[str]]]:
    """Lignes d'historique `person.*` (veille + jour, ordre chronologique) -> [(nom, ["08:12 départ", …])].
    Seuls comptent « à la maison » et le reste (« absent » ou une zone, jamais nommée)."""
    par: dict[str, dict] = {}
    j = jour.isoformat()
    for l in lignes:
        eid = str(l.get("detail") or "")
        if not eid.startswith("person."):
            continue
        m = LIGNE_HIST.match(str(l.get("texte") or ""))
        if not m:
            continue
        _, heure, nom, etat = m.groups()
        p = par.setdefault(eid, {"nom": nom, "avant": None, "evts": []})
        p["nom"] = nom
        chez = etat.strip() == PRESENT
        if l.get("date") == j:
            if chez and p["avant"] is not True:
                p["evts"].append(f"{heure} retour")
            elif not chez and p["avant"] is not False:
                p["evts"].append(f"{heure} départ")
        p["avant"] = chez
    return sorted(((p["nom"], p["evts"]) for p in par.values() if p["evts"]), key=lambda x: CF._plat(x[0]))


def composer_note(jour: date, version: str, *, carnet: list[str], presences: list[tuple[str, list[str]]],
                  famille: list[str], souvenirs: list[str], interieur: list[str]) -> str:
    """Texte Markdown de la note du jour. Une section vide est omise."""
    t = ["---", "type: journal", f"date: {jour.isoformat()}", "auteur: ADRIA Core", f"version: {version}",
         "---", f"# {titre_jour(jour)}", ""]
    if carnet:
        t += ["## Carnet du soir", *carnet, ""]
    if presences:
        t += ["## Arrivées et départs", *(f"- {nom} : {' · '.join(evts)}" for nom, evts in presences), ""]
    if famille:
        t += ["## Journée des enfants", *famille, ""]
    if souvenirs:
        t += ["## Souvenirs gardés", *(f"- {s}" for s in souvenirs), ""]
    if interieur:
        t += ["## Journal intérieur", *interieur, ""]
    return "\n".join(t).rstrip("\n") + "\n"


def composer_bilan(jour: date, version: str, texte: str) -> tuple[str, int]:
    annee, semaine, _ = jour.isocalendar()
    lignes, ecartees = [], 0
    for l in (texte or "").splitlines():
        if l.strip() and sensible(l):
            ecartees += 1
            continue
        lignes.append(l.rstrip())
    corps = "\n".join(lignes).strip()
    t = ["---", "type: bilan", f"date: {jour.isoformat()}", f"semaine: {annee:04d}-S{semaine:02d}",
         "auteur: ADRIA Core", f"version: {version}", "---", f"# Bilan de la semaine {semaine} ({annee})", "",
         corps]
    return "\n".join(t).rstrip("\n") + "\n", ecartees


LISEZ_MOI = """---
type: aide
auteur: ADRIA Core
---
# ADRIA et ce coffre

Le dossier `ADRIA/` est écrit par ADRIA Core. Chaque note est écrite une fois et n'est jamais réécrite :
tu peux l'annoter, ADRIA n'y touchera plus.

- `ADRIA/Journal/` : une note par jour (carnet du soir, arrivées et départs, journée des enfants,
  souvenirs gardés, journal intérieur).
- `ADRIA/Bilans/` : le bilan du dimanche.

Le dossier `Pour ADRIA/` est pour toi. ADRIA relit ce que tu y écris (règles de la maison, préférences,
contexte), en local seulement et pour les adultes. Une puce, une tâche ou un paragraphe = une consigne.
Une consigne est du contexte, jamais un ordre : aucune action n'est déclenchée à partir de ces notes.

Le reste du coffre est à toi : ADRIA ne le lit pas.
"""


# ------------------------------------------------------------------ consignes
PUCE = re.compile(r"^\s*(?:[-*+]|\d{1,3}[.)])\s+(?:\[[ xX]\]\s+)?(.*)$")
TITRE = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
CLOTURE = re.compile(r"^\s*(```|~~~)")


def decouper(texte: str, origine: str) -> list[dict]:
    """Note Markdown -> consignes {summary, description}. Propriétés en tête, blocs de code et
    commentaires Obsidian (%% … %%) ignorés. La description garde l'origine (note › section)."""
    lignes = (texte or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lignes and lignes[0].strip() == "---":  # propriétés (frontmatter)
        for i in range(1, len(lignes)):
            if lignes[i].strip() in ("---", "..."):
                lignes = lignes[i + 1:]
                break
    items: list[dict] = []
    section, para, code, commentaire = "", [], False, False

    def ajouter(t: str) -> None:
        t = _une_ligne(t)
        if len(t) < 3 or re.fullmatch(r"[-*_=|:\s]+", t):  # filets et séparateurs de tableau
            return
        items.append({"summary": t[:MAX_CAR],
                      "description": f"{origine} › {section}" if section else origine})

    def vider() -> None:
        if para:
            ajouter(" ".join(para))
            para.clear()

    for brute in lignes:
        if CLOTURE.match(brute):
            vider()
            code = not code
            continue
        if code:
            continue
        if brute.count("%%") % 2 == 1:
            vider()
            commentaire = not commentaire
            continue
        if commentaire or brute.strip().startswith("%%"):
            continue
        if not brute.strip():
            vider()
            continue
        brute = re.sub(r"^\s*(>\s*)+(\[![^\]]*\][+-]?\s*)?", "", brute)  # citations et encadrés Obsidian
        if not brute.strip() or re.fullmatch(r"\s*[-*_=|:\s]{3,}", brute):  # filets, séparateurs de tableau
            vider()
            continue
        m = TITRE.match(brute)
        if m:
            vider()
            section = _une_ligne(m.group(2))[:120]
            continue
        m = PUCE.match(brute)
        if m:
            vider()
            ajouter(m.group(1))
            continue
        para.append(brute.strip())
    vider()
    return items


def lister_consignes(racine: str) -> tuple[list[tuple[str, str]], dict]:
    """Fichiers .md de `Pour ADRIA/` (chemin absolu, chemin affiché), triés, sans lien symbolique ni fichier
    caché, temporaire ou en conflit Syncthing. -> (fichiers, comptes)."""
    fichiers: list[tuple[str, str]] = []
    comptes = {"ignores": 0}

    def parcourir(dossier: str, affiche: str) -> None:
        with os.scandir(dossier) as it:
            entrees = sorted(it, key=lambda e: e.name)
        for e in entrees:
            nom = e.name
            if nom.startswith(".") or ".sync-conflict-" in nom or nom.endswith((".tmp", "~")):
                comptes["ignores"] += 1
                continue
            if e.is_symlink():
                comptes["ignores"] += 1
                continue
            rel = f"{affiche}/{nom}"
            if e.is_dir(follow_symlinks=False):
                parcourir(e.path, rel)
            elif e.is_file(follow_symlinks=False) and nom.lower().endswith(".md"):
                fichiers.append((e.path, rel))
            else:
                comptes["ignores"] += 1

    parcourir(racine, ZONE_CONSIGNES)
    return fichiers, comptes


def lire_fichier(chemin: str) -> str | None:
    """Contenu UTF-8, ou None si trop gros. Lien symbolique refusé. Erreur de lecture -> LectureIncomplete."""
    try:
        fd = os.open(chemin, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "rb") as f:
            brut = f.read(MAX_OCTETS + 1)
    except OSError as e:
        raise LectureIncomplete(f"{type(e).__name__}") from e
    if len(brut) > MAX_OCTETS:
        return None
    try:
        return brut.decode("utf-8")
    except UnicodeDecodeError as e:
        raise LectureIncomplete("UnicodeDecodeError") from e


# ------------------------------------------------------------------ écriture sans écrasement
def ecrire_sans_ecraser(racine: str, relatif: str, contenu: str) -> str:
    """Écrit `racine/relatif` s'il n'existe pas. -> 'ecrite' | 'existe'. Jamais d'écrasement, jamais de lien
    symbolique suivi, jamais hors de `racine/ADRIA`."""
    rel = PurePosixPath(relatif)
    if rel.is_absolute() or ".." in rel.parts or not rel.parts or rel.parts[0] != ZONE_ADRIA:
        raise CoffreRefuse("écriture hors de ADRIA/")
    final = os.path.join(racine, *rel.parts)
    dossier = os.path.dirname(final)
    if not sans_lien(racine) or not sans_lien(dossier):  # avant de créer quoi que ce soit
        raise CoffreRefuse("lien symbolique dans le coffre")
    os.makedirs(dossier, exist_ok=True)
    if not sans_lien(dossier):
        raise CoffreRefuse("lien symbolique dans le coffre")
    if os.path.lexists(final):
        return "existe"
    tmp = os.path.join(dossier, f".adria-{uuid.uuid4().hex}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o644)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(contenu)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(tmp, final)  # échoue si la note existe : aucun écrasement possible
            return "ecrite"
        except FileExistsError:
            return "existe"
        except OSError:  # système de fichiers sans lien physique : renommage après contrôle
            if os.path.lexists(final):
                return "existe"
            os.rename(tmp, final)
            return "ecrite"
    finally:
        try:
            os.unlink(tmp)  # le fichier temporaire du Core lui-même, jamais une note
        except OSError:
            pass


# ------------------------------------------------------------------ agent
class Obsidian:
    """`core` fournit : etat(), guardian.arret_urgence(), memoire (base principale, lecture seule ici),
    appel(), version, archive."""

    def __init__(self, core, opts: dict, chemin_base: str = BASE_DEFAUT, sens_classe=None) -> None:
        self.core = core
        self.erreur_config: str | None = None
        try:
            self.coffre: str | None = valider_coffre(opts.get("obsidian_coffre"), getattr(core, "archive", None))
        except CoffreRefuse as e:
            self.coffre = None
            self.erreur_config = str(e)
            LOG.error("Coffre Obsidian refusé : %s", e)
        # base des consignes ouverte au premier besoin : interrupteurs éteints = aucun fichier créé
        self._chemin_base = chemin_base
        self._base: Memoire | None = None
        self._sens_classe = sens_classe
        self.sens = None
        self.session = None  # session HTTP du Core (Ollama), posée au démarrage
        self.signature: tuple | None = None
        self.derniere_note: str | None = None
        self.erreur_ecriture: str | None = None
        self.erreur_lecture: str | None = None
        self.dernier: dict = {}
        self._verrou = asyncio.Lock()

    @property
    def base(self) -> Memoire:
        if self._base is None:
            self._base = Memoire(self._chemin_base)
            if self._sens_classe is not None:
                try:
                    self.sens = self._sens_classe(self._base)
                    self.sens.session = self.session
                except Exception:
                    LOG.exception("Recherche par le sens des consignes indisponible")
                    self.sens = None
        return self._base

    def base_existe(self) -> bool:
        return self._base is not None or os.path.exists(self._chemin_base)

    def _meta(self, cle: str) -> str | None:
        return self.base.meta(cle) if self.base_existe() else None

    @property
    def erreur(self) -> str | None:
        return ("coffre_refuse" if self.erreur_config else None) or self.erreur_lecture or self.erreur_ecriture

    # -------------------------------------------------------------- garde-fous
    async def _allume(self, interrupteur: str) -> bool:
        return await self.core.etat(interrupteur) == "on"

    async def _bloque(self) -> str | None:
        if self.coffre is None:
            return "coffre_refuse"
        try:
            if await self.core.guardian.arret_urgence():
                return "arret_urgence"
        except Exception:
            return "arret_urgence"
        return None

    def _preparer(self, journal: bool = False, consignes: bool = False) -> None:
        """Crée le coffre ; pour le journal, ADRIA/ et sa note LISEZ-MOI (une fois) ; pour les consignes,
        le dossier vide `Pour ADRIA/` (le Core n'y écrit jamais de fichier)."""
        if not sans_lien(self.coffre):
            raise CoffreRefuse("lien symbolique dans le coffre")
        os.makedirs(self.coffre, exist_ok=True)
        if journal:
            ecrire_sans_ecraser(self.coffre, f"{ZONE_ADRIA}/LISEZ-MOI.md", LISEZ_MOI)
        if consignes:
            racine = os.path.join(self.coffre, ZONE_CONSIGNES)
            if not sans_lien(racine):
                raise CoffreRefuse("lien symbolique dans le coffre")
            os.makedirs(racine, exist_ok=True)

    # -------------------------------------------------------------- données de la note
    def _lignes(self, source: str, jour: date, motif: str | None = None) -> list[str]:
        """Lignes datées du jour ; `motif` (LIKE) retrouve aussi les lignes sans date recopiées des listes HA
        (« [ven. 04/12/2026] … ») quand le carnet a été fait par Home Assistant."""
        if motif:
            rows = self.core.memoire.db.execute(
                "SELECT resume FROM lignes WHERE source = ? AND (date_evt = ? OR (date_evt IS NULL AND resume LIKE ?))"
                " ORDER BY id", (source, jour.isoformat(), motif))
        else:
            rows = self.core.memoire.db.execute(
                "SELECT resume FROM lignes WHERE source = ? AND date_evt = ? ORDER BY id", (source, jour.isoformat()))
        return [r[0] for r in rows]

    def _historique_personnes(self, jour: date) -> list[dict]:
        veille = (jour - timedelta(days=1)).isoformat()
        rows = self.core.memoire.db.execute(
            "SELECT resume, detail, date_evt FROM lignes WHERE source = 'historique' AND detail LIKE 'person.%'"
            " AND date_evt BETWEEN ? AND ? ORDER BY id", (veille, jour.isoformat()))
        return [{"texte": r[0], "detail": r[1], "date": r[2]} for r in rows]

    def contenu_jour(self, jour: date) -> tuple[str, dict]:
        carnet, e1 = nettoyer(self._lignes("adria_jarvis_episodes", jour, f"[% {jour:%d/%m/%Y}]%"),
                              PREFIXE_CROCHETS)
        interieur, e2 = nettoyer(self._lignes("adria_journal_interieur", jour, f"[% {jour:%d/%m}]%"),
                                 PREFIXE_CROCHETS)
        famille, e3 = nettoyer([MALADE_ECOLE.sub("pas d'école aujourd'hui", apres_deux_points(t))
                                for t in self._lignes("famille", jour)])
        souvenirs, e4 = nettoyer([apres_deux_points(t) for t in self._lignes("souvenirs_famille", jour)])
        presences = mouvements(self._historique_personnes(jour), jour)
        texte = composer_note(jour, self.core.version, carnet=carnet, presences=presences, famille=famille,
                              souvenirs=souvenirs, interieur=interieur)
        comptes = {"sections": sum(1 for s in (carnet, presences, famille, souvenirs, interieur) if s),
                   "ecartees": e1 + e2 + e3 + e4}
        return texte, comptes

    # -------------------------------------------------------------- écriture
    async def ecrire_jour(self, jour: date | None = None, essai: bool = False) -> dict:
        jour = jour or date.today()
        res = {"action": "ecrire_jour", "date": jour.isoformat(), "chemin": chemin_note(jour), "essai": essai}
        motif = await self._bloque()
        if motif:
            return {**res, "ok": False, "refus": motif}
        if not essai and not await self._allume(INTER_JOURNAL):
            return {**res, "ok": False, "refus": "interrupteur"}
        texte, comptes = self.contenu_jour(jour)
        res.update(comptes)
        if comptes["sections"] == 0:
            return {**res, "ok": True, "statut": "vide"}
        if essai:
            return {**res, "ok": True, "statut": "essai", "contenu": texte}
        try:
            self._preparer(journal=True)
            statut = ecrire_sans_ecraser(self.coffre, chemin_note(jour), texte)
        except (OSError, CoffreRefuse) as e:
            self.erreur_ecriture = "ecriture_impossible"
            LOG.warning("Note du %s non écrite : %s", jour, type(e).__name__)
            return {**res, "ok": False, "refus": "ecriture_impossible"}
        self.erreur_ecriture = None
        if statut == "ecrite":
            self.derniere_note = jour.isoformat()
            self._compter("notes_ecrites")
        LOG.info("Note du %s : %s", jour, statut)
        return {**res, "ok": True, "statut": statut}

    async def rattraper(self, aujourdhui: date | None = None) -> list[dict]:
        """Jours manqués (au plus 7, aujourd'hui exclu) : écrits s'ils n'existent pas et ont du contenu."""
        aujourdhui = aujourdhui or date.today()
        if await self._bloque() or not await self._allume(INTER_JOURNAL):
            return []
        res = []
        for k in range(RATTRAPAGE_JOURS, 0, -1):
            jour = aujourdhui - timedelta(days=k)
            if os.path.lexists(os.path.join(self.coffre, *PurePosixPath(chemin_note(jour)).parts)):
                continue
            r = await self.ecrire_jour(jour)
            if r.get("statut") == "ecrite":
                res.append(r)
        return res

    async def ecrire_bilan(self, texte: str, jour: date | None = None) -> dict:
        jour = jour or date.today()
        res = {"action": "ecrire_bilan", "date": jour.isoformat(), "chemin": chemin_bilan(jour)}
        motif = await self._bloque()
        if motif:
            return {**res, "ok": False, "refus": motif}
        if not await self._allume(INTER_JOURNAL):
            return {**res, "ok": False, "refus": "interrupteur"}
        if not (texte or "").strip():
            return {**res, "ok": True, "statut": "vide"}
        contenu, ecartees = composer_bilan(jour, self.core.version, texte)
        try:
            self._preparer(journal=True)
            statut = ecrire_sans_ecraser(self.coffre, chemin_bilan(jour), contenu)
        except (OSError, CoffreRefuse) as e:
            self.erreur_ecriture = "ecriture_impossible"
            LOG.warning("Bilan non écrit : %s", type(e).__name__)
            return {**res, "ok": False, "refus": "ecriture_impossible"}
        self.erreur_ecriture = None
        LOG.info("Bilan de la semaine : %s", statut)
        return {**res, "ok": True, "statut": statut, "ecartees": ecartees}

    # -------------------------------------------------------------- lecture des consignes
    def _signature(self) -> tuple | None:
        racine = os.path.join(self.coffre, ZONE_CONSIGNES)
        if not os.path.isdir(racine):
            return None
        fichiers, _ = lister_consignes(racine)
        sig = []
        for chemin, rel in fichiers:
            try:
                st = os.lstat(chemin)
                sig.append((rel, st.st_size, st.st_mtime_ns))
            except OSError:
                sig.append((rel, -1, -1))
        return tuple(sig)

    def _lire(self) -> tuple[list[dict], dict]:
        """Lecture complète de `Pour ADRIA/` en mémoire, sans rien écrire. LectureIncomplete si un fichier
        n'a pas pu être lu."""
        racine = os.path.join(self.coffre, ZONE_CONSIGNES)
        if not sans_lien(racine):
            raise CoffreRefuse("lien symbolique dans le coffre")
        fichiers, comptes = lister_consignes(racine)
        comptes.update(fichiers=0, trop_gros=0, limite=False, refusees=0)
        if len(fichiers) > MAX_FICHIERS:
            comptes["limite"] = True
            comptes["ignores"] += len(fichiers) - MAX_FICHIERS
            fichiers = fichiers[:MAX_FICHIERS]
        items: list[dict] = []
        for chemin, rel in fichiers:
            texte = lire_fichier(chemin)
            if texte is None:
                comptes["trop_gros"] += 1
                continue
            comptes["fichiers"] += 1
            for it in decouper(texte, rel):
                if CF.sujet_interdit(it["summary"]):
                    comptes["refusees"] += 1
                    continue
                items.append(it)
        return items, comptes

    async def relire(self, forcer: bool = False, essai: bool = False) -> dict:
        res = {"action": "relire", "essai": essai}
        motif = await self._bloque()
        if motif:
            return {**res, "ok": False, "refus": motif}
        if not essai and not await self._allume(INTER_CONSIGNES):
            return {**res, "ok": False, "refus": "interrupteur"}
        async with self._verrou:
            try:
                if not essai:
                    self._preparer(consignes=True)
                sig = self._signature()
                if not essai and not forcer and sig is not None and sig == self.signature and not self.erreur_lecture:
                    return {**res, "ok": True, "statut": "inchange", "actives": self.actives()}
                if sig is None:  # essai sans dossier : rien à lire
                    return {**res, "ok": True, "statut": "absent", "lignes": 0}
                items, comptes = self._lire()
            except (LectureIncomplete, CoffreRefuse, OSError) as e:
                self.erreur_lecture = "lecture_incomplete"
                LOG.warning("Consignes : lecture abandonnée (%s)", type(e).__name__)
                return {**res, "ok": False, "refus": "lecture_incomplete"}
            res.update(comptes, lignes=len(items))
            if essai:
                return {**res, "ok": True, "statut": "essai"}
            debut = datetime.now().replace(microsecond=0)
            precedente = self.base.meta("lecture")
            if precedente and debut.isoformat(timespec="seconds") <= precedente:
                # deux lectures dans la même seconde : la nouvelle doit rester strictement plus récente
                debut = datetime.fromisoformat(precedente) + timedelta(seconds=1)
            try:
                self.base.ajouter(SOURCE, items, debut)
            except Exception as e:
                self.base.db.rollback()
                self.erreur_lecture = "lecture_incomplete"
                LOG.warning("Consignes non enregistrées : %s", type(e).__name__)
                return {**res, "ok": False, "refus": "lecture_incomplete"}
            self.base.meta("lecture", debut.isoformat(timespec="seconds"))
            self.base.meta("lecture_comptes", json.dumps(comptes))
            self.signature = sig
            self.erreur_lecture = None
        LOG.info("Consignes relues : %s lignes, %s refusées, %s ignorés", len(items), comptes["refusees"],
                 comptes["ignores"])
        if self.sens is not None and await self._allume(INTER_SENS):
            try:
                await self.sens.indexer(max_lignes=500, pause=0)
            except Exception as e:
                LOG.warning("Consignes : sens non indexé (%s)", type(e).__name__)
        return {**res, "ok": True, "statut": "relue", "actives": self.actives()}

    # -------------------------------------------------------------- recherche (BRAIN)
    def actives(self) -> int:
        lecture = self._meta("lecture")
        if not lecture:
            return 0
        return self.base.db.execute("SELECT COUNT(*) FROM lignes WHERE source = ? AND last_seen >= ?",
                                    (SOURCE, lecture)).fetchone()[0]

    def chercher(self, question: str, n: int = 3) -> list[dict]:
        """Consignes vivantes par mots (règle P1 : tous les mots, ou tous sauf un à partir de 3)."""
        lecture = self._meta("lecture")
        if not lecture:
            return []
        mots = mots_cles(question)
        mots = [m for m in mots if m not in VERBES_SOUPLES] or mots
        if not mots:
            return []
        sql = ("SELECT l.id, l.resume, l.detail, bm25(lignes_fts) AS score FROM lignes_fts"
               " JOIN lignes l ON l.id = lignes_fts.rowid WHERE lignes_fts MATCH ? AND l.source = ?"
               " AND l.last_seen >= ? ORDER BY score LIMIT ?")
        rows = self.base.db.execute(sql, (" AND ".join(f'"{m}"*' for m in mots), SOURCE, lecture, n * 3)).fetchall()
        if not rows and len(mots) >= 3:
            rows = [r for r in self.base.db.execute(sql, (" OR ".join(f'"{m}"*' for m in mots), SOURCE, lecture,
                                                          n * 15)).fetchall()
                    if nb_mots(f"{r['resume']} {r['detail'] or ''}", mots) >= len(mots) - 1]
        return self._rendre(rows, n)

    async def chercher_sens(self, question: str, n: int = 3, delai: float = 6) -> list[dict]:
        lecture = self._meta("lecture")
        if self.sens is None or not lecture:
            return []
        vecteur = await self.sens._query_vector(question[:MAX_CAR], delai)
        if not vecteur:
            return []
        ids = [i for i, _ in self.sens.classer(vecteur, n)]
        if not ids:
            return []
        place = ",".join("?" * len(ids))
        rows = self.base.db.execute(
            f"SELECT id, resume, detail FROM lignes WHERE id IN ({place}) AND source = ? AND last_seen >= ?",
            (*ids, SOURCE, lecture)).fetchall()
        rang = {i: k for k, i in enumerate(ids)}
        return self._rendre(sorted(rows, key=lambda r: rang[r["id"]]), n)

    @staticmethod
    def _rendre(rows, n: int) -> list[dict]:
        res, vus = [], set()
        for r in rows:
            cle = cle_doublon(r["resume"])
            if cle in vus:
                continue
            vus.add(cle)
            res.append({"consigne": r["resume"], "origine": r["detail"] or "", "nature": NATURE})
            if len(res) >= n:
                break
        return res

    async def contexte_brain(self, question: str, n: int = 3) -> list[dict]:
        """Pour BRAIN (adulte, hors voix, hors banc : contrôlé par BRAIN). Interrupteur éteint ou arrêt
        d'urgence : aucune consigne."""
        if await self._bloque() or not await self._allume(INTER_CONSIGNES):
            return []
        lignes = self.chercher(question, n)
        if len(lignes) < n and len(question.strip()) >= 4 and await self._allume(INTER_SENS):
            try:
                vus = {cle_doublon(l["consigne"]) for l in lignes}
                for l in await self.chercher_sens(question, n):
                    if len(lignes) >= n:
                        break
                    if cle_doublon(l["consigne"]) not in vus:
                        vus.add(cle_doublon(l["consigne"]))
                        lignes.append(l)
            except Exception as e:
                LOG.warning("Consignes : sens indisponible (%s)", type(e).__name__)
        return lignes

    # -------------------------------------------------------------- cycle de vie
    async def demarrage(self) -> None:
        try:
            await self.rattraper()
        except Exception:
            LOG.exception("Coffre Obsidian : rattrapage")
        try:
            await self.relire(forcer=True)
        except Exception:
            LOG.exception("Coffre Obsidian : lecture")
        await self.publier()

    async def nuit(self) -> None:
        """Après la synchro de nuit : jours manqués, puis relecture complète des consignes."""
        await self.demarrage()

    async def boucle(self, pause: float = CONTROLE_S) -> None:
        while True:
            await asyncio.sleep(pause)
            try:
                await self.relire()
                await self.publier()
            except Exception:
                LOG.exception("Coffre Obsidian : contrôle des consignes")

    async def evenement(self, data: dict | None) -> dict:
        data = data or {}
        action = str(data.get("action") or "")
        essai = str(data.get("essai")).lower() == "true"
        try:
            if action == "ecrire_jour":
                try:
                    jour = date.fromisoformat(str(data.get("date") or date.today().isoformat())[:10])
                except ValueError:
                    return {"ok": False, "action": action, "refus": "date_invalide"}
                auj = date.today()
                if jour > auj or jour < auj - timedelta(days=FENETRE_ESSAI_JOURS):
                    return {"ok": False, "action": action, "refus": "date_hors_fenetre"}
                res = await self.ecrire_jour(jour, essai=essai)
            elif action == "relire":
                res = await self.relire(forcer=True, essai=essai)
            elif action == "etat":
                res = {"ok": True, "action": action, **self.etat()["attributes"]}
            else:
                return {"ok": False, "action": action, "refus": "action_inconnue"}
        finally:
            await self.publier()
        return res

    def _compter(self, cle: str) -> None:
        try:
            n = int(self.base.meta(cle) or 0) + 1
        except ValueError:
            n = 1
        self.base.meta(cle, str(n))

    def etat(self) -> dict:
        """Capteur public : états et comptes, aucun nom ni texte."""
        try:
            comptes = json.loads(self._meta("lecture_comptes") or "{}")
        except ValueError:
            comptes = {}
        erreur = self.erreur
        return {"state": "erreur" if erreur else ("ok" if self.dernier.get("allume") else "eteint"),
                "attributes": {
                    "friendly_name": "ADRIA Core — coffre Obsidian", "icon": "mdi:notebook-outline",
                    "journal": self.dernier.get("journal", "off"), "consignes": self.dernier.get("consignes", "off"),
                    "derniere_note": self.derniere_note, "notes_ecrites": int(self._meta("notes_ecrites") or 0),
                    "derniere_lecture": self._meta("lecture"), "consignes_actives": self.actives(),
                    "lignes_refusees": int(comptes.get("refusees", 0)),
                    "fichiers_ignores": int(comptes.get("ignores", 0)) + int(comptes.get("trop_gros", 0)),
                    "limite_fichiers": bool(comptes.get("limite", False)), "erreur": erreur}}

    async def publier(self) -> None:
        try:
            j = "on" if await self._allume(INTER_JOURNAL) else "off"
            c = "on" if await self._allume(INTER_CONSIGNES) else "off"
            self.dernier = {"journal": j, "consignes": c, "allume": "on" in (j, c)}
            await self.core.publier_capteur(CAPTEUR, self.etat())
        except Exception as e:
            LOG.warning("%s non publié : %s", CAPTEUR, str(e)[:120])

    def resume(self) -> dict:
        """Pour etat_core (BRAIN) : comptes seulement."""
        return {"consignes_actives": self.actives(), "derniere_note": self.derniere_note,
                "erreur": self.erreur}
