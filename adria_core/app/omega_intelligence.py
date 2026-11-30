"""Bounded, read-only diagnostic integration. No HA calls or model calls."""
from datetime import datetime, timedelta
from self_healing import plan_repairs, CHECKS


def update_diagnostics(history, result, now):
    if result.get('essai') or not isinstance(result.get('points'), list):
        return history, []
    samples = {}
    for entry in [*(history if isinstance(history, list) else [])[-96:], result]:
        try:
            stamp = datetime.fromisoformat(entry['quand'])
            if stamp.utcoffset() is None or not now-timedelta(hours=48) <= stamp <= now:
                continue
            points = entry['points']
            if not isinstance(points, list):
                continue
            clean = [{'cle': p['cle'], 'niveau': p['niveau']} for p in points
                     if isinstance(p, dict) and isinstance(p.get('cle'), str)
                     and p['cle'] in CHECKS and p.get('niveau') in ('surveiller','probleme')]
            samples[stamp] = clean
        except (TypeError, ValueError, KeyError):
            continue
    ordered = sorted(samples.items())[-96:]
    return ([{'quand': stamp.isoformat(), 'points': points} for stamp, points in ordered],
            plan_repairs(ordered, now))
