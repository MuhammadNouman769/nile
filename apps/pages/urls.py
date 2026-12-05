from django.urls import path
from apps.catalog.views import review_list
from . import views

app_name = "pages"
urlpatterns = [
    path("", views.home, name="home"),
    path("reviews/", review_list, name="reviews"),
    path("deals/", views.deals, name="deals"),
    path("about/", views.about, name="about"),
    path("contact/", views.contact, name="contact"),
    path("help/", views.help_center, name="help"),
    path("help/<slug:slug>/", views.policy, name="policy"),
]
