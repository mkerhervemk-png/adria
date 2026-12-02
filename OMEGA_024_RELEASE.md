# ADRIA OMEGA 0.24.0 - candidat de preproduction
Base fournie : 0.23.2, commit 6fca2c314407ae2b5c3ee94b514927d145bb231b.
Fusion additive RC01-RC10 : sept modules et cinq fichiers de tests. Aucun fichier historique remplace par le correctif.
Les modules sont utilisables hors production via resilience_cli.py (capture, verify, rehearse). La capture exige l'arret reel de tous les ecrivains, que le CLI ne peut pas verifier. Ne jamais utiliser une ancienne copie primaire pour une capture coordonnee. Conserver les empreintes dans un emplacement de confiance separe. Les documents et ancres restent couverts par BackupManager historique.
Ne pas publier ce ZIP sans revue de confidentialite : il conserve les sources et configurations fournies. Ne jamais supprimer ou anonymiser la memoire active, ni desinstaller le module.
Version de production conservee a 0.23.2 volontairement : pas de mise a jour automatique. Avant publication 0.24.0 : integrer le verrouillage reel de tous les ecrivains, verifier sauvegarde HA et restauration isolee, construire Docker amd64, executer CI, puis mettre a jour en place. Tester les fonctions historiques, les identites, les fournisseurs IA et les performances. Aucun nouveau fournisseur configure ni activation automatique.

## Integration runtime suivante
690 tests locaux réussis. BackupRuntime capture désormais aussi adria_omega.db si la sauvegarde existante est activée et la base existe. Capture SQLite indépendante, non atomique entre bases. Aucun effacement ni restauration automatique. Empreinte locale non authentifiée. Version interne 0.23.2 conservée; Docker et validation réelle restent nécessaires.

## Runtime - reprise apres interruption
691 tests locaux reussis. Si la capture secondaire echoue apres la primaire, le prochain tick peut reprendre la secondaire sans dupliquer la primaire recente. Le resultat signale explicitement la nouvelle empreinte secondaire et le mode independent, meme si la primaire est deja presente. Aucun engagement de coherence atomique, aucune restauration live. Le tick reste quotidien; pas de nouvelle cadence automatique. Version interne 0.23.2 conservee.

## Runtime - apprentissage requis
693 tests locaux reussis. Si omega_apprentissage est active, une base secondaire absente provoque une erreur journalisee et la sauvegarde primaire reste disponible. La reprise fonctionne lorsque la base redevient disponible. Aucun fichier de memoire vide cree par la sauvegarde. Capture toujours independante, pas de coherence atomique ni de deploiement. Version interne 0.23.2 conservee.

## Runtime capture status
Independent primary-only captures explicitly report secondary_status=not_captured_this_cycle; new secondary captures report captured. No cross-database atomicity claimed. 694 local tests passed.

## Runtime standalone - 696 tests
Primary SQLite backup explicitly closes connections and normalizes journal mode to DELETE. Media source comparison now includes any source manifest.json. Two regression tests. No live deployment, no cross-database atomicity. Docker unavailable. Internal version remains 0.23.2. Preserve all active data and options; archive is private.

## Runtime hardening
- Required secondary backup when learning OR council is enabled (shared database).
- Reject nonregular primary manifests and skip secondary manifest symlinks before hashing.
- 697 local tests passed. No Docker or live deployment. Independent snapshots remain independent; no claim of cross-database atomicity.
