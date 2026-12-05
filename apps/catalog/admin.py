from django.contrib import admin
from .models import Product, ProductImage, Review

admin.site.register([Product, ProductImage, Review])

from .models import Bundle, ProductView, StockMovement

admin.site.register(Bundle)


@admin.register(StockMovement, ProductView)
class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
