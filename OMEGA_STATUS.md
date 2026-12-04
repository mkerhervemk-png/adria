# Transmission ADRIA OMEGA

Base : archive adria-adria-core.zip, Core 0.22.5. Correctifs locaux cumulés F01/F02/F05/F06. Aucun déploiement attesté.

- F01 : passe.py, monde.py, tests d'intégration agenda.
- F02 : routeur.py, omega_router.py, tests routeur.
- F05 : confidentialite.py, tests sécurité ; compatibilité des anciens événements à revoir.
- F06 : maintenance.py, tests maintenance ; diagnostic partiel.
- F03/F04/F07/F08/F09/F10 : non terminés.
- F11 : contrat de maintenance partagé AGENTS.md et CLAUDE.md ; pas de service d'exécution autonome ni de nouveau droit MCP.

Le module historique evolution.py enregistre les leçons et corrections ; il ne modifie pas le code source. Conserver cette distinction.

## Universal Agent Bridge
Validateur de propositions local : agent_bridge.py. Identite authentifiee et registre administrateur requis en amont. Aucun transport, aucune execution ni autorisation de deploiement. 474 tests locaux reussis.

## F13
Local in-memory credential registry: issue, revoke, authenticated proposal validation. No transport, persistence or deployment. 480 tests passed.

## F04
Backup staging component, SQLite online backup and Guardian lock, allowlisted media, SHA-256 verification. No scheduling or restore integration. 484 tests passed.

## F12/F14
F12 stages inert proposals. F14 adds authenticated peer review, author exclusion, reviewer allowlist and content hash verification. Reviews are volatile and never authorize deployment. 498 tests passed locally. No production changes.

## OMEGA FUSION 01
Local cumulative suite: 552 passed. Cross-module evolution test; revoked reviewers no longer count. No production deployment or API exposure.

## Fusion 02
Opt-in aiohttp REST application factory, no production listener. Bearer credentials and agent allowlist; stage inert base64 payloads, inspect own proposals or reviewer status, peer review. No deployment endpoint. MCP adapter, TLS, quotas, persistent identity and trusted runner remain pending. 553 local tests passed.

## Fusion 04-A
Verified offline restore staging, trusted external manifest digest required, strict top-level allowlist. No live restore, scheduling or crash-atomic activation. 568 tests passed.

## 0.23.0 — intégration réelle (reprise par Claude Code, 30/11/2026)
Départ : `adria-core` 7015a1c (0.22.5 + G0.1), production observée 0.22.5 démarrée, identique à la base de l'archive.
- Nouveau `app/omega_runtime.py` : identité vérifiée par `context.user_id` de HA (option privée `omega_identites`),
  apprentissage F08 (événement `adria_core_apprentissage`, `/data/adria_omega.db`), anticipation F09 (échéances
  réelles des suivis), conseil F10 (budget obligatoire, admin vérifié, `question_publique` explicite), capteur
  `sensor.adria_core_omega` sans donnée privée. Tout éteint par défaut.
- `main.py` : BRAIN reçoit les adaptateurs ; liaison d'identité par requête (ContextVar) ; nouvel événement.
- `routeur.py` : chaînes de fond rapide/profond à durée historique complète (le budget global de 180/240 s
  hérité empêchait d'atteindre Ollama).
- `passe.py` : guide TV exclu de « Mon passé ».
- `self_learning.py` : lectures `heads`, `counts`.
- Tests : `tests/test_omega_runtime.py` (18) ; suite complète 661 réussis en local (Python 3.13) ; ajoutés à
  l'étape de sécurité de la CI. Image Docker : construite par la CI (registre bloqué dans l'environnement de
  développement).
