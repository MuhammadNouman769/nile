from django.contrib import admin
from .models import City, Customer

admin.site.register([City, Customer])
