# Raccordement Home Assistant — ADRIA Core 0.26.0

Ce guide est générique : aucun nom, aucun appareil réel. Les identifiants entre chevrons sont à remplacer.
Rien ici ne s'installe tout seul : chaque élément se crée dans Home Assistant avec l'accord du propriétaire.

## 1. Inventaire « usage → point d'entrée → tests » (relevé du 2 décembre 2026, lecture seule)

Relevé sur la maison en 0.23.2 : 298 automatisations, 138 scripts, 35 scènes. 13 automatisations et 5 scripts
utilisent le Core. Le détail nominatif reste hors du dépôt.

| Événement / capteur du Core | Utilisé par la maison | Traitement dans le Core | Tests |
|---|---|---|---|
| `adria_core_recherche` | 1 script de recherche en mémoire longue | `Core.chercher_tout` | `test_store.py`, `test_s1_pr1_e1_bus1.py`, `test_securite_v0212.py` |
| `adria_core_ia` | 2 scripts (routeur IA, interaction directe), 1 alerte | `routeur.py` | `test_routeur.py`, `test_v0221.py`, `test_v0224.py` |
| `adria_core_souvenir` | 1 script (interaction directe) | `passe.py` | `test_passe.py` |
| `adria_core_famille` | 3 automatisations (emplois du temps du matin) | `famille.py` | `test_famille.py`, `test_famille_f1.py` |
| `adria_core_purge` | 2 automatisations, 1 script d'archivage | `purge.py` | `test_purge.py`, `test_purge_garde.py`, `test_purge_dates.py` |
| `adria_core_consolider` | 1 automatisation (2e essai de 02 h 45) | `consolidation.py` | `test_consolidation.py` |
| `adria_core_bilan` | 2 automatisations du dimanche | `bilan.py` | `test_lots_g1_b1_m1_n1.py`, `test_monde_notifs.py` |
| `sensor.adria_core` (attributs) | 6 automatisations, 3 scripts (`derniere_consolidation`, santé) | `Core.publier_etat` | `test_omega_ingress.py` (`etat_carnet`) |
| `adria_core_brain` | **aucun déclencheur dans la maison** | `brain.py` | `test_ascension.py`, `test_banc_o2_o5_r2.py`, `test_voice_ingress.py` |
| `adria_core_action` (nouveau) | aucun (à créer, section 3) | `action_gateway.py` | `test_action_gateway.py`, `test_omega_ingress.py` |

Avant la 0.26.0, j'ai vérifié qu'aucune automatisation, aucun script ni tableau de bord enregistré ne lisait
`sensor.adria_core.dernier_carnet`. Les tableaux de bord en YAML n'ont pas pu être vérifiés.

## 2. Voix vers BRAIN (option `omega_voix`)

BRAIN n'est appelé par aucune automatisation. Le script suivant relie une question vocale à BRAIN. Une voix
reste « inconnue » : pas de mémoire personnelle, et la demande est ignorée pendant les heures de silence.

```yaml
# script.adria_brain_voix — à créer seulement avec l'accord du propriétaire
alias: ADRIA — Question vocale à BRAIN (voix inconnue)
mode: queued
fields:
  question: {description: Question transcrite}
  appareil: {description: "media_player.<echo> ou assist_satellite.<satellite> déclaré dans omega_voix_appareils"}
sequence:
  - event: adria_core_brain
    event_data:
      question: "{{ question }}"
      voix: "true"
      appareil: "{{ appareil }}"
      req_id: "{{ context.id }}"
  - wait_for_trigger:
      - trigger: event
        event_type: adria_core_brain_resultat
        event_data: {req_id: "{{ context.id }}"}
    timeout: "00:00:20"
  - if: "{{ wait.trigger is not none and wait.trigger.event.data.ok }}"
    then:
      - action: notify.alexa_media
        data:
          target: "{{ appareil }}"
          message: "{{ wait.trigger.event.data.texte }}"
          data: {type: tts}
```

Options de l'appli : `omega_voix: true`, `omega_voix_appareils: [media_player.<echo_essai>]`. Commencer par
un seul Echo.

## 3. Actions validées (option `omega_actions`)

Options de l'appli : `omega_actions: true`, `omega_actions_entites: [light.<lampe_essai>]`. Option facultative :
`omega_actions_notifier: notify.mobile_app_<telephone_admin>`. Ne jamais y mettre le téléphone d'une personne
qui ne doit pas recevoir de notifications d'ADRIA.

Trois façons d'utiliser la passerelle :

1. **Panel OMEGA** (Ingress) : section « Actions validées ». L'adulte peut proposer et lister. L'admin peut
   accorder, refuser et faire un retour arrière.
2. **Notification à boutons** : sur l'appareil configuré, « Accorder » ou « Refuser ». Le clic n'est valable
   que depuis le compte HA de l'administrateur.
3. **Événement** depuis un script lancé par la personne elle-même. HA y pose son `context.user_id`.

```yaml
# Proposer (depuis un compte adulte ou admin)
- event: adria_core_action
  event_data: {operation: proposer, domaine: light, service: turn_on, entite: light.<lampe_essai>}
# Accorder (compte admin, id et empreinte reçus dans adria_core_action_resultat)
- event: adria_core_action
  event_data: {operation: approuver, id: "<id>", empreinte: "<empreinte>"}
# Retour arrière (compte admin, dans l'heure)
- event: adria_core_action
  event_data: {operation: annuler, id: "<id>"}
```

Un script lancé par une automatisation (sans utilisateur) n'a pas de `user_id` : la passerelle le refuse.
C'est voulu, car une automatisation ne peut pas donner un accord humain.

## 4. Recette sur un Supervisor distinct (ordre conseillé)

1. Restaurer une copie de la maison et relever `sensor.adria_core` (lignes, version), puis le journal du Guardian.
2. Installer 0.26.0 sans aucune nouvelle option et vérifier que rien ne change (hormis le carnet masqué).
3. Banc d'évaluation (`adria_core_banc`) : O2, O5 et R2 doivent passer, ainsi que tous les scénarios P.
4. `omega_actions` avec une lampe : proposer (adulte), accorder (admin), annuler. Vérifier ensuite qu'un
   compte enfant, un second accord et un accord expiré sont refusés.
5. `omega_voix` avec un Echo : question de jour, question entre 22 h et 7 h (ignorée), voix d'un enfant
   (réponse générale sans mémoire personnelle).
6. Mesures Ollama avec Frigate actif, à froid et à chaud (`tools/measure_omega.py`).
7. Retour arrière en 0.23.2 et comparaison des volumes.
