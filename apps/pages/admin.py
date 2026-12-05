from django.contrib import admin
from .models import SiteSettings, FAQ, PolicyPage, ContactMessage

admin.site.register([SiteSettings, FAQ, PolicyPage, ContactMessage])
