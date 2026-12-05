from django.urls import path
from . import views

app_name = "water"
urlpatterns = [path("", views.store, name="store"), path("our-plant/", views.plant, name="plant")]
