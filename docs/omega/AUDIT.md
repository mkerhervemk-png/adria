# Audit des sources et de la production

## Comparaison réalisée avant édition

| Source | Résultat observé |
|---|---|
| GitHub `mkerhervemk-png/adria`, branche `adria-core` | `6fca2c314407ae2b5c3ee94b514927d145bb231b`, ADRIA Core 0.23.2, 662 tests réussis localement |
| Export `adria-adria-core (1)(1).zip` | Contenu identique au checkout GitHub, hors métadonnées Git |
| `ADRIA_OMEGA_PASSATION_CLAUDE-1.zip` | Instantané antérieur. Son dossier `source/` manque notamment `omega_runtime.py`, son test intégré et les corrections livrées sur `adria-core` |
| `ADRIA_OMEGA_024_RUNTIME_HARDENED(1).zip` | Surcouche de résilience sur le même commit. Le numéro interne restait 0.23.2. Les **697 tests annoncés** ont été reproduits. Ce contenu est la base cumulative retenue |
| Home Assistant de production | Lecture seule : ADRIA Core 0.23.2 installée, capteurs et interrupteurs `input_boolean.adria_core_*` inventoriés. Relevés détaillés conservés hors du dépôt |

Les contrôles Home Assistant ont été faits en lecture seule le 30 novembre 2026 à la fin de soirée, heure de Paris. La version de l’application a été comparée au capteur publié. Le commit exact de l’image installée ne peut pas être déduit du numéro de version. Les options privées, les contenus des caméras et les bases actives n’ont pas été copiés pour cette comparaison.

L’inventaire des sauvegardes automatiques ne liste pas `/media`. Il faut donc vérifier séparément les documents, formulaires, archives et ancres ADRIA dans `/media` ainsi que leur restauration. La présence d’un backup dans Supervisor ne prouve pas sa restauration.

## Capacités du candidat

| Chantier | Parcours dans le code livré | Limite ouverte |
|---|---|---|
| Cognition | Interface privée → BRAIN → lectures Guardian → Ollama → vérification locale. Relance explicite avec la question précédente. Une correction des références et jusqu’à cinq étapes de plan consultatif | Continuité sur une question, par compte, 20 min. Vérification lexicale et structurelle. Aucune mesure qualitative en production |
| Mémoire | SQLite et bge-m3 historiques. Apprentissage confirmé depuis l’interface privée. Sauvegardes des bases principale et OMEGA. Répétition hors ligne | Aucun nouvel apprentissage implicite d’habitudes ou réécriture nocturne dans ce lot. La consolidation historique conserve sa propre configuration |
| Proactivité | Briefing privé avec quart autorisé, agenda aujourd’hui et demain, échéances existantes et heures de silence. Calcul sans LLM | Pas de nouvelles notifications ni de déduction du futur quart. Les automatisations HA de départ existantes gèrent déjà des annonces |
| Hybride | Chaînes historiques Gemini, Gemini Lite, Claude, API HA optionnelles OpenAI et Copilot, Ollama. Transport local direct pour le panel privé. Coupe-circuits et délais historiques | Fournisseurs réels, coûts et disponibilité doivent être vérifiés au pilote. Aucune automatisation d’achat, aucun abonnement ajouté |
| Conseil | Deux consultations au maximum par mission de conseil UI, simultanées et isolées sur un prompt explicitement public. Budget SQLite persistant, résultat dégradé et signalement des divergences | L’accord textuel ne vérifie pas une affirmation. Les plafonds reposent sur des estimations par appel et les factures restent celles des fournisseurs |
| Autonomie supervisée | Diagnostic consultatif issu des résultats du service de maintenance Core, y compris les alertes persistantes. Plans soumis au Guardian. Atelier de proposition et revue sur un poste séparé | Aucun agent n’exécute ses propres propositions ni ne modifie ses permissions. Les corrections exécutables passent par une revue humaine et une CI isolée |
| Agents externes | GitHub, branches et PR. Atelier REST exécutable avec OpenAPI et jetons par agent. MCP domestique existant en lecture seule | L’atelier REST est local. Les identités et revues actives expirent avec le processus. Aucun nouvel outil MCP d’écriture |
| Maison | Quart et agenda déjà utilisés par les automatisations existantes, référencés par option. Aucune entité à créer pour ce lot | Les intégrations historiques (assistants vocaux, caméras, TV, sécurité) restent à rejouer dans le pilote pour attester leur bon fonctionnement avec cette version |
| Matériel | Un seul BRAIN privé à la fois, indexation bge-m3 réglable par lots, cache existant. Travail du conseil borné et sans IA locale supplémentaire | Mesures de CPU, RAM et latence Ollama sur le matériel cible avec Frigate en fonctionnement à faire en production pilote |

Une réponse BRAIN ou d’apprentissage renvoyée sur le bus HA historique participe à un canal partagé. Quand `omega_ingress_prive` est actif, les extensions OMEGA liées à l’identité sont déplacées dans le panel et les résultats privés y restent. Le bus de compatibilité des commandes historiques conserve sa propre politique. Toute migration de consommateurs du bus OMEGA doit être vérifiée avant d’activer l’option en production.

## Fournisseurs observés dans Home Assistant

| Fournisseur | Lecture de l’instance |
|---|---|
| Gemini et Gemini Lite | `ai_task.google_ai_task_5` et `ai_task.google_ai_task` présents |
| Claude | `ai_task.claude_ai_task` présente |
| Ollama | `ai_task.adria_secours` présente |
| OpenAI | `ai_task.adria_openai` introuvable. Entité à créer seulement si une API autorisée est raccordée |
| Copilot | `ai_task.adria_copilot` introuvable. Entité à créer seulement si un adaptateur autorisé est raccordé |

La présence d’une entité ne vaut pas test d’inférence. Le SDK GitHub Copilot documente son propre contrat d’authentification. Aucun pont Microsoft Copilot ou GitHub Copilot vers Home Assistant n’a été supposé. [Authentification GitHub Copilot SDK](https://docs.github.com/en/copilot/how-tos/copilot-sdk/auth/authenticate) · [Facturation ChatGPT et API OpenAI](https://help.openai.com/fr-fr/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform)
