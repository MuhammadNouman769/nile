"""robots.txt, sitemap, web manifest, health check and safe public media."""
import json

from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.http import Http404, HttpResponse, JsonResponse
from django.templatetags.static import static
from django.urls import reverse
from django.views.static import serve

from apps.catalog.models import Product
from .models import PolicyPage, SiteSettings

# Only these upload folders are public. Receipts and lab files are never served.
PUBLIC_MEDIA = ("products/", "banners/", "branding/")


class StaticPages(Sitemap):
    changefreq = "weekly"

    def items(self):
        return ["pages:home", "water:store", "water:plant", "honey:store", "honey:story", "pages:deals",
                "pages:reviews", "pages:about", "pages:contact", "pages:help"]

    def location(self, name):
        return reverse(name)


class Products(Sitemap):
    changefreq = "daily"
    priority = 0.8

    def items(self):
        return Product.objects.filter(is_active=True)


class Policies(Sitemap):
    def items(self):
        return PolicyPage.objects.order_by("slug")

    def location(self, page):
        return reverse("pages:policy", args=[page.slug])

    def lastmod(self, page):
        return page.updated_at


SITEMAPS = {"pages": StaticPages, "products": Products, "policies": Policies}


def sitemap_xml(request):
    """Built from SITE_URL, so no Sites framework or proxy header is needed."""
    from xml.sax.saxutils import escape
    rows = []
    for section in SITEMAPS.values():
        sitemap = section()
        for item in sitemap.items():
            rows.append(f"<url><loc>{escape(settings.SITE_URL + sitemap.location(item))}</loc></url>")
    return HttpResponse('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                        + "\n".join(rows) + "\n</urlset>\n", content_type="application/xml")


def robots_txt(request):
    lines = ["User-agent: *", "Disallow: /dashboard/", "Disallow: /django-admin/", "Disallow: /accounts/",
             "Disallow: /shop/", "Disallow: /newsletter/", "", f"Sitemap: {settings.SITE_URL}/sitemap.xml", ""]
    return HttpResponse("\n".join(lines), content_type="text/plain")


def manifest(request):
    site = SiteSettings.load()
    return HttpResponse(json.dumps({
        "name": site.company_name, "short_name": "Nile", "start_url": "/", "display": "standalone",
        "background_color": "#ffffff", "theme_color": "#07446b",
        "icons": [{"src": static(f"images/brand/icon-{n}.png"), "sizes": f"{n}x{n}", "type": "image/png"} for n in (192, 512)],
    }), content_type="application/manifest+json")


def health(request):
    SiteSettings.load()
    return JsonResponse({"ok": True})


def media(request, path):
    import posixpath
    clean = posixpath.normpath(path).lstrip("/")
    if not clean.startswith(PUBLIC_MEDIA) and not (request.user.is_authenticated and request.user.is_staff and settings.DEBUG):
        raise Http404
    response = serve(request, clean, document_root=settings.MEDIA_ROOT)
    response["Cache-Control"] = "public, max-age=86400"
    return response
