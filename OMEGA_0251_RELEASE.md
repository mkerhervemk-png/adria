# ADRIA OMEGA 0.25.1

**Décision au 2 décembre 2026 : GO pour un pilote isolé. Mise en service en attente de la validation dans Supervisor et d’une restauration répétée sur une copie de la maison.**

## Contenu de la livraison

| Chantier | Résultat |
|---|---|
| Mémoire et retour arrière | Capture coordonnée hors ligne de la base historique, de la base OMEGA et des quatre répertoires ADRIA autorisés de `/media`. Le manifeste couvre les fichiers et les répertoires vides. Les vidéos Frigate restent hors périmètre. |
| Base OMEGA absente | La capture peut enregistrer l’absence constatée de la base. Elle refuse la déclaration si le fichier existe ou si un journal SQLite se trouve sans sa base. |
| Briefing privé 3×8 | Les événements qui débordent sur la journée apparaissent, y compris les postes de nuit. Les événements de l’heure répétée sont triés selon leur instant réel. Le quart reste visible pendant une panne de l’agenda. |
| Compatibilité | Le CLI lit les paquets historiques. La nouvelle version reprend le même identifiant d’application. Le diff du candidat figure dans les preuves locales, non publiées dans le dépôt. |

Le point de départ est l’archive cumulative 0.25.0, SHA-256 `4de167b6c83bf48a3728604cb20b9d8fc50550d263001c6142c1b01991514560`. Le HEAD GitHub de `adria-core` était `6fca2c314407ae2b5c3ee94b514927d145bb231b` lors de la reprise. La copie de travail précédente de 0.25.1 était indisponible. Les corrections connues ont été reproduites à partir de la dernière archive vérifiée.

## Vérifications

- **Python 3.12** : 711 tests passés sur le point de départ et 722 sur le candidat. Analyse statique et cohérence de la version et du schéma vérifiées.
- **Image amd64** : configuration, couches compressées, empreintes des couches décompressées et contenu `/app` vérifiés. Les 722 tests passent sous Alpine 3.24 et Python 3.14 avec le code extrait de l’image. Le démarrage en chroot face à Home Assistant simulé a publié 0.25.1 et le panel privé a refusé la connexion directe.
- **Restauration synthétique** : 10 000 lignes, 1 000 vecteurs, copie de la base OMEGA identique au niveau de l’empreinte et quatre fichiers sous les dossiers ADRIA. Les journaux et mesures figurent dans les preuves locales, non publiées dans le dépôt.

L’image a été reconditionnée à partir des couches Alpine et des dépendances de l’image 0.25.0 vérifiée, en remplaçant son répertoire `/app`. Le script de reconditionnement est inclus. L’import avec Docker, la construction Dockerfile et le proxy Ingress du véritable Supervisor restent à exercer.

## Production, lecture seule

La production a été consultée en lecture seule le 2 décembre 2026 : version **0.23.2**, aucune bascule vers le candidat. Les inventaires des sauvegardes existantes ne permettent pas de conclure sur la couverture de `/media`. Aucune sauvegarde de la maison ni donnée familiale n’a été copiée pour ces essais. Le détail des relevés reste hors du dépôt.

## Clôture de la validation

1. Démarrer le candidat dans un Supervisor distinct et exercer Ingress avec les comptes de test autorisés et refusés. Vérifier également Ollama, les usages historiques et les refus Guardian.
2. Répéter la restauration sur une copie de la maison arrêtée ou cohérente au même point de capture. Comparer les lignes, vecteurs, fichiers, ancres Guardian et écritures postérieures à la sauvegarde. Identifier les dossiers ADRIA personnalisés et les protéger séparément.
3. Vérifier la réactivation de l’image 0.23.2 dans le même slot en conservant les volumes, et mesurer la latence du candidat sur le PC pendant l’activité de Frigate. Garder la décision de bascule liée à ces preuves et à l’autorisation couvrant la version.

[Guide d’installation](docs/omega/INSTALLATION.md) · [Guide de restauration](docs/omega/RESTAURATION.md) · [Journal des changements](docs/omega/CHANGELOG.md)
