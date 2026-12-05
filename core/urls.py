from django.contrib import admin
from django.urls import include, path, re_path
from django.views.generic import RedirectView

from apps.pages import seo

admin.site.site_header = "Nile Beverages & Foods"

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("robots.txt", seo.robots_txt),
    path("sitemap.xml", seo.sitemap_xml),
    path("site.webmanifest", seo.manifest),
    path("healthz", seo.health),
    path("favicon.ico", RedirectView.as_view(url="/static/images/brand/favicon.ico")),
    path("", include("apps.pages.urls")),
    path("water/", include("apps.water.urls")),
    path("honey/", include("apps.honey.urls")),
    path("products/", include("apps.catalog.urls")),
    path("shop/", include("apps.orders.urls")),
    path("newsletter/", include("apps.subscribers.urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("dashboard/", include("apps.dashboard.urls")),
    re_path(r"^media/(?P<path>.+)$", seo.media),
]
