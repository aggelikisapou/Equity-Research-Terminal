"""
A minimal in-process TTL cache, used in place of Streamlit's @st.cache_data now that there is
no Streamlit runtime. Keyed on the function's arguments (must be hashable - pass tuples, not lists).

For a multi-worker/production deployment, swap this for Redis (the function signatures below
are intentionally simple so that swap is a one-file change).
"""
import time
from functools import wraps
from threading import Lock


def ttl_cache(ttl_seconds: int):
    """Besides caching, this exposes `wrapper.cached_at(*args, **kwargs)`, returning the unix
    timestamp the current cache entry for those args was populated (or None if there's no live
    entry). This exists because /api/company and /api/chart (etc.) each hit a SEPARATE ttl_cache
    instance with the same nominal TTL but independently-timed expiry - so a period-return
    calculated from "current price" (one cache) against "the first bar of the chart" (a different
    cache) can silently combine two snapshots of the world that were never simultaneous, by up to
    ~2x the TTL window. Routes use cached_at() to attach an `asOf` timestamp to their response so
    that divergence is visible to the caller instead of assumed away."""
    def decorator(func):
        store: dict = {}
        lock = Lock()

        def _key(args, kwargs):
            return (args, tuple(sorted(kwargs.items())))

        @wraps(func)
        def wrapper(*args, **kwargs):
            key = _key(args, kwargs)
            now = time.time()
            with lock:
                hit = store.get(key)
                if hit is not None and now - hit[0] < ttl_seconds:
                    return hit[1]
            value = func(*args, **kwargs)
            with lock:
                store[key] = (now, value)
            return value

        def cached_at(*args, **kwargs) -> float | None:
            with lock:
                hit = store.get(_key(args, kwargs))
            return hit[0] if hit is not None else None

        wrapper.cached_at = cached_at
        return wrapper
    return decorator
