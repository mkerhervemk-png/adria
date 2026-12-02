# ADRIA OMEGA 0.26.0 — candidat

**Décision au 2 décembre 2026 : candidat de test. Aucune installation sur la maison.** Toutes les nouveautés
sont éteintes par défaut. Le comportement d'une 0.25.1 installée sans nouvelle option reste inchangé, à une
exception près : le texte du carnet a quitté `sensor.adria_core`.

Départ : branche `jarvis-apk`, commit `150a137` (PR #19, Core 0.25.1). Production lue le 2 décembre 2026 en
lecture seule : Core **0.23.2**, `sensor.adria_core` à `ok`, 35 223 lignes, `sensor.adria_core_omega` à
`eteint`. Inventaire HA du jour : 298 automatisations (249 actives), 138 scripts, 35 scènes, 178
`input_boolean`.

## Ce que comble cette version (bilan « reprise depuis le début »)

| Étape | Manque relevé | Fait en 0.26.0 | Reste |
|---|---|---|---|
| 5. Autonomie | Passerelle d'action validée absente du Core | `action_gateway.py`. Une personne vérifiée propose, un admin vérifié accorde avec l'empreinte de l'action. L'accord est à usage unique, expire après 5 min. Guardian avant et pendant l'exécution, résultat vérifié, retour arrière unique pendant 1 h, suspension après 2 incidents en 7 jours, journal en ajout seul et journal chaîné du Guardian. | Pilote réel : choisir une lampe non sensible, renseigner `omega_actions_entites` et exercer la chaîne sous un vrai Supervisor. |
| 6. Voix | Adaptateur d'identité vocale non raccordé | `voice_ingress.py`. Enveloppe HA de confiance, appareils autorisés, anti-rejeu, heures de silence. Une voix reste toujours « inconnue ». | Parcours Echo / Assist par pièce sur le matériel, avec les automatisations Alexa existantes. |
| 4. Mémoire / vie privée | `dernier_carnet` publié en clair | Seul l'état est publié. Le contenu se lit dans le panel OMEGA admin. | Audit des invites HA des autres services historiques. |
| 3. Cerveau | Banc historique : O2, O5, R2 en échec (25/11, 0.22.0, « aucun outil ») | Cause relevée dans l'historique HA. O2 et R2 sont couverts depuis 0.22.4 (état du Core lu d'office). O5 reçoit une lecture d'office de la vue du foyer, réservée par le Guardian aux adultes. Rejeu au pire cas (modèle sans outil) : 3/3, scénarios P 5/5. | Banc réel sur la maison (moteurs réels). |
| 1. Inventaire | Lien usage → point d'entrée → test incomplet | `docs/raccordement_ha_026.md` : 13 automatisations et 5 scripts reliés à leur événement, leur module et leurs tests. Aucun déclencheur de `adria_core_brain` n'existe dans la maison. | Reste des usages historiques (Alexa, tableaux de bord) à relier. |
| 5. Accord | Accord seulement par événement | Panel OMEGA « Actions validées » et notification à boutons pour l'admin (`omega_actions_notifier`). Le clic n'est valable que depuis le compte admin. | Script vocal et script d'action à créer dans HA avec accord (modèles dans le guide). |
| 4. Droits par rôle | Scénarios enfant / adulte / admin / voix inconnue | Tests de la passerelle et de la voix pour chaque rôle, avec contenu falsifié (`qui`, `user_id`, `profil`). | Même parcours sur des comptes HA de test. |

## Vérifications réellement exécutées

- `cd adria_core && python -m pytest -q` : **726 réussis** avant modification, **762 réussis** après
  (Python 3.13, hôte). Nouveaux fichiers : `tests/test_action_gateway.py` (21), `tests/test_voice_ingress.py`
  (9), `tests/test_banc_o2_o5_r2.py` (3), plus un test d'intégration du Core dans `tests/test_omega_operability.py` et deux tests du panel dans
  `tests/test_omega_ingress.py`. Le seul test modifié fixe la version attendue (0.25.1 → 0.26.0).
- Analyse statique de la CI (`ruff --select E9,F63,F7,F82`) et contrôle de cohérence version / README /
  schéma : OK. Toute liste du schéma a une valeur par défaut.
- Les deux nouveaux fichiers de tests rejoignent l'étape de sécurité bloquante de la CI.
- Non exécutés : image Docker (registre bloqué depuis l'environnement de développement), CI GitHub,
  Supervisor réel, matériel du foyer.

## Activation, migration, retour arrière

- Migration : aucune. Les tables `action_proposition` et `action_journal` ne sont créées dans
  `/data/adria_omega.db` qu'à l'activation de `omega_actions`.
- Activation proposée, une étape à la fois : (1) `omega_actions: true` avec **une seule** lampe non
  sensible ; (2) proposer depuis un compte adulte, accorder depuis le compte admin, annuler ; (3) vérifier
  `sensor.adria_core_omega.actions` et le journal du Guardian ; (4) plus tard, `omega_voix` avec un seul
  Echo.
- Retour arrière : réinstaller 0.25.1 ou 0.23.2. Les tables ajoutées sont ignorées par ces versions et
  aucune ligne existante n'est modifiée. La seule différence visible est que le texte du carnet réapparaît
  dans `sensor.adria_core`.

## Limites connues

- La passerelle ne couvre que `turn_on` / `turn_off` sans paramètre. Les scènes, scripts, volumes et
  thermostats restent hors périmètre tant que leur retour arrière n'est pas défini.
- Pendant les heures de silence, une demande vocale est ignorée, y compris une question anodine. C'est la
  politique de `VoiceGateway`. À revoir avec Mael si un usage nocturne est souhaité.
- Une automatisation sans utilisateur ne peut pas accorder (pas de `user_id`), ce qui est voulu.
- O6 (« Les lumières du salon sont-elles allumées ? ») dépend encore du modèle : aucune lecture d'office
  n'est faite, parce qu'il faudrait deviner l'entité. Ce scénario passait en production le 25/11.
