# Mesures OMEGA 0.25.0

| Mesure | Résultat |
|---|---:|
| Branche GitHub 0.23.2, exécutée telle quelle | 662 tests réussis |
| Archive 0.24 renforcée, exécutée telle quelle | 697 tests réussis |
| Candidat sous Python 3.12.14 | 711 tests réussis, 84 % de couverture des lignes |
| Candidat sous Alpine 3.24.4 / Python 3.14.10 | 711 tests réussis, 84 % de couverture des lignes |
| SQLite, 10 000 souvenirs fictifs et 1 000 vecteurs | 10 592 256 octets pour la base primaire |
| Recherche SQLite à chaud, 100 requêtes | médiane 6,873 ms, p95 7,270 ms |
| Capture coordonnée hors ligne des bases fictives | 392,472 ms |
| Répétition de restauration en dossier neuf | 907,315 ms |
| Contrôle après restauration | 10 000 lignes et 1 000 vecteurs identiques, base OMEGA identique octet pour octet |

Les mesures SQLite et les tests ont été exécutés sur le banc Linux x86-64 AMD EPYC. La recherche mesurée est lexicale sur le jeu synthétique. Le délai Ollama, l’usage du processeur, la RAM et les accès HDD de la machine du foyer restent à mesurer. La suite Alpine a aussi révélé que le test historique d’échéance combinait la date locale d’Alpine et celle du foyer autour de minuit. Il utilise désormais une horloge fixe en Europe/Paris. Le parcours de briefing utilise explicitement le même fuseau.

Le test de dégradation du conseil retient l’avis d’un fournisseur disponible pendant qu’un autre dépasse le délai. Le résultat ne mesure aucune latence réseau fournisseur réelle. Les tests de conversation, d’agenda et de 3×8 simulent les réponses HA ou Ollama, et parcourent l’application HTTP du Core. La répétition de restauration se refait avec `python3 tools/measure_omega.py --rows 10000`.

## Mesurer le pilote sur le matériel cible avec Frigate

- Comparer trois plages d’activité similaires avec Frigate en charge normale. Mesurer par fenêtre le CPU, la mémoire et le nombre d’erreurs, avec les mêmes volumes de caméras.
- Mesurer séparément briefing sans IA, réponse BRAIN locale à froid/à chaud, recherche sans/avec bge-m3 et indexation de fond. Relever médiane et p95 sur un jeu de questions synthétiques datées.
- Comparer le lot bge-m3 historique (32 lignes) à 4 ou 8 via `sens_lot_indexation`. Un lot plus court limite le temps continu de blocage d’une recherche en attente et peut allonger la durée totale de l’indexation. Relever les erreurs, le débit réel et la latence pendant un lot avant de choisir.
- Mesurer le temps de sauvegarde et l’espace disponible uniquement sur un jeu isolé représentatif avant d’activer la cadence réelle. Tester un échec en manque d’espace et la relance de la capture secondaire.
