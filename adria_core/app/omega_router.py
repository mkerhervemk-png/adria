"""Isolated deadline and telemetry helpers; no HA connection."""
import asyncio
import math
import time

class Deadline:
    def __init__(self, seconds, clock=time.monotonic):
        if not math.isfinite(seconds) or seconds <= 0:
            raise ValueError('invalid budget')
        self.clock = clock
        self.end = clock() + seconds

    def remaining(self):
        return max(0.0, self.end - self.clock())

    async def call(self, factory, limit):
        timeout = min(limit, self.remaining())
        if timeout <= 0:
            raise asyncio.TimeoutError
        return await asyncio.wait_for(factory(), timeout)

async def telemetry(factory, deadline, limit=0.5):
    """Only for observational writes, never authorization or quota accounting."""
    try:
        await deadline.call(factory, limit)
        return True
    except Exception:
        return False

def quota_allows(raw, maximum=100):
    """Fail closed on missing or invalid quota state."""
    try:
        value = float(raw)
        return math.isfinite(value) and value.is_integer() and 0 <= value < maximum
    except (TypeError, ValueError, OverflowError):
        return False
