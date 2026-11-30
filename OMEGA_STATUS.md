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

## 0.23.1 / 0.23.2 — déploiement constaté en production (30/11/2026)
- 0.23.0 installée à 03h11 mais refusée au démarrage par le Supervisor : liste `omega_identites` du schéma sans
  valeur par défaut. 0.23.1 : valeurs par défaut `[]` + test (chaque liste/option obligatoire a sa valeur).
- 0.23.1 en marche à 03h19 : mémoire intacte (33 410 lignes), agenda en échec identifié : `calendar.livebox_6_call_log`.
- 0.23.2 : journaux d'appels exclus de « Mon passé ». Constaté à 07h07 : version 0.23.2, `sensor.adria_core` = ok,
  aucune erreur, 33 497 lignes, `sensor.adria_core_omega` présent sans donnée privée, 3 identités configurées.
- Sauvegarde préalable : 77d9bd4e (0.22.5). Tests : 662 (local et image CI).
- Prochaine étape : activer `omega_apprentissage`, puis `omega_anticipation` ; conseil seulement avec plafonds.
