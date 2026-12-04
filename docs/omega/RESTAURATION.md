# Continuité de mémoire et restauration

## Préparer le point de retour

1. Relever le numéro de version, l’identifiant de l’application, la référence d’image, les options privées, la taille et la présence des chemins réellement utilisés. Conserver les clés du backup séparément.
2. Sauvegarder le slot de l’application ADRIA avec son `/data` et vérifier ce que l’archive Supervisor contient. Vérifier le recorder et les autres éléments HA requis selon le périmètre de l’intervention.
3. Couvrir les archives `/media/adria_memoire`, `/media/adria_documents`, `/media/adria_formulaires` et `/media/adria_core_ancres`, ainsi que les chemins personnalisés constatés. Les vidéos Frigate ne font pas partie du paquet ADRIA.
4. Inventorier `adria_core.db` et `adria_omega.db`, y compris tout journal WAL actif. Utiliser les primitives SQLite de sauvegarde intégrées. Pour le jeu coordonné, tous les écrivains doivent être arrêtés avant la capture. Le flag CLI enregistre l’assertion de l’opérateur.
5. Conserver les empreintes des manifestes dans un emplacement de confiance externe aux copies. La capture par défaut activable dans le Core est indépendante entre bases, avec réserve d’espace et sans rotation destructrice. Un manifeste trouvé dans le dossier ne prouve pas à lui seul l’origine d’une sauvegarde.

## Répéter hors ligne

Sur une copie isolée avec tous les écrivains arrêtés, choisir de nouveaux chemins de sortie sous un répertoire protégé.

```bash
cd adria_core/app
python3 resilience_cli.py capture /copie/data/adria_core.db /copie/data /repetition/bundle \
  --writers-stopped --media /copie/media
python3 resilience_cli.py verify /repetition/bundle EMPREINTE_DE_CONFIANCE --require-media --require-archive
python3 resilience_cli.py rehearse /repetition/bundle EMPREINTE_DE_CONFIANCE /repetition/restaure \
  --require-media --require-archive
python3 memory_continuity.py /copie/data/adria_core.db /repetition/restaure/memory.db --table lignes --table vecteurs
```

La capture lit `options.json` dans la copie de `/data`. Utiliser `--options` si la copie des options se trouve ailleurs, ou `--archive-dossier` avec le chemin vérifié si elle est indisponible. Une capture avec `--media` exige une de ces sources de configuration.

Conserver l’empreinte émise par la capture dans un endroit distinct du paquet. Le manifeste contrôle les fichiers et sous-dossiers de la liste ADRIA, y compris les répertoires vides. `media_missing` énumère les dossiers absents et doit correspondre à l’inventaire réel. `--require-media` exige cet inventaire. `--require-archive` exige que le dossier configuré ait été capturé. Les anciens paquets restent lisibles, avec l’état d’archive `unverified`.

Si `archive_dossier` sort de la liste blanche, vérifier une sauvegarde séparée avant de déclarer le chemin exact avec `--uncovered-path`. Répéter alors le paquet avec `--require-media` et vérifier séparément la restauration du dossier personnalisé. Son état reste `uncovered` dans les résultats.

Quand le stockage historique ne possède pas encore de table `vecteurs`, comparer `lignes` et les tables réellement présentes. Vérifier les apprentissages et le budget si la base secondaire existe. Si la base n’a jamais été créée, constater son absence dans la copie et ajouter `--expect-no-omega-db` à la commande de capture avec `--media`. La vérification renvoie alors `omega_database: absent`. Un journal SQLite orphelin doit être résolu avant de retenir cette absence.

La répétition vérifie les empreintes des copies et les place dans `memory.db`, `secondary/` et `media/` sous le nouveau dossier. Les anciens paquets restent lisibles avec les commandes sans `--require-media`.

## Revenir en arrière

- Après un défaut fonctionnel, couper d’abord les options ajoutées s’il suffit de neutraliser le parcours. Garder la mémoire actuelle et capturer les écritures intervenues depuis la bascule.
- Si l’image est en cause et que la compatibilité des données est vérifiée hors ligne, réactiver l’image 0.23.2 dans le même slot en conservant les volumes actuels. Recontrôler l’intégrité, l’état des capteurs et les recherches.
- Si une restauration de données s’impose, conserver les volumes actuels dans une copie séparée, comparer les écritures postérieures à la sauvegarde, puis planifier une restauration partielle du slot après autorisation spécifique. Une restauration écrase les éléments sélectionnés et peut faire perdre les écritures postérieures à la capture. Réconcilier hors ligne les écritures de la famille avant de choisir la copie active.
- Vérifier les lignes et vecteurs historiques, l’apprentissage, documents/archives/ancres, les options, et les 31 interrupteurs avant clôture. Les outils de répétition travaillent sur de nouveaux chemins et ne réalisent aucune restauration live.
