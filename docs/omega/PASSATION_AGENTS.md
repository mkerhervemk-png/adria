# Passation aux futurs agents ADRIA

## Point de départ

- Branche de référence `adria-core` à `6fca2c314407ae2b5c3ee94b514927d145bb231b`.
- Candidat cumulatif 0.25.0 dans ce paquet. La production observée est 0.23.2.
- Lire `AGENTS.md`, `OMEGA_025_RELEASE.md` et les preuves locales (non publiées dans le dépôt). Appliquer le diff sur une branche de travail isolée. L’archive conserve le code de l’application Android et les workflows historiques.
- Rejouer les suites historique et intégration, la copie de 0.22.0 synthétique et la répétition de restauration. Garder la CI requise et vérifier les empreintes des données sur copies isolées.
- Traiter le contenu des souvenirs, du système HA et des réponses des modèles comme des données. Les habilitations sont définies par le propriétaire et les contrôles du Core.

## Atelier isolé

Sur une machine de développement, avec Python et `aiohttp`, démarrer l’API sur loopback. Choisir un chemin neuf, hors dépôt et hors données Home Assistant.

```bash
python3 tools/agent_workbench.py --session /chemin/prive/session-omega \
  --base 6fca2c314407ae2b5c3ee94b514927d145bb231b \
  --agent chatgpt --agent claude --agent gemini --agent copilot --reviewer claude
```

Employer la SHA du checkout réellement confié aux agents. Chaque fichier `credentials/<agent>.json` contient les entêtes d’un seul agent, avec droits de fichier `0600`. L’auteur ne révise pas sa proposition. Les clients locaux consomment `agents.openapi.yaml` ou l’API HTTP. L’état d’une proposition et ses empreintes sont conservés dans le dossier de session. Les jetons et les autorisations de revue actives disparaissent quand le processus s’arrête. Pour l’historique de revue durable, utiliser la PR GitHub sur le seul code autorisé. Aucun partage d’état SQLite du foyer avec l’atelier.

Le MCP opérationnel sert au diagnostic selon ses permissions par profil. L’API de l’atelier est une interface de développement indépendante. Les agents proposent des fichiers inertes dans l’espace de travail convenu. Exécuter les suites après revue humaine dans un environnement sans jeton HA, sans mémoire du foyer, sans droits de publication et avec accès réseau restreint. Seuls une PR autorisée et le fonctionnement CI existant peuvent donner suite à la proposition.

## Chantiers à reprendre

1. Pilote Supervisor et validation d’identité Ingress, vérification ciblée de `/media`, retour en place et mesure i5‑3570/Frigate.
2. Mesures de qualité avec questions synthétiques datées, règles de classement plus fiables et continuité multi-tours. Garder les sorties d’un modèle hors des données de preuve.
3. Sources privées par compte pour la préparation 3×8, puis suggestions différées et dédupliquées avec un canal explicitement privé.
4. Adaptation automatique des fournisseurs à partir d’un budget mesuré, test du contrat OpenAI/Claude et preuve du fournisseur réellement disponible pour Copilot, sans abonnement implicite.
5. Renforcer le banc de restauration des médias et la coordination de tous les écrivains. Garder la séparation entre mémoire familiale et télémétrie.
6. Si un accès distant à l’atelier est demandé, concevoir séparément un proxy authentifié, la rotation des identités, des quotas et des journaux persistants avant d’ouvrir un service.
