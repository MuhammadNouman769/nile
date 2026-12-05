from django.urls import path
from . import views

app_name = "honey"
urlpatterns = [path("", views.store, name="store"), path("our-story/", views.story, name="story")]
