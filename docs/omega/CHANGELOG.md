# Journal des modifications OMEGA

## 0.27.0

- Coffre Obsidian (`app/obsidian.py`, éteint par défaut). Option `obsidian_coffre` (défaut `/media/adria_obsidian`), refusée hors de `/media`, avec `..`, ou croisant un dossier ADRIA ou l'archive.
- Écriture (`input_boolean.adria_core_obsidian_journal`) : note du jour dans `ADRIA/Journal/` après un carnet réussi (carnet, arrivées et départs `person.*` sans zone, journée des enfants, souvenirs, journal intérieur ; aucune ligne de santé ni de sécurité), bilan du dimanche dans `ADRIA/Bilans/`. Jamais d'écrasement ; rattrapage de 7 jours au démarrage et la nuit.
- Lecture (`input_boolean.adria_core_obsidian_consignes`) : `Pour ADRIA/` vers la base séparée `/data/adria_obsidian.db` ; tout ou rien, lignes vivantes, sujets interdits refusés, 200 fichiers et 64 Ko par fichier.
- BRAIN : jusqu'à 3 consignes pour un adulte, hors voix et hors banc ; mission en local uniquement (`hybrid_privacy` : source `obsidian`), conseil coupé. `obsidian` refusée dans `memoire_sources_enfant` et `memoire_sources_inconnu`.
- Événement `adria_core_obsidian` (`ecrire_jour`, `relire`, `etat`, avec `essai`) ; capteur `sensor.adria_core_obsidian` (états et comptes).
- Non couvert : le paquet de restauration hors ligne n'inclut pas encore le coffre ni `/data/adria_obsidian.db`.

## 0.26.1

- Sauvegarde hors ligne : le manifeste atteste `archive_dossier` (`captured`, `absent` ou `uncovered`). Nouvelle option `--require-archive` pour `verify` et `rehearse`. Avec `--media`, la capture exige une source de configuration (`options.json` de la copie, `--options` ou `--archive-dossier`) ; un `options.json` illisible bloque la capture. Les anciens paquets restent lisibles (`unverified`).
- Aucun changement de BRAIN, de la voix ni de la passerelle d'action.

## 0.26.0

- Passerelle d'action validée (`omega_actions`, éteinte par défaut) : proposition par une personne vérifiée, accord d'un admin vérifié lié à l'empreinte, usage unique, 5 min, Guardian avant exécution, résultat vérifié, retour arrière unique (1 h), suspension après 2 incidents en 7 jours. Accord par événement, panel OMEGA ou notification à boutons (`omega_actions_notifier`).
- Voix raccordée (`omega_voix`, éteinte par défaut) : enveloppe HA de confiance, appareils autorisés, anti-rejeu, heures de silence ; une voix reste « inconnue ».
- `sensor.adria_core.dernier_carnet` réduit à l'état ; le texte se lit dans le panel OMEGA admin.
- BRAIN : vue du foyer lue d'office pour les questions de présence (banc O5), sous contrôle du Guardian.
- Guide de raccordement et inventaire : `docs/raccordement_ha_026.md`.

## 0.25.2

- Capture hors ligne : refus si `archive_dossier` sort des quatre dossiers ADRIA de `/media` sans être déclaré par `--uncovered-path` ; la sortie indique `options_checked` et `uncovered_custom_paths`.
- CI : le conteneur de test monte le dépôt entier (`tools/agent_workbench.py` requis par un test d'intégration). Aucun test retiré, nom du contrôle inchangé.

## 0.25.1

- Capture et répétition coordonnées des bases et des quatre dossiers ADRIA autorisés de `/media`, inventaire vérifié inclus. Le format historique reste lisible.
- Absence explicite de la base OMEGA prise en charge dès la capture, avec contrôle des journaux SQLite orphelins.
- Agenda du briefing 3×8 corrigé pour les événements qui chevauchent minuit et pour l’heure répétée du passage à l’heure d’hiver.

## 0.25.0

- Cumul de la branche GitHub ADRIA Core 0.23.2 et de la surcouche 0.24 renforcée. Sauvegarde planifiée de `adria_omega.db` si l’option de backup est activée, avec vérification et nouvelle tentative après échec de la capture secondaire. Les deux instantanés sont indépendants.
- Panel authentifié par l’Ingress Supervisor existant, avec liste d’identités administrée, rejet des propriétaires ambigus, réponses hors cache et onglets selon le rôle.
- Conversation BRAIN en local direct avec demande priorisée dans le prompt, relance par identité, contrôle des citations et des propositions. Le panel privé ne publie pas les questions dans le capteur BRAIN.
- Briefing sans LLM à partir du quart et de l’agenda configurés pour le compte, des échéances du Core et du fuseau Europe/Paris.
- Apprentissage confirmé par le propriétaire dans l’interface, avec historique SQLite append-only. Les révocations ajoutent une transition.
- Conseil multi-IA parallélisé sous une échéance commune. Indication de réponse unique, accord textuel ou avis divergents. Autorisation manuelle du prompt public.
- Exposition privée des diagnostics consultatifs existants, sans accès d’écriture à la configuration HA.
- Atelier exécutable par les futurs agents sur une machine de développement, avec proposition inerte, empreinte et revue indépendante.
- Option `sens_lot_indexation` de 1 à 32. Le lot historique reste la valeur par défaut. Les appels Ollama directs et d’embeddings refusent la redirection HTTP.
- Tests HTTP d’intégration, cohérence d’identité, préservation SQLite, sécurité locale et couverture du format installable. Le contrôle GitHub bloquant conserve son nom.
