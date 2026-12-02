"""F09: suggestions for an authenticated owner's on-demand briefing only.
No notification, HA service, or model call. Caller must authenticate owner and sources.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from notifs import calme, FUSEAU


@dataclass(frozen=True)
class Candidate:
    owner: str
    key: str
    text: str
    observed: datetime
    due: datetime
    expires: datetime


def _aware(value):
    return isinstance(value, datetime) and value.utcoffset() is not None


def briefing(owner, candidates, now, *, max_age=timedelta(hours=24), limit=3):
    """Return fresh, due, owner-scoped suggestions; never dispatch them."""
    if not isinstance(owner, str) or not owner.strip() or not _aware(now):
        raise ValueError('invalid owner or time')
    if not isinstance(max_age, timedelta) or max_age <= timedelta(0) or type(limit) is not int or not 0 <= limit <= 10:
        raise ValueError('invalid policy')
    eligible = []
    for c in candidates:
        if not isinstance(c, Candidate) or c.owner != owner:
            continue
        if not all(_aware(t) for t in (c.observed, c.due, c.expires)):
            continue
        if not (now - max_age <= c.observed <= now and c.due <= now < c.expires):
            continue
        if not isinstance(c.key, str) or not c.key.strip() or not isinstance(c.text, str) or not c.text.strip() or len(c.text) > 1000:
            continue
        eligible.append(c)
    unique = {}
    for c in sorted(eligible, key=lambda c: c.observed, reverse=True):
        unique.setdefault(c.key, c)
    selected = sorted(unique.values(), key=lambda c: (c.due, c.key))[:limit]
    return {'quiet_hours': calme(now.astimezone(FUSEAU)), 'dispatch': False,
            'suggestions': tuple(selected)}
