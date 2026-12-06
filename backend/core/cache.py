import hashlib
from urllib.parse import urlencode

from django.core.cache import cache

TIMESHEET_CACHE_NAMESPACE = "timesheet"


def user_cache_key(user_id, namespace, value="list"):
    return f"time-tracker:user:{user_id}:{namespace}:{value}"


def user_cache_version_key(user_id, namespace):
    return user_cache_key(user_id, namespace, "version")


def get_user_cache_version(user_id, namespace):
    return cache.get(user_cache_version_key(user_id, namespace), 1)


def bump_user_cache_version(user_id, namespace):
    """Invalidate every cached response of a user's namespace.

    ``add`` + ``incr`` is atomic on Redis, so two concurrent writes can no
    longer overwrite each other's version bump.
    """
    version_key = user_cache_version_key(user_id, namespace)
    cache.add(version_key, 1, timeout=None)
    return cache.incr(version_key)


def request_cache_key(user_id, namespace, query_params):
    pairs = []
    for key in sorted(query_params.keys()):
        for value in sorted(query_params.getlist(key)):
            pairs.append((key, value))
    
    suffix = hashlib.sha256(urlencode(pairs).encode()).hexdigest()[:32] if pairs else "list"
    version = get_user_cache_version(user_id, namespace)
    return user_cache_key(user_id, namespace, f"v{version}:{suffix}")


def get_cached_response(key):
    return cache.get(key)


def set_cached_response(key, data, timeout=60):
    cache.set(key, data, timeout=timeout)
    return data
