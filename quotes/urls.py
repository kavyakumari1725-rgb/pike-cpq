"""URLS: which web address opens which view."""
from django.urls import path

from . import views

urlpatterns = [
    path("", views.quote_view, name="quote"),                    # http://127.0.0.1:8000/
    path("quotes/", views.quote_list, name="quote_list"),        # /quotes/
    path("configuration/", views.config_view, name="config"),    # /configuration/
]