- Non fait, volontairement : API agents exposée (aucune écoute réseau), voix personnalisée (pas de canal
  d'identité fiable), sauvegarde OMEGA planifiée (pas de rotation : disque), ingress strict, restauration live.
- Prochaine étape : renseigner `omega_identites` (user_id HA de chaque adulte) puis activer progressivement
  `omega_apprentissage`, `omega_anticipation`, et le conseil avec plafonds.

## OMEGA 0.25.0 Intelligence — candidat

Base comparée à GitHub `6fca2c3`, Home Assistant 0.23.2 et archive renforcée (697 tests reproduits).
Interface privée OMEGA dans Ingress, BRAIN local, historique court, briefing 3×8, apprentissage, conseil public borné, diagnostic de maintenance et atelier de développement isolé. Voir [journal et preuves](OMEGA_025_RELEASE.md). Le déploiement dépend d’une validation Supervisor et d’une restauration réelle répétée hors production.

## OMEGA 0.25.1 — candidat pour pilote isolé

Reprise depuis l’archive cumulative 0.25.0 dont l’empreinte a été vérifiée. Le paquet 0.25.1 évoqué précédemment n’était pas récupérable. Les corrections connues ont été reproduites à partir du code disponible.

- `app/bundle_media.py`, `memory_bundle.py`, `resilience_gate.py`, `resilience_cli.py` et `migration_rehearsal.py` réunissent les bases et les médias ADRIA pour la restauration hors ligne. Les tests couvrent les empreintes, les répertoires vides, l’absence déclarée de la base OMEGA, son journal orphelin et Frigate hors périmètre.
- `app/omega_ingress.py` conserve les quarts qui débordent sur la fenêtre d’agenda et trie les répétitions d’heure en UTC. Les tests exercent également la lecture du quart pendant une panne d’agenda.
- Les résultats et les contrôles de mise en service sont dans [la note 0.25.1](OMEGA_0251_RELEASE.md). Dernière lecture de la production le 2 décembre 2026 : 0.23.2. La prochaine étape est un pilote sur un Supervisor distinct et une répétition avec une vraie copie isolée.

## OMEGA 0.25.2 — candidat corrigé après audit Claude du 2 décembre 2026 (non déployé)

- Correctif : `resilience_gate.py` et `resilience_cli.py` lisent `options.json`. Si `archive_dossier` sort des quatre dossiers ADRIA, la capture est refusée jusqu’à ce que le dossier soit déclaré avec `--uncovered-path`. Avant ce correctif, il manquait au paquet sans aucun signal (`media_missing: []`). Tests ajoutés à `tests/test_resilience_gate.py`.
- Tests réellement exécutés : 726 sur Python 3.13 (hôte) et 726 dans l’image amd64 (Alpine 3.24, Python 3.14). Banc Ingress simulé : 33/33. Retour arrière 0.23.2 → 0.25.1 → 0.23.2 sur les mêmes volumes, avec données synthétiques.
- CI : la première exécution sur la branche a échoué à « Tous les tests ». `tests/test_omega_operability.py` importe `tools/agent_workbench.py`, à la racine du dépôt, alors que la CI ne montait que `adria_core/`. Le workflow monte désormais le dépôt entier (nom du contrôle `adria-core-tests` inchangé, aucun test retiré).
- Limites : construction `docker build` sur `ghcr.io/home-assistant/amd64-base` impossible depuis l’environnement d’audit (registre bloqué). Ni vrai Supervisor ni CI GitHub n’ont été exercés. Aucune mesure n’a été faite sur le matériel cible avec Frigate.
- CI GitHub `adria-core-tests` verte sur la branche (construction de l’image sur `amd64-base`, 375 tests de sécurité, 726 tests, couverture 84 %). Version portée à 0.25.2 pour distinguer le candidat corrigé de l’archive 0.25.1.
- Prochaine étape : pilote sur un Supervisor distinct, répétition sur une vraie copie de la maison, mesure avec Frigate, puis autorisation explicite du propriétaire pour 0.25.2.

## OMEGA 0.26.0 — candidat (Claude, 2 décembre 2026, non déployé)

Départ `150a137` (0.25.1), puis fusion de `31ca756` (0.25.2, PR #20). Production lue : 0.23.2, saine. Détail et activation : [note 0.26.0](OMEGA_026_RELEASE.md).
- Fichiers : `app/action_gateway.py` (nouveau), `app/voice_ingress.py` (nouveau), `app/main.py`, `app/omega_ingress.py`,
  `config.yaml`, `README.md`, `.github/workflows/adria-core-tests.yml` (étape de sécurité complétée),
  tests `test_action_gateway.py`, `test_voice_ingress.py`, `test_omega_operability.py`, `test_omega_ingress.py`.
- Étape 5 : passerelle proposition → accord admin vérifié (empreinte, usage unique, 5 min) → Guardian → exécution →
  vérification → retour arrière (1 h). 2 incidents en 7 jours suspendent la passerelle. Éteinte par défaut.
- Étape 6 : voix raccordée à `VoiceGateway`. Enveloppe HA de confiance, appareils autorisés, voix toujours inconnue.
  Éteinte par défaut.
- Vie privée : `sensor.adria_core.dernier_carnet` réduit à l'état. Le contenu se lit dans le panel OMEGA admin.
- Banc : O5 reçoit la vue du foyer d'office (Guardian). O2/R2 déjà couverts depuis 0.22.4. Rejeu au pire cas : 3/3.
- Accord : panel OMEGA « Actions validées » et notification à boutons (`omega_actions_notifier`, compte admin seul).
- Inventaire : `docs/raccordement_ha_026.md`. Aucun déclencheur HA de `adria_core_brain`.
- Tests : 726 → 762 réussis en local (Python 3.13). Image Docker, CI GitHub et Supervisor réel non exercés.
- CI GitHub `adria-core-tests` verte sur `6094d33` (exécution manuelle, construction de l'image comprise).
- Scripts HA installés le 2 décembre 2026 sur autorisation de Mael : `script.adria_brain_voix` et `script.adria_action_validee`
  (modèles de `docs/raccordement_ha_026.md`). Ils restent sans effet sous 0.23.2 (aucun abonné aux événements).
- Pilote non lancé. Lecture de l'appli en production : 0.23.2, `omega_identites` ne contient aucun compte `admin`, donc
  aucun accord ne serait possible. Il faut aussi fusionner la PR #21 vers `adria-core`, une sauvegarde vérifiée et
  l'accord explicite de Mael sur la version et le périmètre. Aucun outil MCP ne modifie les options de l'appli.
- 2 décembre 2026, 19h08 : sauvegarde partielle de l'appli en 0.23.2 (`96c531c6`), vérifiée dans la liste. Fusion de la PR #21
  refusée par la règle de `adria-core` : le contrôle `adria-core-tests` doit venir d'un événement `pull_request`, et les
  poussées de la session n'en déclenchent pas (l'exécution manuelle verte sur `fb603ab` ne compte pas). Aucun contournement.
- Prochaine étape : Mael déclenche le contrôle de la PR depuis GitHub, fusionne, met à jour l'appli, ajoute son compte `admin`
  et les options du pilote ; puis essais.

## 0.26.1 — sauvegarde : dossier d'archives attesté (4 décembre 2026)

Départ `adria-core` `6ee7beb` (0.26.0, PR #21). Production relevée le 3 décembre (lecture HA) : 0.26.0 installée.
- Fichiers : `adria_core/app/bundle_media.py`, `memory_bundle.py`, `migration_rehearsal.py`, `resilience_cli.py`,
  `resilience_gate.py`, `tests/test_bundle_media.py`, `tests/test_omega_operability.py` (version), `tools/measure_omega.py`,
  `docs/omega/RESTAURATION.md`,
  `docs/omega/CHANGELOG.md`, `adria_core/README.md`, `config.yaml`, `app/main.py` (version).
- Le manifeste atteste `archive_dossier`. `--require-archive` refuse un paquet sans le dossier configuré. Code utilisé
  par la commande hors ligne uniquement : aucun effet en marche normale.
- Écarté de cette version : routage local élargi de BRAIN (`hybrid_privacy`). Il attend une mesure d'Ollama en production.
- Tests réellement exécutés en local (Python 3.13) : 762 avant, 767 après, Ruff (E9, F63, F7, F82),
  `tools/measure_omega.py --rows 10000`. Image Docker et Supervisor réel non exercés ici.
- Prochaine étape : contrôle `adria-core-tests` de la PR, fusion, sauvegarde partielle de l'appli, mise à jour hors du
  créneau de sauvegarde de nuit, vérification de `sensor.adria_core`.

## 0.27.0 — coffre Obsidian : journal du jour et consignes (Claude, 4 décembre 2026, non déployé)

Départ `adria-core` `8b469fa` (0.26.1). Production lue le 4 décembre (liste des applis HA) : 0.26.0, mise à jour
0.26.1 proposée. Branche `feature/obsidian-0.27.0`. Architecture validée par Mael le 4 décembre (consignes en local
avec Ollama, S24 synchronisé partout, heures d'arrivée et de départ dans la note du jour).
- Fichiers : `adria_core/app/obsidian.py` (nouveau), `app/main.py` (version, branchements : carnet, bilan, nuit,
  démarrage, boucle de 10 min, événement, capteur, `etat_core`), `app/brain.py` (consignes adulte hors voix et banc,
  réponse de secours), `app/hybrid_privacy.py` (source `obsidian`), `app/confidentialite.py` (`JAMAIS_RESTREINTS`),
  `config.yaml` (option `obsidian_coffre`), `README.md`, `tests/test_obsidian.py` (nouveau),
  `tests/test_omega_operability.py` (version, aucune base créée tant que tout est éteint),
  `.github/workflows/adria-core-tests.yml` (étape de sécurité complétée), `docs/omega/CHANGELOG.md`.
- Tests réellement exécutés en local (Python 3.13) : 767 avant, 808 après ; Ruff (E9, F63, F7, F82).
  Image Docker, CI GitHub et Supervisor réel non exercés ici.
- Limites : le paquet de restauration hors ligne (`resilience_cli.py`) ne couvre pas encore le coffre ni
  `/data/adria_obsidian.db` (l'ajouter change le format des manifestes : à faire à part, avec compatibilité des
  anciens paquets). Recherche par le sens des consignes testée avec un faux Ollama seulement.
- Prochaine étape : contrôle `adria-core-tests` de la PR, fusion, sauvegarde partielle de l'appli, mise à jour,
  création des deux interrupteurs, essai `adria_core_obsidian` {action: ecrire_jour, essai: true}, puis écriture
  allumée, consignes en dernier.

