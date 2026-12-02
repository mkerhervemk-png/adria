# ADRIA ASCENSION OMEGA 0.25.0 Intelligence

**Candidat de préproduction.** La production observée est ADRIA Core 0.23.2. L’archive cumulative contient le dépôt complet et l’application Home Assistant à construire. Les preuves locales ne sont pas publiées dans le dépôt. La version effective du candidat est déclarée dans `adria_core/config.yaml` et dans le Core.

| Document | Contenu |
|---|---|
| [Audit et périmètre](docs/omega/AUDIT.md) | Sources, inventaire et chantiers restant ouverts |
| [Installation](docs/omega/INSTALLATION.md) | Banc HA séparé, configuration, critères de mise en service |
| [Restauration](docs/omega/RESTAURATION.md) | Copie vérifiée, répétition et marche arrière |
| [Performances](docs/omega/PERFORMANCES.md) | Mesures reproductibles et limites |
| [Passation](docs/omega/PASSATION_AGENTS.md) | Continuité du développement et contrat agents |
| [Modifications](docs/omega/CHANGELOG.md) | Détail des changements cumulés |
| [Contrat OpenAPI](docs/omega/agents.openapi.yaml) | API locale des agents |

Le parcours de démarrage du pilote reste opt-in. Installer une application locale sous un autre identifiant crée un espace de données distinct. Garder la version 0.23.2 de production en place tant que les contrôles d’installation et de restauration ne sont pas terminés.
