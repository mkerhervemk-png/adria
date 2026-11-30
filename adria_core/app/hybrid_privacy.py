"""Conservative routing for explicitly private conversational context."""


def local_required(data: dict, observations: list[dict]) -> bool:
    # An event may restrict routing, never waive an existing restriction.
    if data.get('local_uniquement') is True or data.get('confidentiel') is True:
        return True
    for row in observations:
        source = str(row.get('source') or '').casefold()
        if source in {'apprentissage_confirme', 'briefing_proactif', 'adria_memoire_perso', 'archive/memoire_perso'}:
            return True
    return False
