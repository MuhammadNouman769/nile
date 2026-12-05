import json

from django.conf import settings
from django.templatetags.static import static
from django.utils.safestring import mark_safe

from apps.orders.cart import Cart
from .models import SiteSettings


def json_ld(data):
    """Safe to place inside a <script> tag."""
    text = json.dumps(data, ensure_ascii=False)
    return mark_safe(text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))


def site(request):
    s = SiteSettings.load()
    logo = s.logo.url if s.logo else static("images/brand/nile-logo.png")
    org = {"@context": "https://schema.org", "@type": "LocalBusiness", "name": s.company_name,
           "url": settings.SITE_URL + "/", "logo": settings.SITE_URL + logo, "image": settings.SITE_URL + logo,
           "description": s.meta_description, "sameAs": [u for _, u in s.social_links]}
    if s.phone and not s.phone.startswith("["):
        org["telephone"] = s.phone
    if s.address and not s.address.startswith("["):
        org["address"] = {"@type": "PostalAddress", "streetAddress": s.address, "addressLocality": s.city, "addressCountry": "PK"}
    return {"site": s, "logo_url": logo, "cart_count": Cart(request).count, "site_url": settings.SITE_URL,
            "canonical": settings.SITE_URL + request.path, "org_json": json_ld(org)}
