# Journal des modifications OMEGA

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
