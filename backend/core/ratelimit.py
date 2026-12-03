import time

from django.core.cache import cache


def client_key(request):
    if request.user.is_authenticated:
        return f"u{request.user.pk}"
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return "ip" + (forwarded.split(",")[0].strip() or request.META.get("REMOTE_ADDR", ""))


def is_limited(request, scope, per_minute):
    """Fixed-window limiter. The default cache is per process; use Redis to share it."""
    key = f"rl:{scope}:{client_key(request)}:{int(time.time() // 60)}"
    cache.add(key, 0, timeout=90)
    try:
        return cache.incr(key) > per_minute
    except ValueError:
        return False
