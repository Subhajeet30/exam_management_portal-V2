import json
import logging
from functools import wraps
import redis
from backend.config import REDIS_URL

log = logging.getLogger(__name__)
_client = redis.Redis.from_url(REDIS_URL, decode_responses=True, socket_connect_timeout=1)
_local = {}

def get_cache(key):
    try:
        value = _client.get(key)
        return json.loads(value) if value else None
    except redis.RedisError:
        return _local.get(key)

def set_cache(key, value, ttl=120):
    try:
        _client.setex(key, ttl, json.dumps(value, default=str))
    except redis.RedisError:
        _local[key] = value

def delete_pattern(pattern):
    try:
        keys = list(_client.scan_iter(match=pattern))
        if keys: _client.delete(*keys)
    except redis.RedisError:
        _local.clear()

def cached(key_builder, ttl=120):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            key = key_builder(*args, **kwargs)
            value = get_cache(key)
            if value is not None: return value
            value = fn(*args, **kwargs)
            set_cache(key, value, ttl)
            return value
        return wrapper
    return decorator
