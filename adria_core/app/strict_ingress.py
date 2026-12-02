"""Fail-closed policy for unauthenticated Home Assistant event ingress."""


def prepare_event(data, *, strict=False):
    if not isinstance(data, dict):
        return None
    if strict is not True:
        return data
    # The event bus is not a private response channel. Even a claimed
    # non-voice request must not bypass the shared-channel restriction.
    return None
