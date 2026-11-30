"""Read-only maintenance advice. No service calls or automatic repairs."""
from datetime import datetime, timedelta

CHECKS = {
    'automatisations_ko': 'Inspecter les erreurs de chargement et les services manquants.',
    'indisponibles': 'Comparer les integrations indisponibles et la connectivite.',
    'cameras': 'Consulter les journaux Frigate et la disponibilite des cameras.',
    'reseau': 'Verifier les mesures reseau et les journaux du superviseur.',
    'core_purge': 'Verifier les journaux de purge et la sauvegarde SQLite.',
    'core_consolidation': 'Examiner les erreurs de consolidation.',
    'core_ia': 'Verifier les erreurs et latences du routeur IA.',
    'sante_ia': 'Examiner les mesures de disponibilite des fournisseurs IA.',
    'piles': 'Verifier les niveaux de batterie.',
    'mises_a_jour': 'Examiner les notes de version et la compatibilite.',
    'telephones': 'Verifier la connectivite des appareils.',
}


def plan_repairs(samples, now):
    """Samples: (aware datetime, list of maintenance points), oldest or newest first.

    Only fresh, distinct snapshots count. Absence from a snapshot is not proof
    of recovery; no action or permission is produced by this function.
    """
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError('aware timestamp required')
    valid = {}
    for stamp, points in samples:
        if not isinstance(stamp, datetime) or stamp.utcoffset() is None:
            continue
        if not now - timedelta(hours=48) <= stamp <= now:
            continue
        if not isinstance(points, list):
            continue
        keys = {p['cle'] for p in points if isinstance(p, dict)
                and isinstance(p.get('cle'), str) and p['cle'] in CHECKS
                and p.get('niveau') in ('surveiller', 'probleme')}
        valid[stamp] = valid.get(stamp, keys) & keys
    if not valid:
        return []
    latest = max(valid)
    if now - latest > timedelta(hours=26):
        return []
    result = []
    for key in sorted(valid[latest]):
        streak = []
        for stamp in sorted(valid, reverse=True):
            if key not in valid[stamp]:
                break
            streak.append(stamp)
        persistent = len(streak) >= 2 and latest - streak[-1] >= timedelta(minutes=15)
        result.append({'cle': key, 'etat': 'persistant' if persistent else 'a_verifier',
                       'diagnostic': CHECKS[key], 'execution': False,
                       'autorisation_requise': True})
    return result
