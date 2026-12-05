from django.urls import path, re_path
from . import views

app_name = "orders"
urlpatterns = [
    path("cart/", views.cart_view, name="cart"),
    path("cart/add/<int:pk>/", views.cart_add, name="cart_add"),
    re_path(r"^cart/update/(?P<key>b?\d{1,9})/$", views.cart_update, name="cart_update"),
    path("cart/bundle/<int:pk>/", views.bundle_add, name="bundle_add"),
    path("cart/bulk/", views.bulk_add, name="bulk_add"),
    path("checkout/", views.checkout, name="checkout"),
    path("order-placed/bill/", views.bill, name="bill"),
    path("order-placed/", views.success, name="success"),
]
