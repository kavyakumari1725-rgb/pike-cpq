from django.contrib import admin

from .models import SavedQuote

admin.site.register(SavedQuote)    # lets you see saved quotes in /admin