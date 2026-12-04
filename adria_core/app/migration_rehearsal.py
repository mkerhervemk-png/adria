"""Offline recovery rehearsal; no live activation or data deletion."""
from pathlib import Path
from memory_bundle import restore_offline
from resilience_gate import check_complete, coverage
from memory_continuity import compare
from secondary_restore import digest


def rehearse(bundle, destination, trusted_digest, *, require_media=False, require_archive=False):
    source = Path(bundle)
    manifest = check_complete(source, trusted_digest, require_media=require_media,
                              require_archive=require_archive)
    restored = restore_offline(source, destination, trusted_digest)
    primary = compare(source / 'memory.db', restored / 'memory.db')
    secondary = {}
    for path in (source / 'secondary').glob('*.db'):
        secondary[path.name] = digest(path) == digest(restored / 'secondary' / path.name)
    if not primary['preserved'] or not all(secondary.values()):
        raise ValueError('recovery rehearsal failed')
    return {'preserved': True, 'primary': primary, 'secondary': secondary,
            'live_activation': False, **coverage(manifest)}
