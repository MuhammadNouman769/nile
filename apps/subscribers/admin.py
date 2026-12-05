from django.contrib import admin
from .models import Subscriber, Campaign

admin.site.register([Subscriber, Campaign])
