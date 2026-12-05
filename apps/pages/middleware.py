"""Small per-address limit on public forms, to slow down spam."""
from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse

LIMITS = (("/shop/checkout/", 15), ("/newsletter/", 10), ("/contact/", 10), ("/water/", 10),
          ("/products/", 10), ("/accounts/login/", 10))
WINDOW = 600


class RateLimit:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == "POST" and settings.RATE_LIMIT:
            for prefix, limit in LIMITS:
                if request.path.startswith(prefix):
                    # Behind your own proxy, the last forwarded address is the one the proxy saw.
                    ip = request.META.get("REMOTE_ADDR", "")
                    if settings.BEHIND_PROXY:
                        ip = request.META.get("HTTP_X_FORWARDED_FOR", ip).split(",")[-1].strip()
                    key = f"rl:{prefix}:{ip}"
                    cache.add(key, 0, WINDOW)
                    if cache.incr(key) > limit:
                        return HttpResponse("Too many attempts. Please wait a few minutes.", status=429)
                    break
        return self.get_response(request)
