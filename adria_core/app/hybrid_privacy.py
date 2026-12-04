"""Conservative routing for explicitly private conversational context."""


def local_required(data: dict, observations: list[dict]) -> bool:
    # An event may restrict routing, never waive an existing restriction.
    if data.get('local_uniquement') is True or data.get('confidentiel') is True:
        return True
    for row in observations:
        source = str(row.get('source') or '').casefold()
        # 0.27.0 : `obsidian` = consignes écrites par le propriétaire dans son coffre (local uniquement)
        if source in {'apprentissage_confirme', 'briefing_proactif', 'adria_memoire_perso', 'archive/memoire_perso',
                      'obsidian'}:
            return True
    return False
