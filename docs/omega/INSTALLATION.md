# Installation et pilote Home Assistant

## Choisir l’environnement

Le dossier `adria_core/` à la racine du ZIP constitue le paquet source de l’application Home Assistant. Il contient le Dockerfile, le manifeste de l’application et le code. Pour un Home Assistant OS **de test**, placer ce dossier dans `local_apps/adria_core` via Samba, ou `/local_apps/adria_core` depuis Terminal & SSH sur l’instance de test. Dans Paramètres → Applications → Boutique, actualiser la liste, puis installer et démarrer ADRIA Core depuis les applications locales. Utiliser uniquement des options et données synthétiques dans ce premier pilote.

Le slot créé localement obtient son propre `/data`. Un slot voisin de la production démarre avec une mémoire distincte, même si son nom est « ADRIA Core ». La migration de la production doit utiliser le **même slot et le même identifiant du dépôt installé**. Utiliser la mise à jour en place avec le candidat revu et la restauration répétée. Éviter la désinstallation et les écritures directes dans les fichiers internes de Home Assistant.

Sources pour le fonctionnement d’Ingress et de l’API HA. [Application locale](https://contributors.home-assistant.io/apps/first-app/) · [Documentation Ingress](https://contributors.home-assistant.io/apps/guides/ingress/) · [API REST Home Assistant](https://contributors.home-assistant.io/core/internals/rest-api/)

## Options du pilote

Lancer avec les valeurs actuelles du slot pilote. Activer ensuite le panel et les options individuellement dans **Configuration** de l’application de test.

```yaml
omega_ingress_prive: true
omega_anticipation: true
omega_apprentissage: true
omega_identites:
  - ha_user_id: IDENTIFIANT_HA_DU_COMPTE_PILOTE
    nom: Propriétaire fictif
    role: admin
    # Valeurs à renseigner uniquement si présentes et autorisées pour cette identité
    # entite_quart: input_select.quart_exemple
    # agenda_briefing: calendar.exemple
```

En production, conserver exactement les noms propriétaires déjà inscrits dans `omega_identites`. Les identifiants HA, les noms et les entités sensibles restent dans les options privées du foyer. Configurer un propriétaire distinct par identifiant. Le rôle `adulte` ouvre ses apprentissages et son briefing avec ses seules sources définies. Le rôle `admin` ajoute BRAIN, diagnostic, conseil et échéances communes. L’accès effectif dépend aussi des droits d’Ingress accordés par HA. Le panel est fermé aux identités non configurées, dont les enfants et voix non vérifiées.

Ouvrir **ADRIA Formulaires** dans Home Assistant et cliquer **Ouvrir ADRIA OMEGA**. Activer BRAIN dans le **pilote** si l’on souhaite tester la conversation. Vérifier l’état OFF de l’arrêt d’urgence, l’instance Ollama locale et l’interrupteur de secours Ollama. Employer une URL Ollama du réseau local. Le panel ne bascule pas sur un alias HA ou une IA cloud en cas de panne locale.

Le briefing lit le quart déjà calculé par HA et l’agenda autorisé sur deux dates locales. Il affiche la fenêtre de silence 22 h–7 h, sans envoyer de message. Le conseil est séparé. Pour l’essayer, configurer au moins un fournisseur existant parmi `gemini`, `gemini_lite`, `claude`, `openai`, `copilot`, puis des plafonds via `omega_conseil_plafond_jour_centimes` et `omega_conseil_plafond_mois_centimes` ainsi que l’estimation par appel via `omega_conseil_cout_appel_centimes`. Activer `omega_conseil` après validation des options. L’intégration OpenAI ou l’interface réellement compatible avec Copilot doit fournir une entité `ai_task` et ses propres identifiants. Un abonnement grand public ne suffit pas. Aucune entité de fournisseur n’est créée par ce lot.

## Ordre de validation

1. Vérifier l’empreinte des fichiers et valider le Dockerfile pour `linux/amd64`, avec la CI GitHub du commit retenu.
2. Sur un HA isolé, vérifier le démarrage, `sensor.adria_core` avec `0.25.1`, le panel Ingress et l’identité réelle du compte. Essayer un compte sans autorisation et le trajet non-Ingress.
3. Répéter une recherche lexicale et sémantique, un briefing, un apprentissage puis une confirmation, une requête locale et son repli après coupure d’Ollama. Effectuer un diagnostic sans action. Tester le conseil uniquement avec une question publique sans donnée privée.
4. Rejouer les services historiques, en particulier le registre Guardian, les automatisations existantes, tableaux de bord, assistants vocaux, TV, sources caméras et intégrations. Pour la sécurité et l’alarme, vérifier les états et les refus sans déclencher d’action réelle.
5. Avant une mise en service, obtenir une sauvegarde toute récente du slot et des mémoires, prouver une restauration isolée et comparer l’inventaire des 31 interrupteurs. Garder le lien et le moyen de réactiver le build 0.23.2.
6. Mettre à jour le slot existant, sortir des essais à la première anomalie de mémoire ou d’identité, puis consigner la version effective, l’heure, l’empreinte du paquet, le backup utilisé, les tests de bout en bout et les résultats. Les nouveaux parcours sont d’abord désactivés et se vérifient séparément.

## Archive Docker amd64

L’archive d’image est destinée à un moteur de conteneurs de test. Vérifier son SHA-256 dans les preuves du paquet source (non publiées dans le dépôt), puis l’importer :

```bash
docker load --input ADRIA_OMEGA_0251_AMD64_IMAGE.tar.gz
docker image inspect adria-core:0.25.1-candidate
```

Le manifeste Home Assistant, la clé de l’application et les volumes sont gérés par Supervisor à partir du paquet source ou d’une distribution préparée dans le dépôt. Pour reproduire la construction usuelle, exécuter `docker build --platform linux/amd64 -t adria-core:0.25.1-candidate ./adria_core` sur un hôte équipé de Docker. L’archive fournie réutilise le runtime Alpine de l’image 0.25.0 avec le contenu `/app` de 0.25.1. Le script de reconditionnement et les preuves font partie des preuves locales, non publiées dans le dépôt.
